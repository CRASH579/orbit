"""Private job pipeline, event history and safety checks shared by preview and send."""

from datetime import date, timedelta
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
from urllib.parse import parse_qs, urlsplit

from mailer import checked_draft, posting_key
from study import link_url, now, rows, text_field, today

ROOT = Path(__file__).resolve().parent
TRACKER = ROOT / "frontier-applications.md"
STAGES = ("Shortlisted", "Form started", "Drafting", "Ready to apply", "Gmail draft", "On hold", "Check delivery",
          "Emailed", "Applied", "Replied", "Followed up", "Interview", "Interview completed",
          "Offer", "Accepted", "Failed", "Closed")
INTERVIEW_FORMATS = ("AI interview", "Live interview", "Recorded interview")
PAY_FLOOR = 16
GOAL_START = "2026-12-15"
INTERVIEW_BY = "2027-01-15"
HIRE_BY = "2027-02-15"
TARGETS = {"applications":30, "cold":15}
CHANNELS = {"Application":"applications", "Cold email":"cold"}
FORM_SIGNALS = {
    "Human verification":r"\b(?:verify (?:that )?(?:you are|you['’]re) (?:a )?human|not a (?:ro)?bot|human (?:verification|check)|verification challenge|security check|(?:re|h)?captcha|unusual (?:traffic|activity)|bot detected)\b",
    "Sign-in":r"sign[ -]?in (?:to (?:apply|continue)|required)|personal sign.in|signing in(?:to)? (?:or|with)|log[ -]?in (?:to (?:apply|continue)|required)|verification code|whatsapp verification|one.time (?:pass(?:code|word)|code)|two.factor authentication|(?:SSO|MFA) required|enter (?:your |the )?OTP",
    "Site limit":r"access denied|too many requests|rate limit exceeded|temporarily blocked|application limit|automated (?:applications|access|tools) (?:are |is )?(?:not allowed|prohibited)",
    "Closed posting":r"no longer (?:available|accepting applications)|position (?:is |has been )?(?:closed|filled)|job (?:not found|(?:you['’]re looking for )?is not available)|listing .{1,60}does not exist|returned (?:404|410)\b|online applications are not activated",
    "Assessment":r"\b(?:start|begin|take) (?:the |your )?(?:test|assessment|interview|coding challenge)\b|own assignment",
    "No AI assistance":r"\b(?:no|without|(?:do|may|must|should) not use|without (?:the )?use of) (?:any )?(?:generative )?"
                       r"(?:ai|artificial intelligence|chatgpt)\b(?! (?:experience|background|knowledge) (?:is )?required)"
                       r"|\bai (?:tools?|assistance|use) (?:are |is )?(?:not (?:allowed|permitted)|prohibited|may not be used)",
    "Candidate declaration":r"\bi (?:hereby )?(?:declare|attest|certify)\b|applicant certification|personally (?:filled|completed)|(?:must|may only) be completed by (?:the )?(?:candidate|applicant)"
                            r"|\b(?:electronic|digital|applicant|candidate|your) signature\b|\b(?:type|typing|enter) your (?:full |legal )?name (?:as|to sign)\b",
    "Consent":r"\bi (?:hereby )?(?:agree|consent|acknowledge|accept the terms)\b|(?:personal|candidate) consent|personal data (?:agreement|processing notice)|permission to process and retain"
              r"|\b(?:indicate|confirm|signify) your (?:agreement|consent|acceptance)\b|\b(?:sign|accept|review) (?:the |our |this )?(?:NDA|non.disclosure agreement)\b",
    "File upload":r"upload failed|file (?:is )?too large|unsupported file (?:type|format)",
}
FORM_STOPS = (*FORM_SIGNALS,"Missing answer","Form error","Location or pay","Duplicate")
LEAD_SITES = {"remotive.com":"Remotive","himalayas.app":"Himalayas","jobicy.com":"Jobicy"}
JOB_TABLES = """
CREATE TABLE IF NOT EXISTS preferences(
    id INTEGER PRIMARY KEY CHECK(id=1), provider TEXT DEFAULT '', scope TEXT DEFAULT 'india',
    age INTEGER DEFAULT 0, stretch INTEGER DEFAULT 0, fresh INTEGER DEFAULT 0,
    years INTEGER DEFAULT 3, floor REAL DEFAULT 16,
    start TEXT, interviewBy TEXT, hireBy TEXT, currentPay REAL, targetPay REAL DEFAULT 30
);
INSERT OR IGNORE INTO preferences(id) VALUES(1);
CREATE TABLE IF NOT EXISTS search_skills(skill TEXT PRIMARY KEY COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS priority_companies(company TEXT PRIMARY KEY COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS people(
    id TEXT PRIMARY KEY, company TEXT, name TEXT, segment TEXT, title TEXT, location TEXT,
    source TEXT, opening TEXT, route TEXT, address TEXT COLLATE NOCASE, years REAL,
    evidence TEXT, question TEXT, confirmed TEXT, checked TEXT, existing INTEGER DEFAULT 0, version INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS lead_drafts(job TEXT PRIMARY KEY,person TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS daily_limits(day TEXT PRIMARY KEY, applications INTEGER, cold INTEGER);
CREATE TABLE IF NOT EXISTS jobs(
    id TEXT PRIMARY KEY, posting TEXT, company TEXT, title TEXT, location TEXT, url TEXT, purpose TEXT,
    note TEXT, stage TEXT, contact TEXT DEFAULT '', min_pay REAL, max_pay REAL, pay_reviewed INTEGER DEFAULT 0,
    follow_date TEXT DEFAULT '', private_note TEXT DEFAULT '', practice TEXT DEFAULT '',
    submitted TEXT DEFAULT '', updated TEXT DEFAULT '', version INTEGER DEFAULT 1,
    UNIQUE(posting,purpose)
);
CREATE TABLE IF NOT EXISTS job_events(
    id TEXT PRIMARY KEY, job TEXT, day TEXT, stage TEXT, detail TEXT, link TEXT, recipient TEXT,
    subject TEXT, body TEXT, origin TEXT, recorded TEXT
);
CREATE INDEX IF NOT EXISTS event_job ON job_events(job,day);
CREATE INDEX IF NOT EXISTS event_recipient ON job_events(recipient COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS interview_rounds(
    event_id TEXT PRIMARY KEY REFERENCES job_events(id), format TEXT, minutes INTEGER
);
CREATE TABLE IF NOT EXISTS interview_steps(
    event_id TEXT PRIMARY KEY REFERENCES job_events(id), instruction TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS interview_questions(
    question TEXT PRIMARY KEY REFERENCES digests(id), job TEXT NOT NULL, kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS job_receipts(
    job TEXT, day TEXT, channel TEXT, reference TEXT, PRIMARY KEY(job,channel,reference)
);
CREATE TABLE IF NOT EXISTS job_answers(
    job TEXT, question TEXT, answer TEXT, updated TEXT, PRIMARY KEY(job,question)
);
CREATE TABLE IF NOT EXISTS offers(job TEXT PRIMARY KEY, ctc REAL);
CREATE TABLE IF NOT EXISTS application_materials(
    job TEXT, day TEXT, resume TEXT, example TEXT, PRIMARY KEY(job, day)
);
CREATE TABLE IF NOT EXISTS gmail_drafts(
    job TEXT PRIMARY KEY, page TEXT, sender TEXT, resume TEXT, sha256 TEXT, created TEXT
);
CREATE TABLE IF NOT EXISTS portal_claims(
    job TEXT PRIMARY KEY REFERENCES jobs(id), owner TEXT NOT NULL, claimed TEXT NOT NULL, pending TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS form_stops(
    event_id TEXT PRIMARY KEY REFERENCES job_events(id), reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS delivery_failures(
    event_id TEXT PRIMARY KEY REFERENCES job_events(id), evidence TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS employer_pauses(
    company TEXT PRIMARY KEY COLLATE NOCASE, reason TEXT NOT NULL, review_on TEXT NOT NULL, changed TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS drafts(
    job TEXT PRIMARY KEY, recipient TEXT, subject TEXT, body TEXT, verified INTEGER, updated TEXT
);
CREATE TABLE IF NOT EXISTS writing(
    id TEXT PRIMARY KEY, job TEXT, heading TEXT, subject TEXT, body TEXT, link TEXT
);
CREATE TABLE IF NOT EXISTS imports(source TEXT PRIMARY KEY, fingerprint TEXT);
CREATE TABLE IF NOT EXISTS digests(
    id TEXT PRIMARY KEY, day TEXT, title TEXT, question TEXT, answer TEXT, url TEXT
);
CREATE TABLE IF NOT EXISTS board_checks(
    board TEXT PRIMARY KEY, day TEXT, observation TEXT
);
"""


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()[:24]


def identity(url):
    canonical = posting_key(link_url(url))
    return re.sub(r"(?:/application|/confirmation|#app)$", "", canonical)


def lead_site(url):
    return LEAD_SITES.get((urlsplit(url).hostname or "").removeprefix("www."))


def board_post(url):
    """Return a public provider, account and requisition. Never use a supplied host as a feed."""
    address = urlsplit(url)
    if address.scheme != "https" or address.netloc.lower() != address.hostname:
        return
    path = address.path.strip("/").split("/")
    if len(path) < 2 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", path[0]):
        return
    tenant, *parts = path
    host = address.hostname
    if host in ("boards.greenhouse.io", "job-boards.greenhouse.io"):
        if len(parts) == 2 and parts[0] == "jobs" and parts[1].isdecimal():
            return "greenhouse", tenant, parts[1]
    if host == "jobs.smartrecruiters.com":
        code = parts[0].split("-",1)[0]
        if len(parts) == 1 and code.isdecimal():
            return "smart", tenant, code
    if host in ("jobs.lever.co", "jobs.ashbyhq.com"):
        if (parts[1:] in ([], ["apply"], ["application"], ["confirmation"])
                and re.fullmatch(r"[a-zA-Z0-9_-]{3,100}",parts[0])):
            return ("lever" if host == "jobs.lever.co" else "ashby"), tenant, parts[0]
    if (account := re.fullmatch(r"([a-z0-9][a-z0-9-]{0,61}[a-z0-9])\.recruitee\.com",host)):
        if (tenant=="o" and parts[1:] in ([],["c","new"])
                and re.fullmatch(r"[a-zA-Z0-9_-]{1,200}",parts[0])):
            return "recruitee",account[1],parts[0]


def listing_key(url):
    """Compare employer redirects without changing existing ledger or job IDs."""
    canonical = identity(url)
    parsed = urlsplit(canonical)
    host = parsed.hostname.removeprefix("www.")
    query = parse_qs(parsed.query)
    if board := board_post(canonical):
        kind, tenant, code = board
        return kind, tenant.casefold(), code
    if host == "linkedin.com" or host.endswith(".linkedin.com"):
        job = re.search(r"/jobs/view/(?:[^/]+-)?(\d+)$", parsed.path)
        code = job[1] if job else query.get("currentJobId", [""])[0]
        if code.isdigit():
            return "linkedin.com", code
    if host.endswith(".myworkdayjobs.com"):
        job = re.search(r"/job/(?:[^/]+/)*[^/]+_([A-Za-z0-9-]+)(?:/apply)?$",parsed.path)
        if job:
            return host, job[1]
    if host == "apply.workable.com":
        if job := re.fullmatch(r"/([^/]+)/j/([A-Za-z0-9]+)(?:/apply)?",parsed.path):
            return host, job[1].casefold(), job[2]
    if host in ("amazon.jobs","atoz.amazon","google.com","apply.careers.microsoft.com","careers.americanexpress.com","wellfound.com"):
        if job := re.search(r"/(?:jobs|jobs/results|job)/(\d{6,})(?:[-/]|$)",parsed.path):
            return ("amazon.jobs" if host=="atoz.amazon" else host),job[1]
    code = query.get("gh_jid", [""])[0]
    if code.isdigit():
        return host, code
    if job := re.search(r"/(?:careers/)?jobs/(\d+)$", parsed.path):
        return host, job[1]
    return canonical


def listing_keys(url):
    key = listing_key(url)
    keys = {key}
    # A branded careers page may link to the same account's hosted Greenhouse form.
    if isinstance(key,tuple) and len(key)==2 and ("gh_jid=" in url or "/careers/jobs/" in url):
        tenant = key[0].removeprefix("careers.").removeprefix("jobs.").split(".")[0]
        keys.add(("greenhouse",tenant,key[1]))
    return keys


def existing(db, url, purpose):
    direct = db.execute("SELECT id FROM jobs WHERE posting=? AND purpose=?", (identity(url),purpose)).fetchone()
    if direct:
        return direct
    keys = listing_keys(url)
    if any(isinstance(key,tuple) for key in keys):
        return next((row for row in db.execute("SELECT id,url FROM jobs WHERE purpose=?", (purpose,))
                     if keys.intersection(listing_keys(row["url"]))), None)


def ensure_job(db, company, title, location, url, purpose="Application", note="", contact=""):
    key = identity(url)
    job = existing(db, url, purpose)
    if job:
        db.execute("""UPDATE jobs SET contact=coalesce(nullif(contact,''),?),note=coalesce(nullif(note,''),?),
                      location=coalesce(nullif(location,''),?) WHERE id=?""", (contact, note, location, job["id"]))
        return job["id"]
    job_id = digest(key + "|" + purpose)
    db.execute("""INSERT INTO jobs(id,posting,company,title,location,url,purpose,note,stage,contact,updated)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
               (job_id, key, company, title, location, url, purpose, note.strip(), "Shortlisted", contact, now()))
    return job_id


def interview_info(db, key, mode, minutes):
    if mode and mode not in INTERVIEW_FORMATS:
        raise ValueError("Choose an interview type.")
    if minutes not in (None, "") and (not str(minutes).isdecimal() or not 1 <= int(minutes) <= 1440):
        raise ValueError("Enter the interview length in whole minutes.")
    if mode or minutes:
        db.execute("INSERT OR REPLACE INTO interview_rounds VALUES (?,?,?)", (key, mode or "", int(minutes) if minutes else None))


def event(db, job_id, day, stage, detail, link="", recipient="", subject="", body="", origin="Tracker", event_id=None):
    if stage not in STAGES:
        raise ValueError("Choose a valid application stage.")
    key = event_id or digest("|".join((origin, job_id, day, stage, detail, link, recipient, subject, body)))
    inserted = db.execute("""INSERT OR IGNORE INTO job_events VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                          (key, job_id, day, stage, detail, link, recipient, subject, body, origin, now()))
    if not inserted.rowcount:
        return key
    if stage not in ("Shortlisted","Form started"):
        db.execute("DELETE FROM portal_claims WHERE job=?", (job_id,))
    submitted = day if stage in ("Emailed", "Applied") else ""
    # A late acknowledgement belongs in the timeline without displacing a reply or interview.
    db.execute("""UPDATE jobs SET stage=CASE WHEN ? AND stage IN
                  ('Replied','Followed up','Interview','Interview completed','Offer','Accepted','Closed')
                  THEN stage ELSE (SELECT stage FROM job_events WHERE job=jobs.id
                  ORDER BY day DESC,rowid DESC LIMIT 1) END,updated=?,version=version+1,
                  submitted=CASE WHEN ?!='' AND (submitted='' OR submitted>?) THEN ? ELSE submitted END,
                  contact=coalesce(nullif(contact,''),?) WHERE id=?""",
               (bool(submitted) and origin=="Tracker", now(), submitted, submitted, submitted, recipient.split(" (cc")[0], job_id))
    return key


def import_saved(db, saved, source):
    if not isinstance(saved, dict) or not all(isinstance(saved.get(field), list) for field in ("jobs", "resources")):
        raise ValueError("The existing dashboard data could not be read.")
    fingerprint = digest(json.dumps(saved, sort_keys=True))
    if db.execute("SELECT 1 FROM imports WHERE source=? AND fingerprint=?", (source, fingerprint)).fetchone():
        return
    for resource in saved["resources"]:
        db.execute("""INSERT INTO saved_links VALUES(?,?,?,?,?) ON CONFLICT(url) DO UPDATE
                      SET complete=max(complete,excluded.complete)""",
                   (link_url(resource["url"]), text_field(resource["title"]), resource.get("track", ""),
                    resource.get("task", ""), bool(resource.get("complete"))))
    for item in saved["jobs"]:
        job_id = ensure_job(db, item["company"], item["title"], item.get("location", ""),
                            item["url"], note=item.get("note", ""), contact=item.get("applicationEmail", ""))
        draft = item.get("draft")
        verified = False
        if draft:
            try:
                checked_draft({**draft, "url":item["url"]})
                verified = True
            except ValueError:
                pass  # Keep incomplete drafts editable, never eligible for sending.
            db.execute("INSERT OR IGNORE INTO drafts VALUES(?,?,?,?,?,?)",
                       (job_id, draft.get("recipient",""), draft.get("subject",""), draft.get("body",""), verified, now()))
        existing = db.execute("SELECT stage FROM jobs WHERE id=?", (job_id,)).fetchone()[0]
        stage = item.get("status")
        if item.get("delivery") == "uncertain":
            stage = "Check delivery"
        elif item.get("delivery") == "sent" and stage not in ("Applied", "Interview", "Offer", "Closed"):
            stage = "Emailed"
        elif stage == "Ready to apply" and not verified:
            stage = "Drafting"
        if existing == "Shortlisted" and stage in STAGES and stage != existing:
            event(db, job_id, "", stage, "Imported from the previous dashboard. Original date unavailable.", origin=source)
    db.execute("INSERT OR REPLACE INTO imports VALUES(?,?)", (source, fingerprint))


def reconcile(db, tracker_path=TRACKER):
    from tracker import ingest
    if not db.execute("SELECT 1 FROM imports WHERE source='Starter'").fetchone():
        import_saved(db,json.loads((ROOT / "starters.json").read_text()),"Starter")
        if not tracker_path.exists():
            start = today()
            db.execute("UPDATE preferences SET start=?, interviewBy=?, hireBy=?, floor=0, years=NULL",
                       tuple((start+timedelta(days=offset)).isoformat() for offset in (0,30,60)))
    if not tracker_path.is_file():
        if not db.execute("SELECT 1 FROM imports WHERE source='Tracker'").fetchone():
            return "Set up your private tracker before outreach."
        return "The private tracker is missing. Showing the last imported records."
    contents = tracker_path.read_text(encoding="utf-8")
    fingerprint = digest("delivery-evidence\n" + contents)
    if not db.execute("SELECT 1 FROM imports WHERE source='Tracker' AND fingerprint=?", (fingerprint,)).fetchone():
        ingest(db, contents)
        db.execute("INSERT OR REPLACE INTO imports VALUES('Tracker',?)", (fingerprint,))
    return ""


def limits(db, day):
    row = db.execute("SELECT applications,cold FROM daily_limits WHERE day<=? ORDER BY day DESC LIMIT 1",(day,)).fetchone()
    if row:
        return dict(row)
    return TARGETS if day>=GOAL_START else dict(applications=10,cold=5)


def preferences(db):
    prefs = dict(db.execute("SELECT * FROM preferences").fetchone())
    del prefs["id"]
    if not prefs["start"]:
        prefs.update(start=GOAL_START,interviewBy=INTERVIEW_BY,hireBy=HIRE_BY)
    prefs.update(limits(db,today().isoformat()))
    prefs.update(stretch=bool(prefs["stretch"]), fresh=bool(prefs["fresh"]),
                 companies=[r[0] for r in db.execute("SELECT company FROM priority_companies ORDER BY company")],
                 skills=[r[0] for r in db.execute("SELECT skill FROM search_skills ORDER BY skill")])
    return prefs


def save_preferences(db, data):
    import assist
    if (data.get("provider") not in ("", *assist.NAMES) or data.get("scope") not in ("india","remote","world")
            or type(data.get("age")) is not int or data["age"] not in (0,1,3,7,30,90)
            or any(type(data.get(k)) is not bool for k in ("stretch","fresh"))):
        raise ValueError("Choose a supported provider and search filters.")
    if (data["years"] is not None and (type(data["years"]) is not int or not 0 <= data["years"] <= 70)
            or type(data.get("floor")) not in (int,float) or not 0 <= data["floor"] <= 10000):
        raise ValueError("Check your years of experience and minimum pay.")
    skills = data.get("skills")
    if (not isinstance(skills,list) or len(skills)>60 or any(not isinstance(s,str)
            or not 1<=len(s.strip())<=50 or not s.isprintable() or "," in s or "@" in s for s in skills)):
        raise ValueError("Enter up to 60 skill names of 50 characters or fewer.")
    companies = data.get("companies")
    if companies is not None and (not isinstance(companies,list) or len(companies)>100 or any(
            not isinstance(s,str) or not 1<=len(s.strip())<=120 or not s.isprintable() or not re.search(r"\w",s)
            or re.search(r"[,/@]",s) for s in companies)):
        raise ValueError("Enter up to 100 employer names, separated by commas.")
    if any(type(data.get(k)) is not int or not 0<=data[k]<=maximum for k,maximum in TARGETS.items()):
        raise ValueError("Use daily limits up to 30 applications and 15 cold emails.")
    if any(type(data.get(k)) not in (float,int) or not 0<data[k]<=10000
           for k in ("targetPay","currentPay") if k=="targetPay" or data[k] is not None):
        raise ValueError("Use positive amounts in lakhs for offer comparisons.")
    try:
        dates = [data[k] for k in ("start","interviewBy","hireBy")]
        if any(date.fromisoformat(d).isoformat()!=d for d in dates) or dates!=sorted(dates):
            raise ValueError
    except (TypeError,ValueError,KeyError):
        raise ValueError("Choose a start date, then interview and hiring dates in order.") from None
    db.execute("""UPDATE preferences SET provider=:provider, scope=:scope, age=:age, stretch=:stretch,
                  fresh=:fresh, years=:years, floor=:floor, start=:start, interviewBy=:interviewBy,
                  hireBy=:hireBy, currentPay=:currentPay, targetPay=:targetPay WHERE id=1""", data)
    day = today().isoformat()
    if any(data[k]!=v for k,v in limits(db,day).items()):
        db.execute("INSERT OR REPLACE INTO daily_limits VALUES(?,?,?)",(day,data["applications"],data["cold"]))
    db.execute("DELETE FROM search_skills")
    db.executemany("INSERT OR IGNORE INTO search_skills VALUES (?)", ((s.strip(),) for s in skills))
    if companies is not None:
        db.execute("DELETE FROM priority_companies")
        db.executemany("INSERT OR IGNORE INTO priority_companies VALUES (?)", ((s.strip(),) for s in companies))
    return preferences(db)


def held_for_pay(job):
    return job["max_pay"] is not None and job["max_pay"] < job.get("payFloor",PAY_FLOOR) and not job["pay_reviewed"]


def form_signal(text):
    return next((reason for reason,pattern in FORM_SIGNALS.items() if re.search(pattern,text,re.I)),None)


def location_rank(location):
    for rank, geography in enumerate((r"gurugram|gurgaon", r"delhi|noida|ncr|faridabad|ghaziabad", "remote", "bengaluru|bangalore")):
        if re.search(geography, location, re.I):
            return rank
    return 4


def company_key(company):
    return re.sub(r"[\W_]+","",company.casefold())


def conversations(db):
    return {company_key(r[0]) for r in db.execute("SELECT company FROM people WHERE existing")}


def job_card(row,warm):
    job = dict(row)
    if job["purpose"]=="Cold email" and not job["pause"] and company_key(job["company"]) in warm:
        job["pause"] = "Use the existing conversation. See Find people."
    if job["lead"] and not job["blocked"] and not job["pause"]:
        current = today()
        if not (current-timedelta(days=29)).isoformat() <= job["invited"] <= current.isoformat():
            job["pause"] = "The invitation changed or expired. Review the source in Find people."
    job["payHold"] = held_for_pay(job)
    job["discovery"] = lead_site(job["url"])
    # Group older notes for review only. Never turn an inferred label into an employer pause or an answer.
    if job["stage"]=="On hold":
        job["holdReason"] = job["stop"] or ("Location or pay" if job["payHold"] else
                                             form_signal(job["last_detail"] or "") or "Review details")
    job["ready"] = bool(job["verified"] and not job["payHold"] and not job["composed"] and not job["owner"]
                        and not job["pause"] and not job["discovery"] and job["stage"] == "Ready to apply"
                        and not job["submitted"] and not job["blocked"] and not job["priorContact"])
    return job


JOB_QUERY = """SELECT j.*,d.recipient,d.subject,d.body,d.verified,o.ctc,p.owner,p.claimed,p.pending,
               l.person AS lead,
               CASE WHEN h.route='Email invited' AND h.address=j.contact COLLATE NOCASE AND h.source=j.url
                         AND h.company=j.company AND h.title=j.title AND h.location=j.location AND h.question=''
                         AND coalesce(h.years,0)<=coalesce((SELECT years FROM preferences),70)
                    THEN h.confirmed ELSE '' END AS invited,
               (SELECT floor FROM preferences) AS payFloor,
               (SELECT reason FROM employer_pauses h WHERE h.company=j.company) AS pause,
               (SELECT s.reason FROM job_events e LEFT JOIN form_stops s ON e.id=s.event_id
                  WHERE e.job=j.id AND e.stage=j.stage ORDER BY e.day DESC,e.rowid DESC LIMIT 1) AS stop,
               EXISTS(SELECT 1 FROM gmail_drafts g WHERE g.job=j.id) AS composed,
               EXISTS(SELECT 1 FROM job_events e WHERE d.recipient!='' AND e.job!=j.id
                      AND (e.recipient=d.recipient COLLATE NOCASE OR
                           instr(lower(' '||replace(replace(e.recipient,',',' '),')',' ')||' '),lower(' '||d.recipient||' '))>0)
                      AND (e.stage IN ('Emailed','Replied','Failed','Check delivery','Followed up','Applied')
                           OR (e.stage='Gmail draft' AND EXISTS(SELECT 1 FROM gmail_drafts g WHERE g.job=e.job)))) AS priorContact,
               EXISTS(SELECT 1 FROM job_events e WHERE e.job=j.id AND e.stage IN
                      ('Check delivery','Emailed','Applied','Replied','Followed up','Interview','Interview completed','Offer','Accepted','Failed')) AS blocked,
               (SELECT stage FROM job_events e WHERE e.job=j.id AND e.stage IN
                      ('Check delivery','Emailed','Applied','Replied','Interview','Offer','Failed')
                      ORDER BY e.day DESC,e.rowid DESC LIMIT 1) AS delivery,
               (SELECT coalesce(f.evidence,e.detail) FROM job_events e LEFT JOIN delivery_failures f ON f.event_id=e.id
                  WHERE e.job=j.id AND e.stage=j.stage
                  ORDER BY e.day DESC,e.rowid DESC LIMIT 1) AS last_detail
               FROM jobs j LEFT JOIN drafts d ON j.id=d.job LEFT JOIN offers o ON o.job=j.id
               LEFT JOIN portal_claims p ON p.job=j.id LEFT JOIN lead_drafts l ON l.job=j.id
               LEFT JOIN people h ON h.id=l.person"""


def card(db, job_id):
    row = db.execute(JOB_QUERY + " WHERE j.id=?", (job_id,)).fetchone()
    if not row:
        raise ValueError("Choose a job from the pipeline.")
    return job_card(row,conversations(db))


def action_for(job, day):
    if job["stage"] in ("Closed", "Accepted"):
        return None
    if job["stage"] == "Offer":
        return (0, "Review offer and compensation")
    if job["stage"] == "Interview":
        return (0, "Prepare for the interview")
    if job["pending"]:
        return (1, "Check submission before any retry")
    if job["owner"]:
        return (3, "Reserved for personal review" if job["owner"]=="Personal review" else "Reserved by another run")
    if job.get("holdReason") and job["holdReason"]!="Review details":
        return (4, job["holdReason"])
    if job["pause"] and not job["blocked"]:
        return (6, "Employer paused")
    if job["delivery"] == "Check delivery":
        return (3, "Verify delivery before retrying")
    if job["delivery"] == "Failed":
        return (8, "Check the failed address")
    if job["follow_date"] and job["follow_date"] <= day:
        return (0, "Follow up today")
    if job["stage"] == "Replied":
        return (1, "Respond to the employer")
    if job["composed"] and not job["blocked"]:
        return (3, "Check Gmail and record the result")
    if job["stage"] == "Emailed" and job["submitted"] and job["contact"] and not job["follow_date"] and not job["payHold"]:
        if (date.fromisoformat(day) - date.fromisoformat(job["submitted"])).days >= 7:
            return (4, "Check for a reply before following up")
    if job["payHold"] and not job["blocked"]:
        return (4, "Review the salary range")
    if job["stage"] == "Form started" and not job["blocked"]:
        return (4, "Continue the application")
    if job["ready"]:
        return (5, "Review application draft")
    if job["priorContact"] and not job["blocked"]:
        return (6, "Review previous contact with this address")
    if job["stage"] == "On hold":
        return (6, "Resolve the hold")
    if job["stage"] == "Drafting":
        return (7, "Finish the draft")
    if job["stage"] == "Shortlisted":
        return (9, "Verify the employer link" if job["discovery"] else "Review the opening")
    return None


def daily_counts(jobs, day):
    counts = dict(applications=0, cold=0, interviews=0, failed=0)
    for job in jobs:
        if job["submitted"] == day and job["delivery"] not in ("Failed", "Check delivery"):
            counts[CHANNELS[job["purpose"]]] += 1
        if job["firstInterview"] == day:
            counts["interviews"] += 1
        if job["delivery"] == "Failed" and job["submitted"] == day:
            counts["failed"] += 1
    return counts


def outcomes(jobs, history, current, prefs):
    # A later offer, rejection or second interview must not erase or double count a first invitation.
    first,formats,materials = {},{},{}
    for item in history:
        if item["day"] and item["day"] <= current:
            first.setdefault(item["job"], {})[item["stage"]] = item["day"]
            if item["stage"] == "Interview":
                formats[item["job"]] = item["format"] or "Unspecified"
            if item.get("resume"):
                materials[item["job"],item["day"]] = item["resume"]
    def empty():
        return dict(sent=0, failed=0, replies=0, interviews=0, offers=0)
    channels = {key:empty() for key in ("Portal", "Application email", "Cold email")}
    resumes = {}
    since = (date.fromisoformat(current) - timedelta(days=29)).isoformat()
    invited, offers, accepted = [], [], []
    for job in jobs:
        stages = first.get(job["id"], {})
        job["firstInterview"] = stages.get("Interview","")
        if prefs["start"] <= job["firstInterview"] <= prefs["interviewBy"]:
            invited.append(job["id"])
        if prefs["start"] <= stages.get("Offer","") <= prefs["hireBy"]:
            offers.append(job["id"])
        if prefs["start"] <= stages.get("Accepted","") <= prefs["hireBy"]:
            accepted.append(job["id"])
        name = "Cold email" if job["purpose"] == "Cold email" else (
            "Application email" if stages.get("Emailed")==job["submitted"] else "Portal")
        job["channel"] = name if job["submitted"] else ""
        if not since <= job["submitted"] <= current or job["delivery"]=="Check delivery":
            continue
        resume = materials.get((job["id"],job["submitted"]), "Version unrecorded")
        for bucket in (channels[name],resumes.setdefault(resume,empty())):
            if job["delivery"]=="Failed":
                bucket["failed"] += 1
                continue
            bucket["sent"] += 1
            bucket["replies"] += bool(stages.keys() & {"Replied","Interview","Offer","Accepted"})
            bucket["interviews"] += "Interview" in stages
            bucket["offers"] += "Offer" in stages or "Accepted" in stages
    by_format = {name:sum(formats[key]==name for key in invited) for name in (*INTERVIEW_FORMATS,"Unspecified")}
    return dict(start=prefs["start"], interviewBy=prefs["interviewBy"], hireBy=prefs["hireBy"], minimum=5, stretch=10, invited=invited,
                formats=by_format, resumes=resumes,
                offers=offers, accepted=accepted, channels=channels, since=since,
                currentPay=prefs["currentPay"],targetPay=prefs["targetPay"])


def pipeline(db, day=None):
    current = today().isoformat()
    day = day or current
    date.fromisoformat(day)
    warm = conversations(db)
    jobs = [job_card(row,warm) for row in db.execute(JOB_QUERY + " ORDER BY j.updated DESC,j.rowid DESC")]
    jobs.sort(key=lambda row: location_rank(row["location"]))
    actions = []
    for job in jobs:
        action = action_for(job, current)
        if action:
            actions.append({"job": job["id"], "priority": action[0], "label": action[1]})
    actions.sort(key=lambda item: item["priority"])
    activity = rows(db, """SELECT e.day,e.stage,e.job,coalesce(f.evidence,e.detail) AS detail,e.recipient,e.subject,e.body,e.origin,e.link,
                           m.resume,m.example,i.format,i.minutes,s.instruction
                           FROM job_events e LEFT JOIN interview_rounds i ON i.event_id=e.id
                           LEFT JOIN delivery_failures f ON f.event_id=e.id
                           LEFT JOIN interview_steps s ON s.event_id=e.id
                           LEFT JOIN application_materials m ON m.job=e.job AND m.day=e.day
                           AND e.stage IN ('Applied','Emailed','Check delivery')
                           ORDER BY e.day DESC,e.rowid DESC""")
    prefs = preferences(db)
    campaign = outcomes(jobs,activity,current,prefs)
    actual = daily_counts(jobs,current)
    remaining = {k:max(0,prefs[k]-actual[k]) for k in TARGETS}
    available = remaining.copy()
    for job in jobs:
        if (job["composed"] or job["owner"]) and not job["blocked"]:
            key = CHANNELS[job["purpose"]]
            available[key] = max(0,available[key]-1)
    return dict(jobs=jobs, preferences=prefs, stages=STAGES, formStops=FORM_STOPS, actions=actions, counts=daily_counts(jobs,day), date=current, events=activity,
                available=available, selectedDay=day, conversations=sorted(warm), pauses=rows(db,"SELECT * FROM employer_pauses ORDER BY company"),
                interviewFormats=INTERVIEW_FORMATS, answers=rows(db, "SELECT * FROM job_answers"),
                targets=limits(db,day), remaining=remaining, campaign=campaign,
                writing=rows(db, "SELECT job,heading,subject,body,link FROM writing ORDER BY rowid"),
                boards=rows(db, "SELECT * FROM board_checks ORDER BY board"),
                receipts=rows(db, "SELECT * FROM job_receipts ORDER BY day DESC,rowid"),
                digests=rows(db, """SELECT d.*,q.job,q.kind FROM digests d
                                     LEFT JOIN interview_questions q ON q.question=d.id ORDER BY d.day DESC,d.rowid"""))


def gmail_thread(link):
    """Only a link to a specific conversation is usable as manual evidence."""
    address = urlsplit(link)
    return (address.scheme == "https" and address.netloc == "mail.google.com"
            and re.fullmatch(r"/mail/(?:u/\d+/)?", address.path)
            and re.fullmatch(r"(?:sent|all)/[A-Za-z0-9_-]{12,}", address.fragment))


def pay_fields(data):
    values = []
    for key in ("min_pay", "max_pay"):
        raw = data.get(key)
        amount = float(raw) if raw not in (None, "") else None
        if amount is not None and (not math.isfinite(amount) or not 0 < amount <= 10000):
            raise ValueError("Enter positive annual pay in lakhs.")
        values.append(amount)
    if all(values) and values[0] > values[1]:
        raise ValueError("The maximum must be at least the minimum.")
    return values


def portal_action(db, job, data):
    """Reserve before entering data. Persist intent before a potentially irreversible click."""
    owner = text_field(data.get("owner",""),90).strip()
    if not owner or not owner.isprintable():
        raise ValueError("Name the person or run reserving this application.")
    action = data["action"]
    key = job["id"]
    if action=="release_form":
        if job["owner"]!=owner or data.get("unsent") is not True:
            raise ValueError("Verify the form was not submitted before releasing it.")
        if job["pending"]:
            raise ValueError("Record a confirmed submission or Check delivery before continuing.")
        db.execute("DELETE FROM portal_claims WHERE job=?",(key,))
    else:
        if (job["purpose"]!="Application" or job["blocked"] or job["submitted"] or job["composed"] or job["pause"]
                or job["stage"] not in ("Shortlisted","Form started") or job["payHold"] or job["pending"]):
            raise ValueError("Check the prior attempt, salary or hold before starting another form.")
        duplicate_guard(db,job)
        if action=="reserve":
            if job["owner"]:
                raise ValueError("Another review already owns this form.")
            if not pipeline(db)["available"]["applications"]:
                raise ValueError("All application slots are used or reserved.")
            db.execute("INSERT INTO portal_claims VALUES(?,?,?,'')",(key,owner,now()))
        else:
            if job["owner"]!=owner or data.get("reviewed") is not True:
                raise ValueError("Only the current reviewer may confirm a checked form.")
            state = pipeline(db)
            reserved = sum(bool(j["owner"] or j["composed"]) and not j["blocked"]
                           for j in state["jobs"] if j["purpose"]=="Application")
            if reserved>state["remaining"]["applications"]:
                raise ValueError("Reconcile the daily limit before proceeding.")
            db.execute("UPDATE portal_claims SET pending=? WHERE job=?",(now(),key))
    db.execute("UPDATE jobs SET version=version+1,updated=? WHERE id=?",(now(),key))


def duplicate_guard(db, job):
    keys = listing_keys(job["url"])
    for other in db.execute("""SELECT j.url FROM jobs j WHERE j.id<>? AND (j.submitted<>'' OR
        j.stage IN ('Form started','On hold','Check delivery','Failed','Gmail draft','Applied','Emailed')
        OR EXISTS(SELECT 1 FROM portal_claims p WHERE p.job=j.id)
        OR EXISTS(SELECT 1 FROM gmail_drafts g WHERE g.job=j.id))""",(job["id"],)):
        if keys.intersection(listing_keys(other[0])):
            raise ValueError("This posting already has a reservation, hold or previous attempt.")


def save_job(db, data):
    action = data.get("action")
    if action in ("pause_employer","resume_employer"):
        company = text_field(data.get("company"),200).strip()
        if not company:
            raise ValueError("Enter the employer’s name.")
        if action=="pause_employer":
            detail = text_field(data.get("detail"),500).strip()
            review = data.get("review_on") or ""
            if not detail or (review and date.fromisoformat(review)<today()):
                raise ValueError("Enter a reason and check the review date.")
            if not db.execute("INSERT OR IGNORE INTO employer_pauses VALUES(?,?,?,?)",
                              (company,detail,review,now())).rowcount:
                raise ValueError("This employer already has a pause.")
        elif not db.execute("DELETE FROM employer_pauses WHERE company=? AND changed=?",
                             (company,data.get("changed"))).rowcount:
            raise ValueError("The pause changed. Refresh the board list.")
        return {"company":company,"paused":action=="pause_employer"}
    if action == "add":
        url = link_url(data.get("url"))
        company, title = [text_field(data.get(key), 200).strip() for key in ("company", "title")]
        location = text_field(data.get("location"), 1000).strip()
        purpose = data.get("purpose", "Application")
        if not company or not title or not location or purpose not in ("Application", "Cold email"):
            raise ValueError("Enter the company, role and location.")
        if existing(db, url, purpose):
            raise ValueError("This posting is already in your pipeline.")
        job_id = ensure_job(db, company, title, location, url, purpose, text_field(data.get("note", "")))
        db.execute("UPDATE jobs SET min_pay=?,max_pay=? WHERE id=?", (*pay_fields(data), job_id))
        event(db, job_id, today().isoformat(), "Shortlisted", "Saved to the pipeline.", origin="Dashboard")
        return card(db, job_id)
    job_id = data.get("id")
    job = card(db, job_id)
    if job["version"] != data.get("version"):
        raise ValueError("This record changed. Reopen the role to see the latest activity.")
    if job["discovery"] and action in ("reserve","intent","draft"):
        raise ValueError("Save the employer’s direct posting before applying or drafting an email.")
    if action in ("reserve","release_form","intent"):
        portal_action(db,job,data)
    elif action == "stage":
        stage = data.get("stage")
        if job["pending"] and stage not in ("Applied","Check delivery","Failed"):
            raise ValueError("Verify the portal outcome or record Check delivery first.")
        if job["owner"] and stage=="Emailed":
            raise ValueError("Resolve the portal reservation before recording a separate email.")
        reason = data.get("reason","")
        if reason and (stage!="On hold" or reason not in FORM_STOPS):
            raise ValueError("Choose a valid reason for the application hold.")
        if stage in ("Ready to apply","Gmail draft"):
            raise ValueError("Verify an email draft before preparing it.")
        detail = text_field(data.get("detail", ""), 3000).strip()
        link = link_url(data["link"]) if data.get("link") else ""
        message = {key:text_field(data.get(key,""), size) for key,size in
                   (("recipient",254),("subject",240),("body",10000))} if stage in ("Emailed","Followed up") else {}
        if job["composed"] and stage=="Emailed":
            if (not gmail_thread(link) or not message["body"].strip()
                    or not message["subject"].strip() or message["recipient"].casefold()!=job["recipient"].casefold()):
                raise ValueError("Check the recipient, exact copy and Gmail Sent link before recording delivery.")
        if not (detail or link or message.get("body","").strip()):
            raise ValueError("Record the evidence or the reason for this change.")
        day = date.fromisoformat(data.get("day") or today().isoformat())
        if day > today():
            raise ValueError("Use a past or current date for an outcome.")
        if job["composed"] and stage=="Emailed":
            db.execute("""INSERT OR IGNORE INTO application_materials
                          SELECT job,?,resume,'' FROM gmail_drafts WHERE job=?""",(day.isoformat(),job_id))
        if stage in ("Offer","Accepted") and data.get("ctc") not in ("",None):
            ctc = pay_fields({"min_pay":data["ctc"]})[0]
            db.execute("INSERT OR REPLACE INTO offers VALUES (?,?)",(job_id,ctc))
        key = event(db, job_id, day.isoformat(), stage, detail, link, origin="Dashboard", **message)
        if reason:
            db.execute("INSERT OR REPLACE INTO form_stops VALUES(?,?)",(key,reason))
            if reason=="Site limit":
                db.execute("INSERT OR IGNORE INTO employer_pauses VALUES(?,?,?,?)",
                           (job["company"],detail or reason,"",now()))
        if stage == "Interview":
            interview_info(db, key, data.get("format"), data.get("minutes"))
        db.execute("UPDATE jobs SET follow_date='' WHERE id=?", (job_id,))
    elif action == "practice":
        question, answer = data.get("question"), text_field(data.get("practice", ""), 30000).strip()
        if question:
            if not db.execute("SELECT 1 FROM digests WHERE id=?", (question,)).fetchone():
                raise ValueError("Choose a question from the interview digest.")
            if answer:
                db.execute("INSERT OR REPLACE INTO job_answers VALUES(?,?,?,?)", (job_id,question,answer,now()))
            else:
                db.execute("DELETE FROM job_answers WHERE job=? AND question=?", (job_id,question))
        else:
            db.execute("UPDATE jobs SET practice=? WHERE id=?", (answer,job_id))
        db.execute("UPDATE jobs SET version=version+1,updated=? WHERE id=?", (now(),job_id))
    elif action == "edit":
        follow_date = data.get("follow_date") or ""
        if follow_date:
            date.fromisoformat(follow_date)
        low, high = pay_fields(data)
        reviewed = job["pay_reviewed"] if (low, high) == (job["min_pay"], job["max_pay"]) else 0
        db.execute("""UPDATE jobs SET min_pay=?,max_pay=?,pay_reviewed=?,follow_date=?,private_note=?,practice=?,
                      version=version+1,updated=? WHERE id=?""",
                   (low, high, reviewed, follow_date, text_field(data.get("private_note", "")),
                    text_field(data.get("practice", ""), 30000), now(), job_id))
    elif action == "pay":
        if not held_for_pay(job) or job["blocked"]:
            raise ValueError("This opening does not need a salary decision.")
        db.execute("UPDATE jobs SET pay_reviewed=1,version=version+1,updated=? WHERE id=?", (now(), job_id))
        event(db, job_id, today().isoformat(), job["stage"], f"Reviewed the ₹{job['max_pay']:g} LPA ceiling.", origin="Dashboard")
    elif action == "release":
        if not job["composed"] or job["blocked"] or data.get("discarded") is not True:
            raise ValueError("Check Gmail Sent and discard any unused draft before editing.")
        db.execute("DELETE FROM gmail_drafts WHERE job=?", (job_id,))
        db.execute("UPDATE drafts SET verified=0 WHERE job=?", (job_id,))
        event(db,job_id,today().isoformat(),"Drafting","Confirmed unsent and cleared the Gmail draft.",
              origin="Dashboard",event_id=digest(job_id+str(job["version"])))
    elif action == "draft":
        if job["blocked"] or job["composed"] or job["owner"] or job["pause"] or job["stage"] in ("On hold", "Closed"):
            raise ValueError("This role has a hold or a previous attempt. Check the history.")
        draft = {key: text_field(data.get(key, "")).strip() for key in ("recipient", "subject", "body")}
        verified = data.get("verified") is True
        if job["lead"] and draft["recipient"].casefold()!=job["contact"].casefold():
            raise ValueError("Use the address from the verified invitation.")
        if verified:
            checked_draft(dict(**draft, url=job["url"], verified=True))
        elif not any(draft.values()):
            raise ValueError("Enter a recipient, subject or message to save.")
        db.execute("INSERT OR REPLACE INTO drafts VALUES(?,?,?,?,?,?)",
                   (job_id, draft["recipient"], draft["subject"], draft["body"], verified, now()))
        db.execute("UPDATE jobs SET stage=?,updated=?,version=version+1 WHERE id=?",
                   ("Ready to apply" if verified else "Drafting", now(), job_id))
    else:
        raise ValueError("Choose a job action.")
    return card(db, job_id)


def prepare_batch(db, data):
    requested = data.get("drafts")
    limit = data.get("limit")
    if type(limit) is not int or not 1 <= limit <= 50 or not isinstance(requested, list) or not requested:
        raise ValueError("Preview one to fifty drafts.")
    selected = []
    seen = set()
    recipients = set()
    remaining = pipeline(db)["available"]
    for draft in requested[:limit]:
        checked_draft(draft)
        job = card(db, draft["id"])
        keys = listing_keys(job["url"])
        if not job["ready"] or keys.intersection(seen) or job["version"] != draft.get("version"):
            raise ValueError("One or more drafts changed or need review. Refresh the preview.")
        duplicate_guard(db,job)
        if any(job[key] != draft.get(key) for key in ("url", "subject", "recipient", "body")):
            raise ValueError("Review the latest draft before sending.")
        address = draft["recipient"].casefold()
        if address in recipients:
            raise ValueError("Review the two drafts addressed to the same inbox.")
        recipients.add(address)
        channel = CHANNELS[job["purpose"]]
        if not remaining[channel]:
            raise ValueError("The daily target for this channel is covered. Check any open Gmail drafts.")
        remaining[channel] -= 1
        seen.update(keys)
        selected.append(draft)
    return selected


def record_results(db, drafts, results):
    for draft, result in zip(drafts, results, strict=True):
        if result["previous"]:
            event(db, draft["id"], today().isoformat(), "Check delivery",
                  "The delivery ledger already has this posting. No new email was sent. Check the original record.", origin="SMTP")
            continue
        stage, note = {
            "sent": ("Emailed", "Mail server accepted the message."),
            "uncertain": ("Check delivery", "Delivery is uncertain. Check the mailbox before taking action."),
            "rejected": ("Failed", "The mail server rejected this send. Check the address and account before any retry.")
        }[result["status"]]
        event(db, draft["id"], today().isoformat(), stage, note,
              recipient=draft["recipient"], subject=draft["subject"], body=draft["body"], origin="SMTP",
              event_id=digest("delivery:" + posting_key(draft["url"])))
