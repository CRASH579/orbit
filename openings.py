"""Read public India engineering vacancies. Only shortlisted openings enter the private pipeline."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import gzip
from html import unescape
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import jobs
from study import now, rows, today

PARSER_MTIME = Path(__file__).stat().st_mtime

TABLES = """
CREATE TABLE IF NOT EXISTS feeds(
    board TEXT PRIMARY KEY, checked TEXT NOT NULL, available INTEGER NOT NULL, found INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS openings(
    posting TEXT PRIMARY KEY, board TEXT, company TEXT, title TEXT, location TEXT, url TEXT,
    posted TEXT, requirement TEXT, summary TEXT, min_pay REAL, max_pay REAL
);
CREATE TABLE IF NOT EXISTS posting_details(
    posting TEXT PRIMARY KEY, checked TEXT NOT NULL, released TEXT, source TEXT NOT NULL
);
"""
BOARDS = {
    "greenhouse":("mongodb stripe databricks twilio rubrik okta elastic coinbase airbnb gitlab toast samsara "
                  "newrelic payoneer zscaler mixpanel coursera datadog groww scaleai doordashindia hackerrank "
                  "inmobi togetherai wpp zenoti zoominfo saucelabs zinnov telnyx54 anaplan aidashinc dunnhumby").split(),
    "ashby":("OpenAI Sarvam Snowflake ElevenLabs Deepgram Notion Zapier ClickHouse Redis ahl-saafai bidgely-inc "
             "Bolna Certa Ciroos ClarityPay Level-AI Pravah Sycamore TechTorch "
             "BJAKCareer Commure NETGEAR Interview-Kickstart").split(),
    "smart":("Freshworks Experian BoschGroup NielsenIQ WesternDigital Eurofins AECOM2 Miratech1 "
             "OteemoInc QADInc Sia Syntegon Xplor").split(),
    "lever":"Zeta Greenlight Meesho Mindtickle Netomi Nium Paytm".split()
}
INDIA = re.compile(r"\b(India|Bangalore|Bengaluru|Delhi|NCR|Noida|Gurgaon|Gurugram|Hyderabad|Pune|Chennai|Mumbai|Kolkata|Ahmedabad|Chandigarh|Jaipur|Kochi|Coimbatore)\b",re.I)
ENGINEERING = re.compile(r"\b(engineers?|developer|sde|scientist|researcher|member of technical staff)\b",re.I)
EXCLUDED = re.compile(r"\b(manager|intern|sales|support|hardware|site reliability|test automation|network|firmware|android|ios|electrical|mechanical|civil|sap|technical writer|manual QA|solutions engineer|pre.sales|salesforce|escalation|technical services|technical courseware|threat researcher|security research|sales engineer|embedded software|automotive|Dynamics 365)\b",re.I)
SOFTWARE = re.compile(r"\b(software|platform|data|backend|back.end|full.?stack|sde|python|cloud|devops|desktop|web|frontend|front.end|systems|application|applications|integration|distributed|javascript|typescript|node\.?js|product engineer)\b",re.I)
AI = re.compile(r"\b(AI|ML|LLMs?|GenAI|MLops|machine learning|artificial intelligence|deep learning|agentic|evals?|evaluations?|NLP|language model|forward deployed)\b",re.I)
WORK = re.compile(r"\b(APIs?|UI|UX|tools?|services?|frameworks?|pipelines?|infrastructure|databases?|models?|code|dashboards?|workflows?)\b",re.I)
SENIOR = re.compile(r"\b(Senior|Sr|(?:SDE|Engineer)[ -]III|Lead)\b",re.I)
YEARS = re.compile(r"\b(\d{1,2})(?:\s*(?:[-–—]|to)\s*\d{1,2})?\s*\+?\s*(?:years?|yrs?)\b",re.I)
SALARY = re.compile(r"(?:₹|INR|Rs\.?)?\s*(\d{1,3}(?:\.\d+)?)\s*(?:LPA|L|LAKHS?)?\s*(?:[-–—]|to)\s*(?:₹|INR|Rs\.?)?\s*(\d{1,3}(?:\.\d+)?)\s*(?:LPA|LAKHS?(?:\s+per\s+annum)?)\b",re.I)
RUPEES = r"(?:\d{5,9}|\d{1,3}(?:,\d{3}){1,2}|\d{1,2}(?:,\d{2}){1,3},\d{3})"
INR_BAND = re.compile(rf"(?:₹|\bINR\b|Rs\.?)\s*({RUPEES})\s*(?:[-–—]|to)\s*"
                      rf"(?:₹|INR|Rs\.?)?\s*({RUPEES})(?![\d,]|\.\d)",re.I)


def experience(line):
    years = []
    for match in YEARS.finditer(line):
        lead = line[:match.start()]
        end = line[match.end():]
        if re.search(r"\b(up to|at most|over the last|past|founded)\s*$", lead, re.I):
            continue
        if (re.match(r"\s+(?:in\b|as an?\b|of (?:hands.on |relevant |professional ))",end,re.I)
                or re.search(r"\b(experience|engineering|build\w*|develop\w*|software|programming|coding|working|Python|designing)\b",
                      end[:95], re.I) or re.search(r"\b(experience|minimum|at least)\b", lead[-42:], re.I)
                or not (lead+end).strip(" .•-:")):
            years.append(int(match[1]))
    return max(years, default=0)


def read(url):
    request = Request(url, headers={"Accept":"application/json","Accept-Encoding":"gzip",
                                    "User-Agent":"Orbit/1.0 (personal job search)"})
    with urlopen(request, timeout=18) as result:
        stream = gzip.GzipFile(fileobj=result) if result.headers.get("Content-Encoding")=="gzip" else result
        return json.loads(stream.read(40_000_000))


def pay_range(text):
    # Preserve rupee precision at the salary floor. A revenue or monthly range is not an annual offer.
    for match in INR_BAND.finditer(text):
        prefix = text[max(0, match.start()-96):match.start()]
        suffix = text[match.end():match.end()+38]
        if re.match(r"\s*(?:INR\s*)?(?:/|per\s+)?(?:month|mo|week|hour)\b", suffix, re.I):
            continue
        if (re.search(r"\b(?:annual|yearly)\s+(?:base\s+)?(?:salary|pay|CTC|compensation)\b[^.;]*$",prefix,re.I)
                or re.match(r"\s*(?:INR\s*)?(?:/|per\s+)(?:year|annum|yr)\b",suffix,re.I)):
            low, high = (int(value.replace(",",""))/100000 for value in match.groups())
            if 0 < low <= high:
                return low, high
    pay = SALARY.search(text)
    if pay:
        low, high = map(float,pay.groups())
        return (low,high) if 0 < low <= high else (None,None)
    bound = re.search(r"\b(up to|upto|maximum|max|capped at|fixed(?: pay)?|salary|ctc)\s*(?:of|is|:)?\s*"
                      r"(?:₹|INR|Rs\.?)?\s*(\d{1,3}(?:\.\d+)?)\s*(?:LPA|lakhs?)\b"
                      r"(?!\s*(?:\+|onwards|and above|or more))", text, re.I)
    fixed = re.search(r"(\d{1,3}(?:\.\d+)?)\s*(?:LPA|lakhs?)\s+fixed\b", text, re.I)
    if fixed or bound:
        maximum = float(fixed[1] if fixed else bound[2])
        if maximum > 0:
            return (maximum if fixed or bound[1].lower().startswith("fixed") else None), maximum
    return None,None


def listings(kind, token):
    if kind == "greenhouse":
        for row in read(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true")["jobs"]:
            yield (row["company_name"].removesuffix(" Job Board"), row["title"], row["location"]["name"],
                   row["absolute_url"], row.get("first_published"), row.get("content",""))
    elif kind == "ashby":
        for row in read(f"https://api.ashbyhq.com/posting-api/job-board/{token.lower()}")["jobs"]:
            if row.get("isListed",True) and row.get("employmentType") != "Intern":
                locations = [row["location"]] + [x["location"] for x in row.get("secondaryLocations",[])]
                place = " / ".join(x for x in locations if INDIA.search(x))
                yield token, row["title"], place, row["jobUrl"], row.get("publishedAt"), row.get("descriptionPlain","")
    elif kind == "smart":
        offset = 0
        while True:
            data = read(f"https://api.smartrecruiters.com/v1/companies/{token}/postings?country=in&limit=100&offset={offset}")
            for row in data["content"]:
                place = row["location"]
                if place.get("country","").lower() == "in":
                    city = place.get("city") or ("Remote" if place.get("remote") else "")
                    yield (row["company"]["name"],row["name"],(city+", India").strip(", "),
                           f"https://jobs.smartrecruiters.com/{token}/{row['id']}",row.get("releasedDate"),"")
            offset += len(data["content"])
            if not data["content"] or offset >= data["totalFound"]:
                break
    else:
        for row in read(f"https://api.lever.co/v0/postings/{token.lower()}?mode=json"):
            sections = [row.get("openingPlain") or row.get("opening"),
                        row.get("descriptionPlain") or row.get("descriptionBodyPlain") or
                        row.get("description") or row.get("descriptionBody"),
                        *(item.get("content") for item in row.get("lists",[])),
                        row.get("additionalPlain") or row.get("additional")]
            salary = row.get("salaryRange") or {}
            if salary.get("currency")=="INR" and salary.get("interval")=="per-year" and salary.get("max"):
                high = salary["max"]/100000
                low = (salary.get("min") or 0)/100000
                sections.insert(0,f"₹{low:g}–{high:g} LPA" if low else f"Up to ₹{high:g} LPA")
            stamp = row.get("createdAt")
            posted = datetime.fromtimestamp(stamp/1000,timezone.utc).date().isoformat() if stamp else ""
            yield token, row["text"], row["categories"]["location"], row["hostedUrl"], posted, "\n".join(filter(None,sections))


def screen(company, title, location, url, posted, source):
    if not location or not INDIA.search(location) or not ENGINEERING.search(title) or EXCLUDED.search(title):
        return
    if not (SOFTWARE.search(title) or AI.search(title)) or not url.startswith("https://"):
        return
    body = re.sub(r"<(?:br|p|li|div|h[1-6])\b[^>]*>", "\n", unescape(source or ""),flags=re.I)
    lines = re.split(r"\n+|(?<=\.)\s+",re.sub(r"<[^>]+>","",body))
    lines = [" ".join(unescape(s).split()) for s in lines if len(s.strip())>=7]
    # A short AI requirement can appear before a longer general engineering minimum.
    requirement = max((s for s in lines if experience(s)), key=experience, default="")
    if len(requirement) > 300:
        start = max(0, max(YEARS.finditer(requirement), key=lambda m:int(m[1])).start()-45)
        requirement = requirement[start:start+300]
    verbs = r"(?:build|design|implement|develop|maintain|own|architect|optimize|deliver|prototype|create|write)"
    relevant = [s for s in lines if s!=requirement and len(re.findall(r"\b\w+\b",s))>=3
                and re.search(r"\b"+verbs+r"\b",s,re.I)]
    def relevance(line):
        signals = sum(bool(pattern.search(line)) for pattern in (SOFTWARE, AI, WORK))
        imperative = bool(re.match(r"[\s•–\-*·]*"+verbs+r"\b",line,re.I))
        return signals>0, imperative, signals, len(line)>32

    summary = max(relevant, key=relevance, default="")
    if not summary:
        summary = next((s for s in lines if len(s)>=24 and s!=requirement and
                        re.search(r"\b(experience|skills|requirements?|responsibilit\w*|proficiency|knowledge)\b",s,re.I)),"")
    low,high = pay_range(" ".join(lines))
    return (company.strip(),title.strip(),location.strip(),url,(posted or "")[:10],requirement[:300],summary[:320],low,high)


def fetch(board):
    kind,token = board
    try:
        return token, [item for row in listings(kind,token) if (item:=screen(*row))]
    except (OSError,EOFError,KeyError,ValueError,TypeError,AttributeError):
        return token,None


def read_detail(row):
    # SmartRecruiters returns only the title and location in the index.
    code = row["url"].rsplit("/",1)[-1]
    if row["board"] not in BOARDS["smart"] or not code.isdigit():
        return
    try:
        data = read(f"https://api.smartrecruiters.com/v1/companies/{row['board']}/postings/{code}")
        sections = data["jobAd"]["sections"]
        return "\n".join(sections.get(k,{}).get("text","") for k in
                         ("qualifications","jobDescription","additionalInformation"))
    except (OSError,EOFError,KeyError,ValueError,TypeError,AttributeError):
        return


def fill_details(storage, limit=32):
    cutoff = (datetime.fromisoformat(now()) - timedelta(days=7)).isoformat(timespec="seconds")
    retry = (datetime.fromisoformat(now()) - timedelta(minutes=20)).isoformat(timespec="seconds")
    with storage.connect() as db:
        candidates = rows(db, """SELECT o.*,d.source FROM openings o JOIN feeds f USING(board)
                 LEFT JOIN posting_details d ON o.posting=d.posting AND d.checked>? AND o.posted=d.released
                   AND (d.source<>'' OR d.checked>?)
                 WHERE f.available AND o.summary='' AND o.requirement='' ORDER BY o.posted DESC""", (cutoff,retry))
    candidates = [x for x in candidates if x["board"] in BOARDS["smart"]]
    candidates.sort(key=lambda x:(jobs.location_rank(x["location"]),not AI.search(x["title"]),
                                  not re.search(r"Python|backend|full.?stack",x["title"],re.I)))
    # Reuse verified descriptions across index refreshes. Bound requests even for very large boards.
    missing = [x for x in candidates if x["source"] is None][:limit]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for row,source in zip(missing,pool.map(read_detail,missing)):
            row["source"] = source
    with storage.connect(write=True) as db:
        db.executemany("INSERT OR REPLACE INTO posting_details VALUES(?,?,?,?)",
                       ((x["posting"],now(),x["posted"],x["source"] or "") for x in missing))
        for row in candidates:
            if not row["source"]:
                continue
            item = screen(row["company"],row["title"],row["location"],row["url"],row["posted"],row["source"])
            if item:
                db.execute("UPDATE openings SET requirement=?,summary=?,min_pay=?,max_pay=? WHERE posting=?",
                           (*item[5:],row["posting"]))
        db.execute("DELETE FROM posting_details WHERE checked<?", (cutoff,))
    return len(missing)


def refresh(storage):
    sources = [(kind,token) for kind,tokens in BOARDS.items() for token in tokens]
    # A new extractor must rebuild cached summaries even within the fetch window.
    current = datetime.fromisoformat(now())
    cutoff = max(current - timedelta(minutes=20),
                 datetime.fromtimestamp(PARSER_MTIME,current.tzinfo)).isoformat(timespec="seconds")
    with storage.connect() as db:
        recent = {r[0] for r in db.execute("SELECT board FROM feeds WHERE available AND checked>?",(cutoff,))}
    pending = [b for b in sources if b[1] not in recent]
    with ThreadPoolExecutor(max_workers=5) as pool:
        for task in as_completed(pool.submit(fetch,b) for b in pending):
            board,items = task.result()
            with storage.connect(write=True) as db:
                db.execute("INSERT OR REPLACE INTO feeds VALUES(?,?,?,?)",(board,now(),items is not None,len(items or [])))
                if items is not None:
                    db.execute("DELETE FROM openings WHERE board=?", (board,))
                    db.executemany("INSERT OR REPLACE INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                                   ((jobs.identity(item[3]),board,*item) for item in items))
    fill_details(storage)


def employer_keys(company, url):
    yield re.sub(r"[\W_]+","",company.casefold())
    address = urlsplit(url)
    if address.hostname in ("job-boards.greenhouse.io","jobs.ashbyhq.com","jobs.lever.co","jobs.smartrecruiters.com"):
        tenant = address.path.strip("/").split("/")[0]
        if tenant:
            yield address.hostname+"/"+tenant.casefold()


def available(db):
    hits = rows(db,"""SELECT o.*, f.checked FROM openings o JOIN feeds f USING(board)
        WHERE f.available AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.posting=o.posting
          OR (j.company=o.company COLLATE NOCASE AND j.title=o.title COLLATE NOCASE AND j.location=o.location COLLATE NOCASE))
        ORDER BY o.posted DESC,o.company,o.title""")
    tracked = {jobs.listing_key(r[0]) for r in db.execute("SELECT url FROM jobs")}
    hits = [hit for hit in hits if jobs.listing_key(hit["url"]) not in tracked]
    since = (today()-timedelta(days=29)).isoformat()
    recent = {}
    for company,url,day in db.execute("SELECT company,url,submitted FROM jobs WHERE submitted>=? ORDER BY submitted",(since,)):
        for key in employer_keys(company,url):
            recent[key] = day
    for hit in hits:
        hit["contacted"] = max((recent.get(k,"") for k in employer_keys(hit["company"],hit["url"])),default="")
        hit["senior"] = bool(SENIOR.search(hit["title"]))
        hit["ai"] = bool(AI.search(hit["title"]))
        hit["stretch"] = bool(experience(hit["requirement"])>4 or re.search(r"\b(staff|principal|director|architect)\b",hit["title"],re.I))
        hit["below"] = hit["max_pay"] is not None and hit["max_pay"] < jobs.PAY_FLOOR
    hits.sort(key=lambda h:(h["below"],h["stretch"],jobs.location_rank(h["location"]),
                            bool(h["contacted"]),not h["ai"],not h["senior"]))
    groups = {}
    for item in hits:
        key = item["company"].casefold(),item["title"].casefold()
        if key in groups:
            groups[key]["alternatives"].append(item)
        else:
            item["alternatives"] = []
            groups[key] = item
    return dict(openings=list(groups.values()),feeds=rows(db,"SELECT * FROM feeds ORDER BY board COLLATE NOCASE"),date=today().isoformat())


def shortlist(db, posting):
    item = db.execute("""SELECT o.* FROM openings o JOIN feeds f USING(board)
                         WHERE posting=? AND f.available""",(posting,)).fetchone()
    if not item:
        raise ValueError("Refresh openings to see whether this role is still listed.")
    note = " ".join(p for p in (item["summary"],item["requirement"]) if p)
    return jobs.save_job(db,dict(item,action="add",note=note))
