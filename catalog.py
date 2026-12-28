"""Export public feed metadata and index the portable job list locally."""

import csv
from datetime import date
import hashlib
import io
from pathlib import Path
import re
import sqlite3
from urllib.parse import parse_qsl, urlencode, urlsplit

import jobs

FILE = Path(__file__).with_name("listings.tsv")
FIELDS = ("company","title","location","url","board","posted","years","specific","min_pay","max_pay","seen")
TABLE = """CREATE TABLE IF NOT EXISTS catalog(
    posting TEXT PRIMARY KEY, company TEXT, title TEXT, location TEXT,
    url TEXT, board TEXT, posted TEXT, years INTEGER, specific INTEGER, min_pay REAL, max_pay REAL, seen TEXT
);"""


def public_row(row):
    # Only public feed fields may cross this boundary. A deep link may contain a login token.
    result = {key:" ".join(str(row[key]).split()) if row[key] is not None else "" for key in FIELDS}
    link = urlsplit(result["url"])
    if (link.scheme!="https" or link.hostname!=link.netloc or not link.hostname
            or not re.fullmatch(r"[\w.-]+\.[a-z]{2,}",link.hostname)
            or not re.fullmatch(r"/[\w:./-]+",link.path) or link.fragment
            or re.search(r"/(?:application|login|confirmation|auth|invite|token)(?:/|$)",link.path,re.I)):
        raise ValueError("Use an employer's public job URL.")
    query = {}
    bare = ""
    for key,value in parse_qsl(link.query,keep_blank_values=True):
        if key.startswith("utm_") or key in ("gh_src","gclid","fbclid"):
            continue
        if key.isdecimal() and not value:
            bare = key
            continue
        if not (key=="gh_jid" and value.isdecimal() or key=="board" and value==result["board"]
                or key=="id" and link.hostname=="news.ycombinator.com" and link.path=="/item" and re.fullmatch("[0-9]+",value)
                or key=="id" and link.path.endswith("/jobdetails") and re.fullmatch(r"[A-Z]+-\d+-[A-Z]\d+_[a-z]{2}",value)):
            raise ValueError("Review the public job URL parameters.")
        if key in query and query[key]!=value:
            raise ValueError("Conflicting job identifiers.")
        query[key] = value
    if bare and bare!=query.get("gh_jid") or "/apply" in link.path and "gh_jid" not in query:
        raise ValueError("Missing public job identifier.")
    result["url"] = link._replace(query=(bare+"&" if bare else "")+urlencode(query)).geturl()
    for key in ("company","title","location","board"):
        text = result[key].strip("- ")
        if (not text or not text.isprintable() or len(text)>500 or text[0] in "=+@"
                or re.search(r"@|https?://|www\.|(?:\d[ ()-]*){10}",text,re.I)):
            raise ValueError("Review the public listing metadata.")
        result[key] = text
    for key in ("posted","seen"):
        if result[key] or key=="seen":
            result[key] = date.fromisoformat(result[key]).isoformat()
    if not re.fullmatch(r"\d{1,2}",result["years"]) or result["specific"] not in ("0","1"):
        raise ValueError("Check the experience requirement.")
    result["min_pay"],result["max_pay"] = jobs.pay_fields(result)
    jobs.identity(result["url"])
    return result


def read(text):
    data = csv.DictReader(io.StringIO(text),dialect="excel-tab")
    if tuple(data.fieldnames or ())!=FIELDS:
        raise ValueError("Check the columns in listings.tsv.")
    for row in data:
        yield public_row(row)


def export(db, path=FILE):
    from openings import experience, check_tenure
    existing = read(path.read_text(encoding="utf-8")) if path.exists() else ()
    entries = {jobs.listing_key(r["url"]):r for r in existing}
    results = db.execute("""SELECT company,title,location,url,board,posted,requirement,min_pay,max_pay,substr(checked,1,10) AS seen
                            FROM openings JOIN feeds USING(board) WHERE available=1""")
    columns = [c[0] for c in results.description]
    for row in results:
        raw = dict(zip(columns,row))
        evidence = raw.pop("requirement") or ""
        item = public_row(dict(raw,years=experience(evidence),specific=int(check_tenure(evidence))))
        key = jobs.listing_key(item["url"])
        if key not in entries or item["seen"]>=entries[key]["seen"]:
            entries[key] = item
    pending = path.with_suffix(".tsv.tmp")
    with pending.open("w",encoding="utf-8",newline="") as handle:
        writer = csv.DictWriter(handle,FIELDS,dialect="excel-tab",lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(entries.values(),key=lambda r:r["url"]))
    pending.replace(path)
    return len(entries)


def install(db, path=FILE):
    if not path.is_file():
        return
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if db.execute("SELECT 1 FROM imports WHERE source='Catalog' AND fingerprint=?", (digest,)).fetchone():
        return
    entries = list(read(raw.decode("utf-8")))
    db.execute("DELETE FROM catalog")
    db.executemany("INSERT INTO catalog VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                   ((jobs.identity(r["url"]),*r.values()) for r in entries))
    db.execute("INSERT OR REPLACE INTO imports VALUES('Catalog',?)",(digest,))


if __name__=="__main__":
    from application_server import STATE_DIR
    with sqlite3.connect((STATE_DIR/"orbit.sqlite3").as_uri()+"?mode=ro",uri=True) as source:
        print(f"{export(source):,} public listings saved to {FILE.name}.")
