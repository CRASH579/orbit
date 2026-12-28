"""Private hiring leads. Public postings give research directions, never inferred recipients."""

from datetime import timedelta, date
import re
from urllib.parse import urlsplit

import jobs
from jobs import company_key
from mailer import EMAIL
import openings
from study import link_url, rows, text_field, today

ROUTES = ("DM invited", "Email invited", "Apply by email", "Apply online", "Research only")
SEGMENTS = ("Big tech", "AI lab", "Other")


def public_link(raw):
    url = link_url(raw)
    parsed = urlsplit(url)
    if (parsed.scheme!="https" or parsed.netloc!=parsed.hostname or not re.fullmatch(r"[\w.-]+\.[a-z]{2,}",parsed.hostname)
            or parsed.hostname.endswith((".internal",".local",".localhost",".home.arpa"))
            or parsed.hostname in ("mail.google.com","outlook.live.com","outlook.office.com")
            or "\\" in url or not url.isprintable() or re.search(r"(?i)[?&](?:token|key|auth|email|code|signature)=",url)):
        raise ValueError("Use a public HTTPS link to the hiring post or employer.")
    return url


def save(db, data):
    def clean(field,limit):
        return " ".join(text_field(data.get(field,""),limit).split())
    info = {k:clean(k,200) for k in ("name","company","title","location")}
    info.update(evidence=clean("evidence",800),question=clean("question",500))
    if not all(info[k] for k in ("name","company","title","location","evidence")):
        raise ValueError("Include the person or team, employer, role, location and hiring evidence.")
    route,segment = data.get("route"),data.get("segment")
    if route not in ROUTES or segment not in SEGMENTS:
        raise ValueError("Choose the employer type and the route the source offers.")
    addresses = EMAIL.findall(info["evidence"])
    address = ""
    if route in ("Email invited","Apply by email"):
        if len(addresses)!=1 or len(addresses[0])>254 or not openings.invitation(info["evidence"]):
            raise ValueError("Paste the public recruiting invitation including one exact address.")
        if route=="Email invited" and re.search(r"\b(?:apply|applications?|résumés?|resumes?|cvs?|portfolios?)\b",EMAIL.sub("",info["evidence"]),re.I):
            raise ValueError("Use Apply by email for an application or résumé request.")
        address = addresses[0]
    elif addresses:
        raise ValueError("Leave out addresses unless the source explicitly invites email.")
    years = data.get("years")
    if years is not None and (type(years) not in (int,float) or not 0<=years<=70):
        raise ValueError("Check the minimum years or leave it blank.")
    confirmed = text_field(data.get("confirmed",""),10)
    if confirmed and (date.fromisoformat(confirmed).isoformat()!=confirmed or confirmed>today().isoformat()):
        raise ValueError("Check the date of the hiring signal.")
    existing = data.get("existing",False)
    if type(existing) is not bool:
        raise ValueError("Check the existing conversation setting.")
    source = public_link(data.get("source",""))
    opening = public_link(data["opening"]) if data.get("opening") else ""
    key = data.get("id") or jobs.digest(source+"|"+info["name"].casefold())
    info.update(id=key,source=source,opening=opening,route=route,segment=segment,address=address,
                years=years,confirmed=confirmed,checked=today().isoformat(),existing=existing)
    if db.execute("""SELECT 1 FROM people WHERE id<>:id AND
              ((:address<>'' AND address=:address) OR (company=:company COLLATE NOCASE AND name=:name COLLATE NOCASE))""",info).fetchone():
        raise ValueError("This person or address is already saved. Update the original source.")
    if data.get("id"):
        fields = ",".join(f"{k}=:{k}" for k in info if k!="id")
        if not db.execute(f"UPDATE people SET {fields},version=version+1 WHERE id=:id AND version=:version",
                          dict(info,version=data.get("version"))).rowcount:
            raise ValueError("The lead changed. Reopen it before saving.")
        linked = db.execute("SELECT job FROM lead_drafts WHERE person=?",(key,)).fetchone()
        if linked and not jobs.card(db,linked[0])["blocked"]:
            # A reviewed message belongs to the invitation the writer saw. Keep its text for re-review.
            db.execute("UPDATE drafts SET verified=0 WHERE job=?",(linked[0],))
            db.execute("""UPDATE jobs SET version=version+1,note=?,
                       stage=CASE WHEN stage='Ready to apply' THEN 'Drafting' ELSE stage END WHERE id=?""",
                       (info["name"]+" · "+info["evidence"],linked[0]))
    elif not db.execute(f"INSERT OR IGNORE INTO people({','.join(info)}) VALUES({','.join(':'+k for k in info)})",info).rowcount:
        raise ValueError("Already saved. Update the original source.")
    return {"id":key}


def history(state):
    """Use the same employer and mailbox history for the shortlist and the draft handoff."""
    since = (today()-timedelta(days=29)).isoformat()
    stopped = {company_key(p["company"]):"Employer paused" for p in state["pauses"]}
    addresses, links = set(),set()
    for event in state["events"]:
        addresses.update(a.casefold() for a in EMAIL.findall(event["recipient"] or ""))
    for job in state["jobs"]:
        for field in ("recipient","contact"):
            addresses.update(a.casefold() for a in EMAIL.findall(job[field] or ""))
        links.update(jobs.listing_keys(job["url"]))
        company = company_key(job["company"])
        if (job["owner"] or job["composed"] and not job["blocked"] or job["stage"] in ("On hold","Form started","Ready to apply","Drafting")
                or job["stage"]=="Shortlisted" and job["purpose"]=="Cold email"):
            stopped.setdefault(company,"Check existing work")
        if job["delivery"] in ("Check delivery","Failed"):
            stopped.setdefault(company,"Check delivery history")
        if job["submitted"]>=since:
            stopped.setdefault(company,"Contacted in the past 30 days")
    return stopped,addresses,links


def rank(db, state, prior, skills=()):
    stopped,addresses,links = prior
    prefs = state["preferences"]
    skills = set(skills).union(prefs["skills"])
    terms = openings.skill_pattern(skills)
    preferred = {company_key(c) for c in prefs["companies"]}
    warm = set(state["conversations"])
    linked = {j["lead"] for j in state["jobs"] if j["lead"]}
    since = (today()-timedelta(days=29)).isoformat()
    people = rows(db,"SELECT * FROM people ORDER BY confirmed DESC,company,name")
    for p in people:
        company = company_key(p["company"])
        hold = stopped.get(company,"")
        if company in warm:
            hold = "Use the existing conversation"
        elif p["address"].casefold() in addresses:
            hold = "Address already used or drafted"
        elif any(links.intersection(jobs.listing_keys(url)) for url in (p["source"],p["opening"]) if url):
            hold = "Source already tracked"
        elif p["id"] in linked:
            hold = "Check the linked email"
        years = p["years"]
        if years is not None and prefs["years"] is not None and years>prefs["years"]:
            hold = hold or f"Requires {years:g}+ years"
        current = since<=p["confirmed"]<=state["date"]
        invited = p["route"] in ("Email invited","DM invited")
        factors = []
        if current:
            factors.append("Recent signal")
        if invited:
            factors.append("Contact invited")
        if years is not None and prefs["years"] is not None and years<=prefs["years"]:
            factors.append("Experience range")
        region = prefs["scope"]=="world" or (openings.INDIA if prefs["scope"]=="india" else openings.GLOBAL).search(p["location"])
        if region:
            factors.append("Region")
        matches = openings.matches(terms,p["title"]+" "+p["evidence"])
        if matches:
            factors.append("Skills · "+", ".join(sorted(s for s in skills if s.casefold() in matches)[:4]))
        if hold:
            status = "On hold"
        elif p["question"] or not current or p["route"]=="Research only" or not region or jobs.lead_site(p["source"]):
            status = "Verify first"
        elif invited:
            status = "Contact invited"
        else:
            status = "Application only"
        p.update(status=status,hold=hold,factors=factors,score=len(factors),preferred=company in preferred,
                 draft=status=="Contact invited" and p["route"]=="Email invited" and state["available"]["cold"]>0)
    order = ("Contact invited","Application only","Verify first","On hold")
    return sorted(people,key=lambda p:(order.index(p["status"]),not p["preferred"],-p["score"]))


def find(db, skills=()):
    state = jobs.pipeline(db)
    prior = history(state)
    people = rank(db,state,prior,skills)
    blocked = set(prior[0]).union(state["conversations"])
    known = {jobs.listing_key(link) for p in people for link in (p["source"],p["opening"]) if link}
    feed = openings.available(db,skills=skills)
    invitations = {} if feed["source"]=="saved" else dict(db.execute("SELECT * FROM posting_invites"))
    prefs = state["preferences"]
    earliest = (today()-timedelta(days=(prefs["age"] or 90)-1)).isoformat()
    teams = []
    roles = [r for group in feed["openings"] for r in (group,*group["alternatives"])]
    for row in sorted(roles,key=lambda r:(not r["preferred"],r["posting"] not in invitations)):
        company = company_key(row["company"])
        if (company in blocked or jobs.listing_key(row["url"]) in known
                or row["stretch"] or row["below"] or row["contacted"] or row["discovery"]
                or row["sourcePaused"] or row["pause"] or not earliest<=row["posted"]<=state["date"]
                or not (row["priority"] or row["ai"] or row["skills"] or row["level"])):
            continue
        item = {k:row[k] for k in ("company","title","location","url","posted","checked","skills","saved","minimum","checkTenure","preferred")}
        invite = invitations.get(row["posting"],"")
        item["invitation"] = "" if any(a.casefold() in prior[1] for a in EMAIL.findall(invite)) else invite
        teams.append(item)
        blocked.add(company)
    return dict(people=people,teams=teams,date=state["date"],routes=ROUTES,segments=SEGMENTS,slots=state["available"]["cold"])


def start_draft(db, data):
    state = jobs.pipeline(db)
    person = next((p for p in rank(db,state,history(state)) if p["id"]==data["id"]),None)
    if not person or not person["draft"] or person["version"]!=data.get("version"):
        raise ValueError("Recheck the source, invitation, prior contact and remaining cold email slots.")
    job = jobs.save_job(db,dict(action="add",purpose="Cold email",url=person["source"],
        company=person["company"],title=person["title"],location=person["location"],
        note=person["name"]+" · "+person["evidence"]))
    db.execute("UPDATE jobs SET contact=? WHERE id=?",(person["address"],job["id"]))
    db.execute("INSERT INTO lead_drafts VALUES(?,?)",(job["id"],person["id"]))
    return {"id":job["id"]}
