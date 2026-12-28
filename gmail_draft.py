"""Prepare one reviewed application in Orca's signed-in Gmail. There is no send operation here."""

import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import time
from urllib.parse import quote

import jobs
from mailer import EMAIL, check_attachment
from study import now, today

COMPOSE = "https://mail.google.com/mail/u/0/?view=cm&fs=1&tf=1"
EDITOR = "https://mail.google.com/mail/u/0/?fs=1&tf=cm"
TO = 'input[aria-label="To recipients"]'
SUBJECT = 'input[name="subjectbox"]'
BODY = '[contenteditable=true][aria-label="Message Body"]'
UPLOAD = 'input[type=file][name="Filedata"]'

# Read the visible editor. Gmail also has an inactive plain-text textarea with the same label.
INSPECT = """(() => {
    const body=document.querySelector('[contenteditable=true][aria-label="Message Body"]');
    const to=document.querySelector('input[aria-label="To recipients"]');
    const subject=document.querySelector('input[name="subjectbox"]');
    return JSON.stringify({
        url:location.href, title:document.title,
        ready:!!(body?.offsetWidth && subject && to),
        recipients:[...document.querySelectorAll('[email]')].filter(e=>e.offsetWidth).map(e=>e.getAttribute('email')),
        subject:subject?.value, text:body?.innerText.trim(), focus:!!body && document.activeElement===body,
        attachments:[...document.links].filter(a=>a.offsetWidth && /\\.(?:pdf|docx?)\\s+\\(/i.test(a.innerText))
          .map(a=>a.innerText.trim().replace(/\\s+\\([^()]*\\)$/,'')),
        pending:!!document.querySelector('[role=progressbar]:not([aria-hidden=true])')
    });
})()"""


class Composer:
    def __init__(self, folder):
        self.program = shutil.which("orca")
        self.account, self.resume = "", None
        self.alternates = []
        try:
            config = json.loads((folder / "gmail.json").read_text())
            resume = Path(config["resume"]).expanduser()
            if EMAIL.fullmatch(config["sender"]) and resume.is_absolute() and resume.suffix.lower()==".pdf":
                self.account, self.resume = config["sender"],resume
                for item in config.get("alternates",[]):
                    path = Path(item).expanduser()
                    if path.is_absolute() and path.suffix.lower()==".pdf" and path.name!=resume.name:
                        self.alternates.append(path)
        except (OSError,KeyError,TypeError,ValueError):
            pass

    def setup(self):
        if self.program and self.resume and self.resume.is_file():
            return dict(sender=self.account,resume=self.resume.name,
                        choices=[p.name for p in [self.resume,*self.alternates] if p.is_file()])
        return None

    def run(self, *args, stdin=None):
        try:
            p = subprocess.run([self.program,*args,"--json"],input=stdin,capture_output=True,
                               text=True,timeout=22,check=True)
            return json.loads(p.stdout)["result"]
        except (OSError,ValueError,subprocess.SubprocessError,KeyError,TypeError) as error:
            raise ValueError("Check the Gmail tab in Orca. Orbit could not confirm the draft.") from error

    def inspect(self, page):
        try:
            return json.loads(self.run("eval","--expression",INSPECT,"--page",page)["result"])
        except (KeyError,TypeError,ValueError) as error:
            raise ValueError("Open your signed-in Gmail account in Orca.") from error

    def wait_for(self, page, check, timeout=12):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state = self.inspect(page)
            if state["url"] == EDITOR and state.get("ready"):
                if not state["title"].casefold().endswith(" - "+self.account.casefold()+" - gmail"):
                    raise ValueError("Check the sending account in Orca before preparing an email.")
                if check(state):
                    return state
            time.sleep(.25)
        raise ValueError("Check Gmail in Orca. The draft or attachment could not be verified.")

    def write(self, page, draft, resume=None):
        resume = resume or self.resume
        def act(*args, value=None):
            self.run(*args,"--page",page,"--expect-url",EDITOR,stdin=value)
        state = self.wait_for(page,lambda s:s["ready"])
        if state["recipients"] or state["subject"] or state["attachments"] or (state.get("text") or "").strip():
            raise ValueError("Gmail did not open an empty draft. Check the compose window.")
        act("fill","--selector",TO,"--value-stdin",value=draft["recipient"])
        act("fill","--selector",SUBJECT,"--value-stdin",value=draft["subject"])
        act("click","--selector",BODY)
        state = self.wait_for(page,lambda s:s["focus"] and s["recipients"]==[draft["recipient"]])
        if state["subject"] != draft["subject"]:
            raise ValueError("Check the Gmail subject before continuing.")
        act("inserttext","--text",draft["body"])
        def matches(s):
            return (s["recipients"]==[draft["recipient"]] and s["subject"]==draft["subject"]
                    and re.sub(r"\n{3,}","\n\n",s["text"])==draft["body"].strip())
        self.wait_for(page,matches)
        if "file_hash" in draft and hashlib.sha256(resume.read_bytes()).hexdigest()!=draft["file_hash"]:
            raise ValueError("The résumé changed. Check the unsent Gmail draft before continuing.")
        act("upload","--selector",UPLOAD,"--files",str(resume))
        self.wait_for(page,lambda s:matches(s) and s["attachments"]==[resume.name] and not s["pending"],timeout=30)

    def prepare(self, storage, data):
        if not self.setup():
            raise ValueError("Check your Gmail account and résumé settings on this computer.")
        selected = data.get("resume",self.resume.name)
        choices = [p for p in [self.resume,*self.alternates] if p.name==selected and p.is_file()]
        if len(choices)!=1:
            raise ValueError("Choose a configured résumé from the preview.")
        resume, = choices
        with resume.open("rb") as stream:
            pdf=stream.read(10*1024*1024+1)
        if not pdf.startswith(b"%PDF-") or len(pdf)>10*1024*1024:
            raise ValueError("Choose a valid résumé PDF up to 10 MB.")
        with storage.connect(write=True) as db:
            if jobs.reconcile(db,storage.tracker):
                raise ValueError("Restore the application tracker before preparing an email.")
            draft, = jobs.prepare_batch(db,dict(drafts=data.get("drafts"),limit=1))
            draft = dict(draft,file_hash=check_attachment(storage.tracker,resume,pdf))
            job = draft["id"]
            # A crash after opening the editor must not permit a second copy or a concurrent SMTP send.
            db.execute("INSERT INTO gmail_drafts VALUES(?,?,?,?,?,?)",
                       (job,"",self.account,resume.name,draft["file_hash"],now()))
            jobs.event(db,job,today().isoformat(),"Gmail draft","Check the draft in Orca before sending.",
                       "https://mail.google.com/mail/u/0/#search/"+quote("in:drafts to:"+draft["recipient"]),
                       recipient=draft["recipient"],origin="Gmail",event_id=jobs.digest("gmail:"+job+":"+str(draft["version"])))
        page = self.run("tab","create","--url",COMPOSE).get("browserPageId")
        if not page:
            raise ValueError("Check Orca for the new Gmail tab.")
        with storage.connect(write=True) as db:
            db.execute("UPDATE gmail_drafts SET page=? WHERE job=?",(page,job))
        self.write(page,draft,resume)
        return {"prepared":True}
