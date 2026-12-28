"""Read public engineering vacancies. Only shortlisted openings enter the private pipeline."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import gzip
from html import unescape
from http.client import HTTPException
import json
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import xml.etree.ElementTree as ET

import candidate
import catalog
import employers
import jobs
from jobs import company_key
from mailer import EMAIL
from study import now, rows, today

PARSER_MTIME = Path(__file__).stat().st_mtime

TABLES = employers.TABLES + catalog.TABLE + """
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
CREATE TABLE IF NOT EXISTS feed_limits(
    source TEXT PRIMARY KEY, reason TEXT NOT NULL, retry_at TEXT NOT NULL, failures INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS listing_info(
    posting TEXT PRIMARY KEY, code TEXT, expires INTEGER
);
CREATE TABLE IF NOT EXISTS posting_skills(
    posting TEXT, skill TEXT, PRIMARY KEY(posting,skill)
);
CREATE TABLE IF NOT EXISTS posting_invites(posting TEXT PRIMARY KEY, invitation TEXT);
CREATE TABLE IF NOT EXISTS form_checks(
    posting TEXT PRIMARY KEY, checked TEXT NOT NULL, issue TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS form_fields(
    posting TEXT, position INTEGER, label TEXT NOT NULL, required INTEGER, kind TEXT NOT NULL,
    PRIMARY KEY(posting,position)
);
CREATE INDEX IF NOT EXISTS opening_board ON openings(board);
CREATE INDEX IF NOT EXISTS job_match ON jobs(company COLLATE NOCASE,title COLLATE NOCASE,location COLLATE NOCASE);
"""
BOARDS = {
    "greenhouse":("mongodb stripe databricks twilio rubrik okta elastic coinbase airbnb gitlab toast samsara "
                  "newrelic payoneer zscaler mixpanel coursera datadog groww scaleai doordashindia hackerrank "
                  "inmobi togetherai wpp zenoti zoominfo saucelabs zinnov telnyx54 anaplan aidashinc dunnhumby "
                  "intercom vercel arizeai coreweave gleanwork celonis wizinc chainguard careem talkdesk2 gongio huntress "
                  "agoda speechify capco pay2dc smartsheet connectwise bloomreach tanium insurityindia particle41llc "
                  "bottomlinetechnologies").split(),
    "ashby":("OpenAI Sarvam Snowflake ElevenLabs Deepgram Notion Zapier ClickHouse Redis ahl-saafai bidgely-inc "
             "Bolna Certa Ciroos ClarityPay Level-AI Pravah Sycamore TechTorch "
             "BJAKCareer Commure NETGEAR Interview-Kickstart vapi temporal runpod sierra decagon n8n cohere "
             "langchain pinecone mistral.ai DeepL lovable perplexity claylabs workos cloudbees supabase resend "
             "inngest 1password hackerone Ontic reacher netboxlabs titan certifyos bespokelabs atlys sentilink").split(),
    "smart":("Freshworks Experian BoschGroup NielsenIQ WesternDigital Eurofins AECOM2 Miratech1 "
             "OteemoInc QADInc Sia Syntegon Xplor onedirect1 BradyCorporation3 GetMyParking ASOS fastmarkets").split(),
    "lever":("Zeta Greenlight Meesho Mindtickle Netomi Nium Paytm palantir "
             "tryjeeves spreetail lingarogroup everbridge brillio-2 turgon-ai cscgeneration-2").split(),
    "recruitee":("transperfect tether gustileder cbsapac deephealth careersdeltacapita infoprolearning "
                 "curotec make fastned thecodest spreadgroup").split(),
    "remotive":["Remotive"],
    "himalayas":["Himalayas"],
    "jobicy":["Jobicy"]
}
INDIA = re.compile(r"\b(India|Bangalore|Bengaluru|Delhi|NCR|Noida|Gurgaon|Gurugram|Hyderabad|Pune|Chennai|Mumbai|Kolkata|Ahmedabad|Chandigarh|Jaipur|Kochi|Coimbatore|Indore|Vadodara|Thiruvananthapuram|Faridabad|Mohali)\b",re.I)
GLOBAL = re.compile(r"\b(worldwide|anywhere in the world|work from anywhere|globally remote|remote globally)\b", re.I)
ENGINEERING = re.compile(r"\b(engineers?|developers?|sde[123]?|mts[23]?|scientist|researcher|evaluators?|member of technical staff)\b",re.I)
GENERAL = re.compile(r"\b(?:research(?:er| engineer)|applied scientist|founding engineer)\b",re.I)
EXCLUDED = re.compile(r"\b(manager|intern|sales|support|hardware|site reliability|test automation|network|firmware|android|ios|electrical|mechanical|civil|sap|technical writer|manual QA|solutions engineer|pre.sales|salesforce|escalation|technical services|technical courseware|threat researcher|security research|sales engineer|embedded software|automotive|Dynamics 365)\b",re.I)
SOFTWARE = re.compile(r"\b(software|platform|data|backend|back.end|full.?stack|sde[123]?|mts[23]?|member of technical staff|python|cloud|devops|desktop|web|frontend|front.end|systems|application|applications|integration|distributed|javascript|typescript|node\.?js|product engineer)\b",re.I)
AI = re.compile(r"\b(AI|ML|LLMs?|GenAI|MLops|machine learning|artificial intelligence|deep learning|agentic|evals?|evaluations?|NLP|language model|forward deployed)\b",re.I)
WORK = re.compile(r"\b(APIs?|UI|UX|tools?|services?|frameworks?|pipelines?|infrastructure|databases?|models?|code|dashboards?|workflows?)\b",re.I)
SENIOR = re.compile(r"\b(Senior|Sr|(?:SDE|Engineer|MTS)[ -]?(?:III|3)|Lead)\b",re.I)
LEVEL = re.compile(r"\b(?:SDE|Engineer|MTS|Member of Technical Staff)[ -]?(?:II|III|2|3)\b",re.I)
YEARS = re.compile(r"\b(\d{1,2})(?:\s*(?:[-–—]|to)\s*\d{1,2})?\s*\+?\s*(?:years?|yrs?)\b",re.I)
# The approved duration is for general development, never a particular technology.
GENERAL_TENURE = re.compile(r"\s*['’]?\s*(?:of\s+)?(?:(?:overall|relevant|professional|hands-on|work|industry|full.time)\s+)*"
                            r"(?:(?:software )?(?:development|engineering) )?(?:experience(?: in software (?:development|engineering))?)?"
                            r"(?: is required)?\s*(?:$|[.,;])",re.I)
SALARY = re.compile(r"(?:₹|INR|Rs\.?)?\s*(\d{1,3}(?:\.\d+)?)\s*(?:LPA|L|LAKHS?)?\s*(?:[-–—]|to)\s*(?:₹|INR|Rs\.?)?\s*(\d{1,3}(?:\.\d+)?)\s*(?:LPA|LAKHS?(?:\s+per\s+annum)?)\b",re.I)
RUPEES = r"(?:\d{5,9}|\d{1,3}(?:,\d{3}){1,2}|\d{1,2}(?:,\d{2}){1,3},\d{3})"
INR_BAND = re.compile(rf"(?:₹|\bINR\b|Rs\.?)\s*({RUPEES})\s*(?:[-–—]|to)\s*"
                      rf"(?:₹|INR|Rs\.?)?\s*({RUPEES})(?![\d,]|\.\d)",re.I)


def candidate_years(line):
    """Ignore company history, lookback windows and descriptions of someone else on the team."""
    for match in YEARS.finditer(line):
        lead = line[:match.start()]
        end = line[match.end():]
        if (re.search(r"\b(?:up to|at most|(?:over )?the last|past|founded)\s*$",lead,re.I)
                or re.search(r"\b(?:backed by|building on|drawing on)\s+(?:(?:more than|over|nearly)\s+)?$",lead,re.I)
                or re.search(r"\b(?:we are|is) (?:a|an|the)\b.{0,65}\b(?:company|leader|provider|firm|business)\b.{0,90}\bwith (?:over |more than )?$",lead,re.I)
                or re.search(r"\b(?:our (?:team|company) has|we have)\s+(?:over |more than )?$",lead,re.I)
                or re.search(r"\b(?:is your|will be your|trusted by|since our founding)\b",end[:75],re.I)):
            continue
        yield match


def experience(line):
    years = []
    for match in candidate_years(line):
        lead = line[:match.start()]
        end = line[match.end():]
        if (re.match(r"\s+(?:in\b|as an?\b|of (?:hands.on |relevant |professional ))",end,re.I)
                or re.match(r"\s+(?:of|with) ",end,re.I) and (AI.search(end[:64]) or WORK.search(end[:64]))
                or re.search(r"\b(experience|engineering|build\w*|develop\w*|software|programming|coding|working|Python|designing)\b",
                      end[:95], re.I) or re.search(r"\b(experience|minimum|at least)\b", lead[-42:], re.I)
                or not (lead+end).strip(" .•-:")):
            years.append(int(match[1]))
    return max(years, default=0)


def check_tenure(text):
    return any(not GENERAL_TENURE.match(text,m.end()) for m in candidate_years(text))


def job_requirement(text):
    # Older feed caches may still hold an employer's history in this field.
    return "" if text and YEARS.search(text) and not any(candidate_years(text)) else text


class FeedRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl)[:2]!=urlsplit(req.full_url)[:2]:
            return None
        return super().redirect_request(req,fp,code,msg,headers,newurl)


class AccessCheck(ValueError):
    code = 403


def read(url):
    xml = url.endswith(".xml")
    archive = url==employers.ARCHIVE
    request = Request(url, headers={"Accept":"application/zip" if archive else "application/xml" if xml else "application/json","Accept-Encoding":"gzip",
                                    "User-Agent":"Orbit/1.0 (personal job search)"})
    try:
        response = build_opener(FeedRedirects()).open(request,timeout=18)
    except HTTPError as error:
        error.close()
        if 300 <= error.code < 400:
            raise AccessCheck("Feed redirected outside the provider.") from error
        raise
    with response as result:
        stream = gzip.GzipFile(fileobj=result) if result.headers.get("Content-Encoding")=="gzip" else result
        limit = 80_000_000 if archive else 40_000_000
        body = stream.read(limit+1)
        if len(body)>limit:
            raise ValueError("Feed too large")
        if archive and body.startswith(b"PK"):
            return body
        if xml and body.lstrip().startswith((b"<?xml",b"<offers")):
            if b"<!DOCTYPE" in body or b"<!ENTITY" in body:
                raise ValueError("Unexpected XML declaration")
            root = ET.fromstring(body)
            if root.tag!="offers":
                raise AccessCheck("Expected an employer job feed.")
            return root
        if body.lstrip().startswith(b"<"):
            raise AccessCheck("Expected a public feed. Check access on the site.")
        return json.loads(body)


def sources(db):
    """Learn only validated ATS accounts from saved posting links, never their paths or queries."""
    boards = {token.casefold():(kind,token) for kind,tokens in BOARDS.items() for token in tokens}
    for kind,token in db.execute("SELECT kind,token FROM employer_directory WHERE followed=1 AND retired=0"):
        boards.setdefault(token.casefold(),(kind,token))
    for url, in db.execute("SELECT url FROM jobs ORDER BY rowid"):
        if post := jobs.board_post(url):
            kind,token,_ = post
            boards.setdefault(token.casefold(),(kind,token))
    retired = {(kind,token.casefold()) for kind,token in db.execute(
               "SELECT kind,token FROM employer_directory WHERE retired=1 AND kind<>''")}
    return [(kind,token) for kind,token in boards.values() if (kind,token.casefold()) not in retired]


def locations(places, remote=False):
    places = list(dict.fromkeys(re.sub(r"(?:,\s*){2,}",", ",x.strip()) for x in places if x and x.strip()))
    places.sort(key=lambda x:not INDIA.search(x))
    place = " / ".join(places[:3])
    if len(places)>3:
        place += f" + {len(places)-3} more"
    if remote and "remote" not in place.lower():
        place = "Remote · "+place if place else "Remote"
    return place[:197].rstrip(" /")+"…" if len(place)>200 else place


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
                   row["absolute_url"], row.get("first_published"), row.get("content",""),str(row.get("id","")),None)
    elif kind == "ashby":
        for row in read(f"https://api.ashbyhq.com/posting-api/job-board/{token.lower()}")["jobs"]:
            if row.get("isListed",True) and row.get("employmentType") != "Intern":
                places = [row["location"]] + [x["location"] for x in row.get("secondaryLocations",[])]
                place = locations(places, row.get("isRemote"))
                yield token, row["title"], place, row["jobUrl"], row.get("publishedAt"), row.get("descriptionPlain","")
    elif kind == "recruitee":
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,61}[a-z0-9]",token):
            raise ValueError("Invalid public careers subdomain")
        for row in read(f"https://{token}.recruitee.com/api/feeds/offers.xml").iterfind("offer"):
            if row.findtext("employment_type_code")=="internship":
                continue
            places = [", ".join(filter(None,(x.findtext("city"),
                      "India" if x.findtext("country_code")=="IN" else x.findtext("country"))))
                      for x in row.findall("locations/location") or [row]]
            place = locations(places,row.findtext("remote")=="true")
            close = row.findtext("close_at")
            expires = datetime.fromisoformat(close.replace(" UTC","+00:00")).timestamp() if close else None
            description = "\n".join(filter(None,[row.findtext("description"),row.findtext("requirements")]))
            yield (row.findtext("company_name") or token,row.findtext("title"),place,
                   row.findtext("careers_url"),row.findtext("published_at"),description,None,expires)
    elif kind == "smart":
        seen = set()
        # Prioritize India, then sample the global index without crawling an entire large employer.
        base = f"https://api.smartrecruiters.com/v1/companies/{token}/postings?"
        offset = 0
        for page in range(11):
            data = read(base+("country=in&" if page else "")+f"limit=100&offset={offset}")
            previous = len(seen)
            for row in data["content"]:
                place = row["location"]
                if row["id"] in seen:
                    continue
                seen.add(row["id"])
                country = place.get("country","").lower()
                label = place.get("fullLocation") or ", ".join(filter(None,[place.get("city"),"India" if country=="in" else country.upper()]))
                if country=="in" and not INDIA.search(label):
                    label = (label+", India").strip(", ")
                yield (row["company"]["name"],row["name"],locations([label],place.get("remote")),
                       f"https://jobs.smartrecruiters.com/{token}/{row['id']}",row.get("releasedDate"),"")
            if not page and len(data["content"]) < data["totalFound"]:
                continue
            offset += len(data["content"])
            if not data["content"] or offset >= data["totalFound"] or (page>1 and len(seen)==previous):
                break
    elif kind == "remotive":
        for row in read("https://remotive.com/api/remote-jobs")["jobs"]:
            if urlsplit(row["url"]).hostname == "remotive.com":
                yield (row["company_name"],row["title"],locations([row["candidate_required_location"]],True),
                       row["url"],row["publication_date"],(row.get("salary") or "")+"\n"+row["description"])
    elif kind == "jobicy":
        for row in read("https://jobicy.com/api/jobs?count=100&industry=engineering")["jobs"]:
            if urlsplit(row["url"]).hostname != "jobicy.com":
                continue
            place = row["jobGeo"]
            if place=="Anywhere":
                place = "Worldwide"
            expires = datetime.fromisoformat(row["expiryDate"]).timestamp() if row.get("expiryDate") else None
            yield (row["companyName"],unescape(row["jobTitle"]),locations([place],True),row["url"],
                   row["pubDate"],row["jobDescription"],str(row["id"]),expires)
    elif kind == "himalayas":
        seen = set()
        for region in ("country=IN","worldwide=true"):
            for row in himalayas(region):
                if row["guid"] in seen or row.get("employmentType") == "Intern":
                    continue
                seen.add(row["guid"])
                countries = row["locationRestrictions"] or ["Worldwide"]
                if not any(x in ("India","Worldwide") for x in countries):
                    continue
                link = row["applicationLink"]
                if urlsplit(link).hostname != "himalayas.app":
                    continue
                pay = ""
                if row.get("currency")=="INR" and row.get("salaryPeriod","annual")=="annual" and row.get("maxSalary"):
                    pay = f"Up to ₹{row['maxSalary']/100000:g} LPA\n"
                dated = datetime.fromtimestamp(row["pubDate"],timezone.utc).date().isoformat()
                yield (row["companyName"],row["title"],locations(countries,True),link,dated,
                       pay+row["description"],row["guid"],int(row["expiryDate"]))
    elif kind == "lever":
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
            categories = row["categories"]
            place = locations([categories.get("location"),*(categories.get("allLocations") or [])],row.get("workplaceType")=="remote")
            yield token, row["text"], place, row["hostedUrl"], posted, "\n".join(filter(None,sections))


def himalayas(region):
    seen = set()
    for page in range(1,6):
        data = read(f"https://himalayas.app/jobs/api/search?q=engineer&{region}&sort=recent&page={page}")
        previous = len(seen)
        for row in data["jobs"]:
            if row["guid"] not in seen:
                seen.add(row["guid"])
                yield row
        if len(seen)==previous:
            break


def screen(company, title, location, url, posted, source, *, worldwide=False):
    if not location or (not worldwide and not INDIA.search(location)) or not ENGINEERING.search(title) or EXCLUDED.search(title):
        return
    if not url.startswith("https://") or not (SOFTWARE.search(title) or AI.search(title)
            or GENERAL.search(title) and AI.search((source or "")[:5000])):
        return
    jobs.identity(url)
    body = re.sub(r"<(?:br|p|li|div|h[1-6])\b[^>]*>", "\n", unescape((source or "")[:100000]),flags=re.I)
    lines = re.split(r"\n+|(?<=\.)\s+",re.sub(r"<[^>]+>","",body))
    lines = [" ".join(unescape(s).split()) for s in lines if len(s.strip())>=7]
    # A short AI requirement can appear before a longer general engineering minimum.
    requirements = [(n,s) for s in lines if (n:=experience(s))]
    requirement = max(requirements,key=lambda pair:pair[0],default=(0,""))[1]
    if len(requirement) > 300:
        start = max(0, max(YEARS.finditer(requirement), key=lambda m:int(m[1])).start()-45)
        requirement = requirement[start:start+300]
    if len(requirement)<220 and not check_tenure(requirement):
        extra = next((s for _,s in requirements if check_tenure(s)),None)
        if extra:
            requirement = requirement.rstrip(".")+". "+extra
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
    return (employers.display_name(company),title.strip(),location.strip(),url,
            (posted or "")[:10],requirement[:300],summary[:320],low,high)


def skill_pattern(skills):
    if skills:
        return re.compile(r"(?<!\w)(?:"+"|".join(map(re.escape,sorted(skills,key=len,reverse=True)))+r")(?!\w)",re.I)


def matches(terms, text):
    return {m[0].casefold() for m in terms.finditer(text)} if terms else set()


def invitation(text):
    """Surface explicit recruiting instructions for review, never a guessed recipient."""
    if "@" not in text or re.search(r"\b(?:no unsolicited|do not (?:email|contact|send)|apply (?:online|via the portal) only)\b",text,re.I):
        return ""
    for line in re.split(r"[\r\n]+|(?<=[.!?])\s+",text):
        line = " ".join(line.split())
        if len(line)>450 or len(EMAIL.findall(line))!=1:
            continue
        if re.search(r"\b(?:accommodat\w*|disabilit\w*|accessibility|privacy|fraud|scams?|agenc\w*|support|press|unsubscribe|complaints?|legal|security|report|do not|never|no.reply)\b",line,re.I):
            continue
        words = EMAIL.sub("",line)
        if (re.search(r"\b(?:reach out|contact|send|share|e-?mail|write|apply|forward|applications? go to)\b",words,re.I)
                and re.search(r"\b(?:roles?|opportunit(?:y|ies)|jobs?|positions?|careers?|recruit\w*|hiring|apply|applications?|candidates?|résumés?|resumes?|cvs?|portfolios?)\b",words,re.I)):
            return line
    return ""


def posting_signals(source, terms):
    text = re.sub(r"<(?:br|/p|/li|/div)\b[^>]*>","\n",unescape((source or "")[:100000]),flags=re.I)
    text = re.sub("<[^>]+>"," ",text)
    return matches(terms,text),invitation(text)


def index_signals(db,posting,signals):
    skills,invite = signals
    db.executemany("INSERT OR IGNORE INTO posting_skills VALUES(?,?)",((posting,s) for s in skills))
    if invite:
        db.execute("INSERT OR REPLACE INTO posting_invites VALUES(?,?)",(posting,invite))
    else:
        db.execute("DELETE FROM posting_invites WHERE posting=?",(posting,))


def fetch(board, terms=None):
    kind,token = board
    items = {}
    signals = {}
    for row in listings(kind,token):
        try:
            if item := screen(*row[:6],worldwide=True):
                items[jobs.listing_key(item[3])] = item+row[6:]
                if not jobs.lead_site(item[3]):
                    signals[jobs.identity(item[3])] = posting_signals(row[5],terms)
                elif terms:
                    signals[jobs.identity(item[3])] = posting_signals(row[5],terms)[0],""
        except (ValueError,TypeError,AttributeError):
            continue
    return signals,list(items.values())


READ_FAILURES = (OSError,EOFError,HTTPException,KeyError,ValueError,TypeError,AttributeError,OverflowError,ET.ParseError)
PROVIDER_TTL = {"remotive":timedelta(hours=8),"himalayas":timedelta(hours=3),"jobicy":timedelta(hours=2)}


def paused(db, source):
    return bool(db.execute("SELECT 1 FROM feed_limits WHERE source=? AND retry_at>?", (source,now())).fetchone())


def provider_error(error):
    return (getattr(error,"code",None) in (401,403,429,503) or isinstance(error,(TimeoutError,ConnectionError))
            or isinstance(error,URLError) and not isinstance(error,HTTPError))


def pause(db, kind, token, error):
    """An access block stops this provider, including other employers and subsequent refreshes."""
    code = getattr(error,"code",None)
    shared = provider_error(error)
    source = "@"+kind if shared else token
    last = db.execute("SELECT failures FROM feed_limits WHERE source=?", (source,)).fetchone()
    failures = (last[0] if last else 0)+1
    delay = timedelta(minutes=min(1440,20 * 2**min(failures-1,7)))
    if code in (401,403,404,410):
        delay = timedelta(days=1)
    current = datetime.fromisoformat(now())
    until = current+max(delay,PROVIDER_TTL.get(kind,timedelta()))
    retry = (getattr(error,"headers",None) or {}).get("Retry-After","").strip()
    if retry:
        try:
            target = (current+timedelta(seconds=int(retry)) if retry.isdecimal()
                      else parsedate_to_datetime(retry).astimezone(current.tzinfo))
            until = max(until,target)
        except (ValueError,TypeError,OverflowError):
            pass
    reason = {401:"Sign-in required",403:"Access denied",429:"Rate limit",503:"Service unavailable",
              404:"Not found",410:"Removed"}.get(code, f"HTTP {code}" if code else "Feed unavailable")
    db.execute("INSERT OR REPLACE INTO feed_limits VALUES(?,?,?,?)",
               (source,reason,until.isoformat(timespec="seconds"),failures))
    return shared


def read_detail(row):
    # SmartRecruiters returns only the title and location in the index.
    code = row["url"].rsplit("/",1)[-1]
    if jobs.board_post(row["url"])!=("smart",row["board"],code) or not code.isdigit():
        return
    data = read(f"https://api.smartrecruiters.com/v1/companies/{row['board']}/postings/{code}")
    if str(data["id"])!=code:
        raise ValueError("The posting changed.")
    sections = data["jobAd"]["sections"]
    return "\n".join(sections.get(k,{}).get("text","") for k in
                     ("qualifications","jobDescription","additionalInformation"))


def retire_listing(db,posting):
    db.execute("UPDATE feeds SET found=max(0,found-1) WHERE board=(SELECT board FROM openings WHERE posting=?)",(posting,))
    for table in ("openings","posting_skills","posting_invites","listing_info","posting_details"):
        db.execute(f"DELETE FROM {table} WHERE posting=?",(posting,))


def fill_details(storage, limit=32, terms=None, posting=None):
    cutoff = (datetime.fromisoformat(now()) - timedelta(days=7)).isoformat(timespec="seconds")
    retry = (datetime.fromisoformat(now()) - timedelta(minutes=20)).isoformat(timespec="seconds")
    with storage.connect() as db:
        if paused(db,"@smart"):
            return 0
        candidates = rows(db, """SELECT o.*,d.source FROM openings o JOIN feeds f USING(board)
                 LEFT JOIN posting_details d ON o.posting=d.posting AND d.checked>? AND o.posted=d.released
                   AND (d.source<>'' OR d.checked>?)
                 WHERE f.available AND o.summary='' AND o.requirement='' AND (? IS NULL OR o.posting=?)
                    AND NOT EXISTS (SELECT 1 FROM employer_pauses h WHERE h.company=o.company)
                    AND o.url LIKE 'https://jobs.smartrecruiters.com/%' ORDER BY o.posted DESC""",
                    (cutoff,retry,posting,posting))
    if posting is None:
        month = (today()-timedelta(days=29)).isoformat()
        candidates = [x for x in candidates if INDIA.search(x["location"])]
        def priority(x):
            title = x["title"]
            target = AI.search(title) or LEVEL.search(title) or re.search(r"back.?end|front.?end|full.?stack|python",title,re.I)
            return not target,x["posted"]<month,-len(matches(terms,title)),jobs.location_rank(x["location"])
        candidates.sort(key=priority)
    # Reuse verified descriptions across index refreshes. Bound requests even for very large boards.
    missing = []
    for row in (x for x in candidates if x["source"] is None):
        if len(missing)>=limit:
            break
        try:
            row["source"] = read_detail(row)
        except READ_FAILURES as error:
            if getattr(error,"code",None) in (404,410):
                row["closed"] = True
            if provider_error(error):
                with storage.connect(write=True) as db:
                    pause(db,"smart",row["board"],error)
                break
        missing.append(row)
    with storage.connect(write=True) as db:
        db.executemany("INSERT OR REPLACE INTO posting_details VALUES(?,?,?,?)",
                       ((x["posting"],now(),x["posted"],x["source"] or "") for x in missing))
        for row in candidates:
            if row.get("closed"):
                retire_listing(db,row["posting"])
                continue
            if not row["source"]:
                continue
            item = screen(row["company"],row["title"],row["location"],row["url"],row["posted"],row["source"],worldwide=True)
            if item:
                db.execute("UPDATE openings SET requirement=?,summary=?,min_pay=?,max_pay=? WHERE posting=?",
                           (*item[5:],row["posting"]))
                index_signals(db,row["posting"],posting_signals(row["source"],terms))
        db.execute("DELETE FROM posting_details WHERE checked<?", (cutoff,))
    return len(missing)


def search_terms(storage):
    with storage.connect() as db:
        skills = jobs.preferences(db)["skills"]
    return skill_pattern(candidate.skills(storage).union(skills))


def requirements(storage, posting):
    if not isinstance(posting,str) or not posting:
        raise ValueError("Choose an indexed role.")
    fill_details(storage,limit=1,terms=search_terms(storage),posting=posting)
    with storage.connect() as db:
        result = db.execute("""SELECT company,title,requirement,summary FROM openings JOIN feeds USING(board)
                               WHERE posting=? AND available AND url LIKE 'https://jobs.smartrecruiters.com/%'""",(posting,)).fetchone()
        if not result:
            raise ValueError("Listing unavailable. Check the original source before proceeding.")
        requirement = job_requirement(result["requirement"])
        if not (requirement or result["summary"]):
            raise ValueError("Requirements unavailable. Check the posting and source status in Job boards.")
        return dict(result,requirement=requirement)


def drop_listings(db,board):
    for table in ("listing_info","posting_skills","posting_invites"):
        db.execute(f"DELETE FROM {table} WHERE posting IN (SELECT posting FROM openings WHERE board=?)",(board,))
    db.execute("DELETE FROM openings WHERE board=?", (board,))


def change_boards(storage, data):
    action = data.get("action")
    update = None
    if action=="sync":
        with storage.connect() as db:
            if paused(db,"@directory"):
                raise ValueError("The directory is temporarily unavailable. Try later.")
            stamp = db.execute("SELECT updated FROM directory_version").fetchone()
            if stamp and stamp[0][:10]==today().isoformat():
                return {"updated":False}
        try:
            update = employers.parse_archive(read(employers.ARCHIVE))
        except READ_FAILURES as error:
            with storage.connect(write=True) as db:
                pause(db,"directory","@directory",error)
            raise ValueError("The employer directory could not be refreshed. Your current list is unchanged.") from error
    with storage.connect(write=True) as db:
        previous = sources(db)
        if update:
            employers.replace(db,*update)
            db.execute("DELETE FROM feed_limits WHERE source='@directory'")
        elif action in ("follow","unfollow"):
            employers.follow(db,data.get("url"),action=="follow",previous)
        else:
            raise ValueError("Choose an employer directory action.")
        for _,board in set(previous)-set(sources(db)):
            drop_listings(db,board)
            db.execute("DELETE FROM feeds WHERE board=?",(board,))
    return {"updated":True}


def refresh(storage):
    current = datetime.fromisoformat(now())
    cutoff = max(current - timedelta(minutes=20),
                 datetime.fromtimestamp(PARSER_MTIME,current.tzinfo)).isoformat(timespec="seconds")
    with storage.connect() as db:
        checked = dict(db.execute("SELECT board,checked FROM feeds WHERE available"))
        pending = {}
        for kind,token in sources(db):
            ttl = PROVIDER_TTL.get(kind)
            since = (current-ttl).isoformat() if ttl else cutoff
            if checked.get(token,"") <= since and not paused(db,token) and not paused(db,"@"+kind):
                pending.setdefault(kind,[]).append(token)
        # Lever and Ashby only supply an account slug. Keep the name already used for local holds.
        labels = {}
        if "lever" in pending or "ashby" in pending:
            labels = {(k,t.casefold()):name for k,t,name in db.execute(
                "SELECT kind,token,company FROM employer_directory WHERE retired=0 AND kind IN ('lever','ashby')")}
            for company,url in db.execute("SELECT company,url FROM jobs ORDER BY rowid"):
                if board := jobs.board_post(url):
                    labels[(board[0],board[1].casefold())] = company
            for company, in db.execute("SELECT company FROM employer_pauses"):
                for kind in ("lever","ashby"):
                    labels[(kind,company.casefold())] = company

    terms = search_terms(storage) if pending else None
    # Parallel across providers. A 429 never leaves a whole pool of queued calls to that host.
    def update(kind):
        for board in pending[kind]:
            try:
                signals,items = fetch((kind,board),terms)
            except READ_FAILURES as error:
                with storage.connect(write=True) as db:
                    stop = pause(db,kind,board,error)
                    db.execute("INSERT OR REPLACE INTO feeds VALUES(?,?,0,0)",(board,now()))
                if stop:
                    break
                continue
            label = labels.get((kind,board.casefold())) if kind in ("lever","ashby") else None
            saved = [(jobs.identity(item[3]),(label or item[0],*item[1:])) for item in items]
            with storage.connect(write=True) as db:
                db.execute("DELETE FROM feed_limits WHERE source IN (?,?)",(board,"@"+kind))
                db.execute("INSERT OR REPLACE INTO feeds VALUES(?,?,1,?)",(board,now(),len(items)))
                drop_listings(db,board)
                db.executemany("INSERT OR REPLACE INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                               ((posting,board,*item[:9]) for posting,item in saved))
                db.executemany("INSERT OR REPLACE INTO listing_info VALUES(?,?,?)",
                               ((posting,*item[9:]) for posting,item in saved if len(item)>9))
                for posting,_ in saved:
                    if posting in signals:
                        index_signals(db,posting,signals[posting])
        if kind == "smart":
            fill_details(storage,terms=terms)

    if len(pending)==1:
        update(next(iter(pending)))
    elif pending:
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(update,pending))


def employer_keys(company, url):
    yield company_key(company)
    if post := jobs.board_post(url):
        yield post[0]+"/"+post[1].casefold()


def fit(hit, recent, prefs):
    title = hit["title"]
    minimum = hit["years"] if hit["saved"] else experience(hit["requirement"])
    # "Member of Technical Staff" is also used for early and intermediate IC levels.
    level = re.sub("member of technical staff","",title,flags=re.I)
    hit["minimum"] = minimum
    hit["checkTenure"] = bool(hit["specific"]) if hit["saved"] else check_tenure(hit["requirement"])
    hit["stretch"] = (prefs["years"] is not None and minimum > prefs["years"]) or bool(
        re.search(r"\b(staff|principal|director|architect|distinguished)\b",level,re.I))
    hit["senior"] = bool(SENIOR.search(title))
    hit["ai"] = bool(AI.search(title) or GENERAL.search(title) and AI.search(hit["requirement"]+" "+hit["summary"]))
    hit["level"] = bool(LEVEL.search(title))
    hit["below"] = hit["max_pay"] is not None and hit["max_pay"] < prefs["floor"]
    hit["india"] = bool(INDIA.search(hit["location"]))
    hit["globalRemote"] = bool(GLOBAL.search(hit["location"]+" "+title))
    # Review order only. Never equate an overall tenure match to experience in a specialty.
    target = hit["ai"] or hit["level"] and re.search(r"\b(?:software engineer|sde|mts|member of technical staff)",title,re.I)
    if hit["skills"]:
        target = target or re.search(r"\b(back.?end|full.?stack|front.?end|python|platform)\b|^(?:senior )?software engineer\b",title,re.I)
    hit["priority"] = bool(recent and target and hit["india"] and minimum and prefs["years"] is not None and not hit["checkTenure"]
                           and not hit["stretch"] and not hit["below"] and not hit["pause"]
                           and not hit["discovery"] and not hit["sourcePaused"] and not hit["contacted"])


def feed_status(db):
    limits = {r["source"]:dict(r) for r in db.execute("SELECT * FROM feed_limits")}
    sources_by_name = {token:kind for kind,token in sources(db)}
    results = {f["board"]:f for f in rows(db,"SELECT * FROM feeds")}
    for token,kind in sources_by_name.items():
        limit = limits.get("@"+kind) or limits.get(token)
        result = results.setdefault(token,dict(board=token,checked="",found=0,available=0))
        if limit:
            result.update(reason=limit["reason"],retry_at=limit["retry_at"])
    return sorted(results.values(),key=lambda f:f["board"].casefold())


def available(db, scope=None, skills=(), source=None):
    prefs = jobs.preferences(db)
    skills = set(skills).union(prefs["skills"])
    scope = scope or prefs["scope"]
    if scope not in ("india","remote","world"):
        raise ValueError("Choose India, worldwide remote or all countries.")
    if source not in (None,"live","saved"):
        raise ValueError("Choose a listing source.")
    saved = source=="saved" or (source is None and not db.execute("SELECT 1 FROM feeds WHERE available").fetchone()
                                and bool(db.execute("SELECT 1 FROM catalog").fetchone()))
    listings = """SELECT o.*,f.checked,i.code AS form_code FROM openings o JOIN feeds f USING(board)
                  LEFT JOIN listing_info i USING(posting)
                  WHERE f.available AND (i.expires IS NULL OR i.expires>unixepoch())"""
    if saved:
        listings = """SELECT *, '' AS requirement,'' AS summary,seen AS checked,NULL AS form_code FROM catalog"""
    hits = rows(db,f"""SELECT o.*, (SELECT reason FROM employer_pauses h WHERE h.company=o.company) AS pause
        FROM ({listings}) o WHERE NOT EXISTS (SELECT 1 FROM jobs j WHERE j.posting=o.posting)
        ORDER BY o.posted DESC,o.company,o.title""")
    if scope=="india":
        hits = [hit for hit in hits if INDIA.search(hit["location"])]
    elif scope=="remote":
        hits = [hit for hit in hits if GLOBAL.search(hit["location"]+" "+hit["title"])]
    # A lead board may punctuate locations differently. Keep the employer link if only the lead is saved.
    def label(row, mirror):
        location = row["location"].casefold()
        if mirror:
            location = tuple(re.findall(r"\w+",location))
        return row["company"].casefold(),row["title"].casefold(),location
    tracked, known = set(),set()
    for row in db.execute("SELECT company,title,location,url FROM jobs"):
        tracked.update(jobs.listing_keys(row["url"]))
        known.add(label(row,True))
        if not jobs.lead_site(row["url"]):
            known.add(label(row,False))
    unique = []
    terms = skill_pattern(skills)
    skill_names = {skill.casefold():skill for skill in skills}
    indexed = {}
    if skill_names and not saved:
        for posting,skill in db.execute("SELECT posting,skill FROM posting_skills"):
            if skill in skill_names:
                indexed.setdefault(posting,set()).add(skill)
    for hit in hits:
        keys = jobs.listing_keys(hit["url"])
        hit["discovery"] = bool(jobs.lead_site(hit["url"]))
        if not tracked.intersection(keys) and label(hit,hit["discovery"]) not in known:
            tracked.update(keys)
            unique.append(hit)
    hits = unique
    day = today()
    current = day.isoformat()
    quarter = (day-timedelta(days=89)).isoformat()
    since = (day-timedelta(days=29)).isoformat()
    recent = {}
    for company,url,submitted in db.execute("SELECT company,url,submitted FROM jobs WHERE submitted>=? ORDER BY submitted",(since,)):
        for key in employer_keys(company,url):
            recent[key] = submitted
    feeds = feed_status(db)
    limited = {f["board"] for f in feeds if f.get("reason")}
    preferred = {company_key(c) for c in prefs["companies"]}
    for hit in hits:
        hit["preferred"] = company_key(hit["company"]) in preferred
        code = hit.pop("form_code") or ""
        hit["saved"] = saved
        hit["requirement"] = job_requirement(hit["requirement"])
        hit["sourcePaused"] = hit["board"] in limited
        hit["needsDetails"] = bool(not saved and hit["url"].startswith("https://jobs.smartrecruiters.com/")
                                   and not hit["requirement"] and not hit["summary"])
        hit["form"] = not hit["discovery"] and not hit["pause"] and not hit["sourcePaused"] and code.isdecimal()
        hit["contacted"] = max((recent.get(k,"") for k in employer_keys(hit["company"],hit["url"])),default="")
        overlap = matches(terms," ".join((hit["title"],hit["requirement"],hit["summary"])))
        overlap.update(indexed.get(hit["posting"],()))
        overlap.discard(hit["company"].casefold())
        hit["skills"] = [skill_names[key] for key in sorted(overlap) if key in skill_names]
        fit(hit,not saved and quarter<=(hit["posted"] or "")<=current,prefs)
        if saved and hit["minimum"]:
            amount = hit["minimum"]
            hit["requirement"] = f"{amount} year{'s' if amount!=1 else ''} listed. Check the exact requirement on the posting."
    week = (day-timedelta(days=6)).isoformat()
    hits.sort(key=lambda h:(bool(h["pause"] or h["sourcePaused"]),h["below"],h["stretch"],not h["india"],
                            bool(h["contacted"]),h["discovery"],h["posted"]<since,not h["preferred"],not h["priority"],
                            not (h["skills"] or h["ai"] or SOFTWARE.search(h["title"])),
                            h["posted"]<week,not h["skills"],not h["ai"],not h["level"],h["checkTenure"],
                            jobs.location_rank(h["location"]),-len(h["skills"]),not h["senior"]))
    groups = {}
    for item in hits:
        key = item["company"].casefold(),item["title"].casefold()
        if key in groups:
            groups[key]["alternatives"].append(item)
        else:
            item["alternatives"] = []
            groups[key] = item
    return dict(openings=list(groups.values()),feeds=feeds,date=current,scope=scope,source="saved" if saved else "live")


def questions(data):
    """Keep labels, never answers. Do not treat consent or demographic fields as profile data."""
    for group in ("questions","location_questions","compliance","demographic_questions"):
        items = data.get(group) or []
        if isinstance(items,dict):
            items = items.get("questions",[])
        for item in items:
            if "questions" in item:
                yield from questions({"compliance":item["questions"]})
                continue
            fields = {f.get("type") for f in item.get("fields",[])}
            if fields=={"input_hidden"}:
                continue
            label = " ".join(unescape(re.sub(r"<[^>]*>"," ",item["label"])).split())[:600]
            kind = ("Personal choice" if group in ("compliance","demographic_questions") else
                    "File" if "input_file" in fields else "Answer")
            yield label, bool(item.get("required")), kind
    for consent in data.get("data_compliance") or []:
        if any(consent.get(key) for key in ("requires_consent","requires_processing_consent","requires_retention_consent")):
            yield "Review processing and retention terms",True,"Consent"


def saved_forms(db):
    if paused(db,"@greenhouse"):
        return set()
    return {posting for posting,code in db.execute("""SELECT j.posting,i.code FROM jobs j
            JOIN listing_info i USING(posting) JOIN openings o USING(posting) JOIN feeds f ON f.board=o.board
            WHERE f.available AND j.stage IN ('Shortlisted','Form started') AND i.code IS NOT NULL""")
            if code.isdecimal()}


def check_form(storage, posting):
    """Use only a listing ID returned by the public feed. Never fetch a caller-supplied URL."""
    cutoff = (datetime.fromisoformat(now())-timedelta(minutes=20)).isoformat(timespec="seconds")
    with storage.connect() as db:
        row = db.execute("""SELECT board,code FROM openings JOIN listing_info USING(posting)
                            JOIN feeds USING(board) WHERE posting=? AND available AND NOT EXISTS
                            (SELECT 1 FROM employer_pauses h WHERE h.company=openings.company)""",(posting,)).fetchone()
        if (not row or row["board"] in jobs.LEAD_SITES.values() or not (row["code"] or "").isdecimal()
                or not re.fullmatch(r"[A-Za-z0-9][\w.-]*",row["board"])):
            raise ValueError("Open the employer’s site to check this form.")
        token,code = row
        cached = db.execute("SELECT checked,issue FROM form_checks WHERE posting=? AND checked>?",(posting,cutoff)).fetchone()
        if cached:
            return dict(cached,fields=rows(db,"SELECT label,required,kind FROM form_fields WHERE posting=? ORDER BY position",(posting,)))
        if paused(db,"@greenhouse"):
            raise ValueError("Greenhouse is paused. See Job boards for the retry time.")
    fields,issue = [],""
    try:
        data = read(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs/{code}?questions=true")
        if str(data["id"])!=code:
            raise ValueError("Posting changed")
        fields = list(questions(data))
        if not fields:
            issue = "No fields published. Check the form on the employer’s site."
    except READ_FAILURES as error:
        status = getattr(error,"code",None)
        issue = "Form unavailable. Check the employer’s site before proceeding."
        if status in (404,410):
            issue = "Posting no longer listed. Do not apply."
        if provider_error(error):
            with storage.connect(write=True) as db:
                pause(db,"greenhouse",token,error)
            issue = "Greenhouse paused. See Job boards for the retry time."
    checked = now()
    with storage.connect(write=True) as db:
        db.execute("INSERT OR REPLACE INTO form_checks VALUES(?,?,?)",(posting,checked,issue))
        db.execute("DELETE FROM form_fields WHERE posting=?",(posting,))
        db.executemany("INSERT INTO form_fields VALUES(?,?,?,?,?)",
                       ((posting,n,*field) for n,field in enumerate(fields)))
        if issue.startswith("Posting no longer"):
            retire_listing(db,posting)
    return dict(checked=checked,issue=issue,fields=[dict(label=l,required=r,kind=k) for l,r,k in fields])


def shortlist(db, posting, reserve=False, *, saved=False):
    if saved:
        item = db.execute("SELECT * FROM catalog WHERE posting=?",(posting,)).fetchone()
        if not item or reserve:
            raise ValueError("Confirm a current posting before reserving a form.")
        note = f"Last listed {item['seen']} · {item['board']}. Check the employer’s current posting before applying."
        return jobs.save_job(db,dict(item,action="add",note=note))
    item = db.execute("""SELECT o.*,f.checked FROM openings o JOIN feeds f USING(board) LEFT JOIN listing_info i USING(posting)
                         WHERE posting=? AND f.available AND (i.expires IS NULL OR i.expires>unixepoch())""",(posting,)).fetchone()
    if not item:
        raise ValueError("Refresh openings to see whether this role is still listed.")
    if reserve and (item["checked"][:10]!=today().isoformat() or any(
            f.get("reason") and f["board"]==item["board"] for f in feed_status(db))):
        raise ValueError("This board is paused or stale. Confirm an updated listing before reserving.")
    note = " ".join(p for p in (item["summary"],job_requirement(item["requirement"])) if p)
    if jobs.lead_site(item["url"]):
        note = f"Source · {item['board']}\n"+note
    return jobs.save_job(db,dict(item,action="add",note=note))
