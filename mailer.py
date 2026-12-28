"""Review and reserve each application before SMTP delivery."""

from contextlib import closing
from email.message import EmailMessage
from email.utils import make_msgid
import hashlib
import os
from pathlib import Path
import re
import smtplib
import sqlite3
import ssl
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

EMAIL = re.compile(r"[A-Za-z0-9_.+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def check_attachment(tracker, path, document):
    """Read the last approved file manifest in the private tracker, never a hash from a job page."""
    fingerprint = hashlib.sha256(document).hexdigest()
    manifest = dict(re.findall(r"^- \x60([^/\x60\n]+\.pdf)\x60 · [\d,]+ bytes · SHA-256 \x60([a-f0-9]{64})\x60\s*$",
                               tracker.read_text(encoding="utf-8"),re.M))
    if manifest.get(path.name)!=fingerprint:
        raise ValueError("The résumé does not match the approved file in the private tracker. Check the PDF before continuing.")
    return fingerprint


def posting_key(value):
    url = urlsplit(value)
    if url.scheme not in ("https", "http") or not url.hostname or url.username is not None:
        raise ValueError("Enter an HTTP or HTTPS job posting URL.")
    query = [
        (key, val) for key, val in parse_qsl(url.query, keep_blank_values=True)
        if not key.startswith("utm_") and key not in {"gh_src", "fbclid", "gclid"}
    ]
    # Keep fragments: some career sites use them to identify the role.
    return urlunsplit((url.scheme, url.netloc.lower(), url.path.rstrip("/"), urlencode(sorted(query)), url.fragment))


def checked_draft(draft):
    if not isinstance(draft, dict) or draft.get("verified") is not True:
        raise ValueError("Confirm the employer accepts email applications for every selected job.")
    for field, length in {"url": 2048, "recipient": 254, "subject": 240, "body": 10000}.items():
        value = draft.get(field)
        if not isinstance(value, str) or not value.strip() or len(value) > length:
            raise ValueError("Each application needs a posting URL, recipient, subject and message.")
    if not EMAIL.fullmatch(draft["recipient"]) or any(char in draft["subject"] for char in "\r\n"):
        raise ValueError("Enter one email address and a single-line subject per application.")
    return posting_key(draft["url"])


def send_batch(ledger, deliver, drafts, limit):
    if type(limit) is not int or not 1 <= limit <= 50 or not isinstance(drafts, list) or not drafts:
        raise ValueError("Choose a batch limit between 1 and 50 with at least one application.")
    selected = [(checked_draft(draft), draft) for draft in drafts[:limit]]
    results = []
    with closing(sqlite3.connect(ledger)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS deliveries (posting TEXT PRIMARY KEY, status TEXT NOT NULL)")
        for key, draft in selected:
            with db:
                reserved = db.execute("INSERT OR IGNORE INTO deliveries VALUES (?, 'uncertain')", (key,)).rowcount
            if reserved:
                try:
                    deliver(draft)
                except (smtplib.SMTPRecipientsRefused, smtplib.SMTPResponseException):
                    with db:
                        db.execute("DELETE FROM deliveries WHERE posting = ?", (key,))
                    results.append({"url": draft["url"], "status": "rejected", "previous": False})
                    continue
                except (smtplib.SMTPException, OSError):
                    pass
                else:
                    with db:
                        db.execute("UPDATE deliveries SET status = 'sent' WHERE posting = ?", (key,))
            status, = db.execute("SELECT status FROM deliveries WHERE posting = ?", (key,)).fetchone()
            results.append({"url": draft["url"], "status": status, "previous": not reserved})
    return results


class Mailer:
    def __init__(self):
        self.host = os.environ.get("JOB_SMTP_HOST")
        self.user = os.environ.get("JOB_SMTP_USER")
        self.password = os.environ.get("JOB_SMTP_PASSWORD")
        self.sender = os.environ.get("JOB_SMTP_FROM") or self.user or ""
        self.resume = Path(os.environ["JOB_RESUME_PDF"]).expanduser() if os.environ.get("JOB_RESUME_PDF") else None
        self.port = int(os.environ.get("JOB_SMTP_PORT", "465"))

    @property
    def ready(self):
        return bool(self.host and self.user and self.password and EMAIL.fullmatch(self.sender)
                    and self.resume and self.resume.is_file())

    def prepare(self):
        if not self.ready:
            raise ValueError("Configure the SMTP account and résumé PDF on this computer before sending.")
        with self.resume.open("rb") as source:
            attachment = source.read(10 * 1024 * 1024 + 1)
        if not attachment.startswith(b"%PDF-") or len(attachment) > 10 * 1024 * 1024:
            raise ValueError("Choose a valid résumé PDF up to 10 MB.")
        return attachment

    def deliver(self, draft, attachment):
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = draft["recipient"]
        message["Subject"] = draft["subject"]
        message["Message-ID"] = make_msgid()
        message.set_content(draft["body"])
        message.add_attachment(attachment, maintype="application", subtype="pdf", filename="Resume.pdf")

        context = ssl.create_default_context()
        if self.port == 465:
            smtp = smtplib.SMTP_SSL(self.host, self.port, timeout=20, context=context)
        else:
            smtp = smtplib.SMTP(self.host, self.port, timeout=20)
        try:
            if self.port != 465:
                smtp.starttls(context=context)
            smtp.login(self.user, self.password)
            smtp.send_message(message)
        finally:
            # A broken QUIT after an accepted DATA reply must not change the outcome.
            smtp.close()
