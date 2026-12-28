"""Read the dated application log, including its earlier portal and email formats."""

from datetime import datetime
import re

from jobs import digest, ensure_job, event, existing, interview_info
from study import today

LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
DAY = re.compile(r"\b(\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December)(?: (20\d\d))?\b", re.I)
EMAIL = re.compile(r"[\w.+%-]+@[\w.-]+\.\w+")
UNSENT = re.compile(r"\b(?:not (?:yet )?(?:sent|submitted)|unsent|unsubmitted)\b(?P<again>\s+again\b)?", re.I)
PLACE = re.compile(r"\b(?:Gurugram|Gurgaon|Delhi NCR|Noida|Delhi|NCR|Remote|Bengaluru|Bangalore|Mumbai|Hyderabad|Pune)\b", re.I)


def plain(text):
    return LINK.sub(r"\1", text).replace("**", "").strip()


def links(text):
    return [address for label, address in LINK.findall(text)]


def dates_in(text, context=""):
    for day, month, year in DAY.findall(text):
        yield datetime.strptime(f"{day} {month} {year or context[:4] or today().year}", "%d %B %Y").date().isoformat()


def split_log(text):
    day = next(dates_in(text), "")
    section = "Openings"
    body = []
    for line in text.splitlines():
        if line.startswith(("## ", "### ")):
            yield day, section, "\n".join(body)
            section = line.lstrip("# ").strip()
            if line.startswith("## "):
                day = next(dates_in(section, day), day)
            body = []
        else:
            body.append(line)
    yield day, section, "\n".join(body)


def table_rows(body):
    heading = None
    for line in body.splitlines():
        if not line.startswith("|"):
            heading = None
            continue
        cells = [column.strip() for column in line.strip("|").split("|")]
        if heading is None:
            heading = cells
        elif not cells[0].startswith("---") and len(cells) == len(heading):
            yield dict(zip(heading, cells))


def quoted(text):
    return "\n".join(line.removeprefix(">").removeprefix(" ") for line in text.splitlines() if line.startswith(">"))


def sent_copy(body):
    messages = {}
    for summary, content in re.findall(r"<summary>(.*?)</summary>(.*?)</details>", body, re.S):
        company, _, subject = summary.partition(" · ")
        recipient = EMAIL.search(content)
        messages[company] = (recipient.group() if recipient else "", subject, quoted(content))
    for block in re.split(r"(?m)^(?=\*\*[^*\n]+ · [^*\n]+\*\*\s*$)", body):
        header = re.match(r"\*\*(.*?) · .*?\*\*", block)
        subject = re.search(r"(?m)^Subject · (.*)$", block)
        if header and subject:
            messages[header[1]] = ("", subject[1], quoted(block))
    return messages


def one_job(db, employer, purpose=None):
    jobs = db.execute("SELECT id,purpose FROM jobs WHERE company=? COLLATE NOCASE", (employer,)).fetchall()
    if purpose:
        jobs = [row for row in jobs if row["purpose"] == purpose]
    return jobs[0]["id"] if len(jobs) == 1 else None


def import_opening(db, row, day):
    company, _, title = plain(row["Employer and role"]).partition(" · ")
    note = row.get("Application angle", row.get("Evidence to use", ""))
    urls = links(row["Employer and role"]) or links(note)
    if not urls or not title:
        return
    job_id = ensure_job(db, company, title, row.get("Location", ""), urls[0], note=plain(note))
    if row.get("Location"):
        db.execute("UPDATE jobs SET location=? WHERE id=?", (row["Location"], job_id))
    status = row.get("Status", "")
    if status:
        stage = "Applied" if status.startswith("Applied") else "On hold"
        event(db, job_id, next(dates_in(status, day), day), stage, plain(status))


def materials(db, row, job_id, day):
    if row.get("Résumé"):
        db.execute("INSERT OR REPLACE INTO application_materials VALUES(?,?,?,?)",
                   (job_id,day,row["Résumé"],row.get("Lead example","")))


def pending_stage(status):
    # "Not submitted again" leaves the outcome of the first attempt open.
    hold = UNSENT.search(status)
    if hold and not hold["again"]:
        return "On hold"
    if re.search(r"\b(no receipt|uncertain|unverified|unconfirmed|delivery[- ]delay(?:ed)?)\b", status, re.I):
        return "Check delivery"
    return "On hold" if hold else ""


def import_portal(db, row, day, messages):
    status = row["Status"]
    urls = links(status)
    if not urls:
        return
    title, _, location = row["Role"].partition(" · ")
    labeled = dict(LINK.findall(status))
    opening = labeled.get("Posting",urls[-1]) if row.get("Résumé") else urls[-1]
    job_id = ensure_job(db, row["Employer"], title, location, opening)
    materials(db,row,job_id,day)
    status = re.split(r"\*\*\d{1,2} \w+(?: \d{4})? reconciliation:", status, maxsplit=1, flags=re.I)[0]
    status = plain(status)
    if "applications have closed" in status.lower():
        stage = "Closed"
    elif status.startswith("Form started"):
        stage = "Form started"
    else:
        applied = re.search(r"\b(?:submitted|received|confirmed)\b", status, re.I)
        stage = pending_stage(status) or ("Applied" if applied else "On hold")
    proof = labeled.get("Receipt",urls[-1]) if row.get("Résumé") else urls[-1]
    _, subject, body = messages.get(row["Employer"], ("","","")) if row.get("Résumé") else ("","","")
    event(db, job_id, day, stage, status, proof, subject=subject,body=body)
    if stage == "Applied":
        if labeled.get("Receipt"):
            db.execute("INSERT OR IGNORE INTO job_receipts VALUES (?,?,?,?)",
                       (job_id,day,"Email",labeled["Receipt"]))
        captured = re.search(r"\bSaved ([a-z0-9-]{1,128}\.png) in the private receipts folder\b",status)
        if captured:
            db.execute("INSERT OR IGNORE INTO job_receipts VALUES (?,?,?,?)",
                       (job_id,day,"Portal",captured[1]))


def import_outreach(db, row, heading, day, messages):
    combined = row.get("Employer and purpose")
    if combined:
        company, _, title = plain(combined).partition(" · ")
        status = row["Status and evidence"]
        source = row["Posting or recruiting source"]
        location = row["Location"]
        cold = "cold email" in status.lower() or "inquiry" in title.lower()
    else:
        company = row["Employer"]
        title = row.get("Role", row.get("Ask", ""))
        source = row["Evidence"]
        status = source
        location = row.get("Location", "")
        cold = "Ask" in row or "cold" in heading.lower()
    urls = links(source)
    if not urls or not title:
        return
    purpose = "Cold email" if cold else "Application"
    contact, subject, body = messages.get(company, ("", "", ""))
    if not location:
        location = " / ".join(dict.fromkeys(PLACE.findall(subject)))
    contact = row.get("Recipient", contact)
    job_id = ensure_job(db, company, title, location, urls[0], purpose, row.get("Lead example", ""), contact)
    materials(db,row,job_id,day)
    proof = links(status) if combined else []
    status = plain(status)
    pending = pending_stage(status)
    if pending == "On hold":
        event(db, job_id, day, pending, status)
    elif pending:
        event(db, job_id, day, pending, status, proof[0] if proof else "", contact, subject, body)
    elif re.search(r"\b(sent|emailed|failed|bounced|submitted)\b", status, re.I):
        event(db, job_id, day, "Emailed", f"{purpose} recorded in Gmail Sent.", proof[0] if proof else "",
              contact, subject, body)
        if re.search(r"\b(failed|bounced|excluded)\b", status, re.I):
            # Keep the original event ID when indexing more precise delivery evidence.
            key = event(db, job_id, day, "Failed", "Delivery failed. Excluded from the daily count.", proof[-1] if proof else "")
            db.execute("INSERT OR REPLACE INTO delivery_failures VALUES(?,?)",(key,status))
    elif status:
        event(db, job_id, day, "On hold", plain(status))


def import_results(db, body, day):
    for employer, detail in re.findall(r"(?m)^- \*\*(.+?) — [^*]+:\*\* (.+)$", body):
        job_id = one_job(db, employer)
        if not job_id:
            continue
        if detail.startswith("Applied."):
            stage = "Applied"
        elif "Submit" in detail:
            stage = "Check delivery"
        else:
            stage = "On hold"
        event(db, job_id, day, stage, plain(detail), next(iter(links(detail)), ""))
    for recipient, detail in re.findall(r"(?m)^- \*\*([^*\s]+@[^*\s]+)\*\* · (.+)$", body):
        domain = recipient.split("@")[-1].lower()
        matches = db.execute("SELECT id FROM jobs WHERE lower(url) LIKE ? OR lower(contact)=?",
                             (f"%://%{domain}/%", recipient.lower())).fetchall()
        if len(matches) == 1:
            event(db, matches[0][0], day, "Emailed", detail, recipient=recipient)


def import_replies(db, body, day, messages):
    for line in body.splitlines():
        if not line.startswith("- "):
            continue
        for part in re.split(r"(?=\*\*[^*]+\.\*\*)", line):
            match = re.match(r"\*\*(.+?)\.\*\*\s*(.+)", part)
            if not match:
                continue
            company, detail = match.groups()
            labels = dict(LINK.findall(line))
            text = plain(detail)
            posted = links(detail)
            key = one_job(db, company)
            if posted and ("Left unsubmitted" in detail or "Held the submission" in detail):
                role = text.split(", ID ")[0]
                if "’s " in role:
                    company, role = role.split("’s ", 1)
                title, _, place = role.partition(" in ")
                key = ensure_job(db, company, title, place, posted[0])
                event(db, key, day, "On hold", text, posted[0])
                continue
            if company == "Other holds":
                for employer, link in labels.items():
                    reason = next((line for line in text.split(". ") if line.startswith(employer+" ") or line.startswith(employer+"’s ")), "")
                    if not reason:
                        continue
                    title = re.search(r"’s (.*?) role ", reason)
                    role = title[1] if title else " ".join(link.rstrip("/").split("/")[-1].split("-")).title()
                    prior = db.execute("SELECT location FROM jobs WHERE company=? AND location!='' LIMIT 1", (employer,)).fetchone()
                    job_id = ensure_job(db, employer, role, prior[0] if prior else "", link)
                    event(db, job_id, day, "On hold", reason+".", link)
                continue
            if "requisition" in detail:
                matches = re.findall(r"requisition (\d+)", detail, re.I)
                if matches:
                    job = db.execute("SELECT id FROM jobs WHERE url LIKE ?", (f"%{matches[0]}%",)).fetchone()
                    key = job[0] if job else key
            if key and "receipt" in text.lower() and "submitted on" in text.lower():
                sent = next(dates_in(text.split("submitted on")[-1], day), day)
                event(db, key, sent, "Applied", text, posted[-1] if posted else "")
            elif key and re.search(r"\bbounced\b", text):
                event(db, key, day, "Failed", text, labels.get(company + " notice", ""))
            elif key and "delivery-delay" in text:
                event(db, key, next(dates_in(text, day), day), "Check delivery", text, labels.get(company.split()[0] + " notice", ""))
            elif key and re.search(r"\binterview (?:scheduled|invitation received)\b", text, re.I):
                event(db, key, day, "Interview", text, posted[0] if posted else "")
            elif key and re.search(r"\b(?:declined|rejected)\b", text, re.I):
                event(db, key, day, "Closed", text, posted[0] if posted else "")
            elif key and ("replied" in text or "requested a résumé" in text):
                contact = EMAIL.search(detail)
                recipient = contact.group() if contact else ""
                received = re.split(r"\b[A-Z][\w-]*[’']s reply\b",text,maxsplit=1)[0].strip()
                event(db, key, next(dates_in(text, day), day), "Replied", received,
                      posted[0] if posted else "", recipient)
                if company in messages:
                    address, subject, copy = messages[company]
                    event(db, key, day, "Followed up", "Replied in the existing employer thread. Awaiting a response.",
                          posted[0] if posted else "", address or recipient, subject, copy)


def dated_notes(db, contents, day):
    for line in contents.splitlines():
        salary = re.match(r"^(.+?) publishes\s+₹\s*(\d+(?:\.\d+)?)\s*[–—-]\s*₹?\s*(\d+(?:\.\d+)?)\s+LPA\b", line, re.I)
        if salary:
            url = next(iter(links(line)), "")
            match = existing(db,url,"Application") if url else None
            job = match[0] if match else one_job(db, salary[1], "Application")
            low, high = float(salary[2]), float(salary[3])
            if job and 0 < low <= high:
                db.execute("""UPDATE jobs SET min_pay=?,max_pay=?,pay_reviewed=0,version=version+1
                              WHERE id=? AND (min_pay IS NOT ? OR max_pay IS NOT ?)""", (low, high, job, low, high))
        receipt = re.match(r"^- (.+?) sent a (\d+ \w+) application receipt", line)
        if receipt:
            job = one_job(db, receipt[1])
            if job:
                event(db, job, next(dates_in(receipt[2], day)), "Applied", plain(line[2:]))

def archive_writing(db, heading, body):
    signature = r"^[^\W\d_][\w.'’-]*(?: [^\W\d_][\w.'’-]*){1,4}[ \t]*(?=\n\s*\n|\s*\Z)"
    drafts = re.findall(r"^\*\*([^*\n]+)\*\*([^\n]*)\n+\*\*Subject\*\* · ([^\n]+)\n+(.*?"+signature+r")",body,re.M|re.S)
    for label, context, subject, copy in drafts:
        candidates = []
        for row in db.execute("SELECT id,company,title FROM jobs WHERE purpose='Application'"):
            if not label.startswith(row["company"] + " "):
                continue
            shared = set(re.findall(r"\w+", subject.lower())) & set(re.findall(r"\w+", row["title"].lower()))
            candidates.append((len(shared), row["id"]))
        candidates.sort(reverse=True)
        if not candidates or (len(candidates)>1 and candidates[0][0]==candidates[1][0]):
            continue
        name = "Revised draft" if "revised" in heading.lower() else "Outreach draft"
        db.execute("INSERT OR REPLACE INTO writing VALUES(?,?,?,?,?,?)",
                   (digest(heading+label), candidates[0][1], name+" · "+label, subject, copy.strip(), next(iter(links(context)), "")))


def interview_table(db, row, day):
    source, posting = links(row["Interview invitation"]), links(row["Posting"])
    if not source or not posting:
        return
    role = existing(db, posting[0], "Application") or existing(db, posting[0], "Cold email")
    if not role:
        return
    found = db.execute("SELECT id FROM job_events WHERE job=? AND stage='Interview' AND link=?",
                       (role["id"],source[0])).fetchone()
    key = found["id"] if found else event(db, role["id"], day, "Interview",
                                          plain(row.get("Next step","Interview invitation received.")), source[0])
    interview_info(db, key, row["Format"], row.get("Minutes"))
    if row.get("Next step"):
        db.execute("INSERT OR REPLACE INTO interview_steps VALUES(?,?)", (key,plain(row["Next step"])))


def add_receipt(db, row, day):
    posting, receipt = links(row["Posting"]),links(row["Receipt"])
    if not posting or not receipt:
        return
    job = existing(db, posting[0], "Application")
    if job and db.execute("SELECT submitted FROM jobs WHERE id=? AND submitted!=''",(job["id"],)).fetchone():
        db.execute("INSERT OR IGNORE INTO job_receipts VALUES (?,?,?,?)",
                   (job["id"],day,"Email",receipt[0]))


def recover_materials(db, row, messages):
    """Fill missing historical evidence without manufacturing a send or changing a decision."""
    urls = links(row["Posting"])
    job = existing(db,urls[0],row["Purpose"]) if urls else None
    if not job:
        return
    day = row["First contact"]
    sent = links(row.get("Sent thread",""))
    stage = "Emailed" if sent else "Applied"
    first = db.execute("""SELECT j.company,j.note,e.id FROM jobs j JOIN job_events e ON j.id=e.job
                          WHERE j.id=? AND j.submitted=? AND e.day=? AND e.stage=? ORDER BY e.rowid LIMIT 1""",
                       (job["id"],day,day,stage)).fetchone()
    if not first:
        return
    if row.get("Résumé"):
        db.execute("INSERT OR IGNORE INTO application_materials VALUES(?,?,?,?)",
                   (job["id"],day,row["Résumé"],row.get("Lead example","")))
    if sent:
        _,subject,body = messages.get(first["company"],("","",""))
        db.execute("""UPDATE job_events SET link=coalesce(nullif(link,''),?),
                      subject=coalesce(nullif(subject,''),?),body=coalesce(nullif(body,''),?) WHERE id=?""",
                   (sent[0],subject,body,first["id"]))


def import_digest(db, day, heading, body):
    # Link a role by posting, never by a company substring in the question.
    practice = re.search(r"(?m)^Practice for (\[.+?\]\(https?://[^\s)]+\))",body)
    posting = links(practice[1]) if practice else []
    job = existing(db,posting[0],"Application") if posting else None
    for label, content in re.findall(r"(?m)^\*\*(.+?)\*\*\s*([^\n]+)", body):
        url = next(iter(links(content)), "")
        answer = re.split(r"\s+\[[^\]]+\]\(https?://", content, maxsplit=1)[0].removeprefix("Plan · ")
        key = digest(day + label)
        # The original key keeps saved answers when a digest gains an explicit role.
        prior = db.execute("SELECT job FROM interview_questions WHERE question=?", (key,)).fetchone()
        if prior and job and prior[0]!=job["id"]:
            key = digest(day + job["id"] + label)
        db.execute("""INSERT INTO digests VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                      title=excluded.title,answer=excluded.answer,url=excluded.url""",
                   (key, day, heading.split(" · ")[-1], label, plain(answer), url))
        if job:
            kind = "Plan" if label.startswith("Plan · ") or content.startswith("Plan · ") else "Question"
            db.execute("INSERT OR REPLACE INTO interview_questions VALUES (?,?,?)",(key,job["id"],kind))


def ingest(db, text):
    pieces = list(split_log(text))
    messages = {}
    for day, heading, body in pieces:
        if "exact" in heading.lower() and "cop" in heading.lower():
            messages.setdefault(day, {}).update(sent_copy(body))
    for day, heading, body in pieces:
        for row in table_rows(body):
            if "Employer and role" in row:
                import_opening(db, row, day)
            elif "Employer and purpose" in row or ("Evidence" in row and "Employer" in row):
                import_outreach(db, row, heading, day, messages.get(day, {}))
            elif "Employer" in row and "Status" in row:
                import_portal(db, row, day, messages.get(day,{}))
            elif "Board" in row and "Observed status" in row:
                db.execute("INSERT OR REPLACE INTO board_checks VALUES(?,?,?)", (row["Board"], day, row["Observed status"]))
        if "submission results" in heading.lower():
            import_results(db, body, day)
        if "replies" in heading.lower():
            import_replies(db, body, day, messages.get(day, {}))
    for day, heading, body in pieces:
        dated_notes(db, body, day)
        if "digest" in heading.lower():
            import_digest(db, day, heading, body)
        if "Interview invitation" in body or "| Receipt |" in body or "| First contact |" in body:
            for row in table_rows(body):
                if {"Interview invitation","Posting","Format"} <= row.keys():
                    interview_table(db, row, day)
                if {"Posting","Receipt"} <= row.keys():
                    add_receipt(db, row, day)
                if {"First contact","Posting","Purpose","Résumé"} <= row.keys():
                    recover_materials(db,row,messages.get(row["First contact"],{}))
        if "drafts" in heading.lower():
            archive_writing(db, heading, body)
