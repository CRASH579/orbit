"""Private, local search over the public career-ops employer directory."""

from io import BytesIO
import json
import re
from urllib.parse import urlsplit
from zipfile import BadZipFile, ZipFile

from study import now, rows

ARCHIVE = "https://codeload.github.com/career-ops-hq/career-ops/zip/refs/heads/main"
TABLES = """
CREATE TABLE IF NOT EXISTS directory_version(revision TEXT PRIMARY KEY, updated TEXT);
CREATE TABLE IF NOT EXISTS employer_directory(
    url TEXT PRIMARY KEY, company TEXT, provider TEXT, token TEXT COLLATE NOCASE,
    kind TEXT, retired INTEGER, contribution TEXT, search TEXT, followed INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS followed_board ON employer_directory(followed,retired);
CREATE INDEX IF NOT EXISTS directory_retired ON employer_directory(retired,kind);
"""


def display_name(text):
    return "".join(c for c in " ".join(text.split()) if c.isprintable()).strip()


def scan_kind(ats,token,url):
    # Never fetch the directory URL. Only a matching account can enter a fixed provider API.
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}",token):
        return ""
    expected = {
        "ashby":f"https://jobs.ashbyhq.com/{token}",
        "greenhouse":f"https://job-boards.greenhouse.io/{token}",
        "lever":f"https://jobs.lever.co/{token}",
        "smartrecruiters":f"https://careers.smartrecruiters.com/{token}",
    }
    if re.fullmatch(r"[a-z0-9][a-z0-9-]{0,61}[a-z0-9]",token):
        expected["recruitee"] = f"https://{token}.recruitee.com"
    if expected.get(ats)==url.rstrip("/"):
        return "smart" if ats=="smartrecruiters" else ats
    return ""


def parse_archive(data):
    records = []
    try:
        with ZipFile(BytesIO(data)) as archive:
            revision = archive.comment.decode("ascii")
            if not re.fullmatch("[a-f0-9]{40}",revision):
                raise ValueError("Unknown directory version.")
            size = 0
            for entry in archive.infolist():
                match = re.fullmatch(r"career-ops-main/employers/boards/([\w-]+)/[^/]+\.ndjson",entry.filename)
                if not match:
                    continue
                size += entry.file_size
                if size>64_000_000 or entry.file_size>2_000_000:
                    raise ValueError("The employer index is too large.")
                for line in archive.read(entry).splitlines():
                    if not line.strip():
                        continue
                    item = json.loads(line)
                    name,ats,token,url,credit = (item[k] for k in ("name","ats","board","careers_url","contribution"))
                    name = display_name(name)
                    if not all(isinstance(t,str) and t.strip() and t.isprintable() and len(t)<=2048
                               for t in (name,ats,token,url,credit)):
                        continue
                    address = urlsplit(url)
                    if (ats!=match[1] or address.scheme!="https" or address.hostname!=address.netloc.lower()
                            or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}",address.hostname)
                            or address.hostname.endswith((".local",".internal",".localhost",".home.arpa"))
                            or "\\" in url or " " in url):
                        continue
                    kind = scan_kind(ats,token,url)
                    records.append((url,name,ats,token,kind,bool(item.get("retired")),credit,
                                    (name+" "+token).casefold()))
    except (BadZipFile,KeyError,AttributeError,TypeError,UnicodeError,json.JSONDecodeError,RuntimeError) as error:
        raise ValueError("Could not read the employer directory.") from error
    if not any(r[4] and not r[5] for r in records):
        raise ValueError("No supported boards in this directory.")
    return revision,records


def replace(db, revision, records):
    previous = db.execute("SELECT count(*) FROM employer_directory").fetchone()[0]
    if len(records)<previous//2:
        raise ValueError("The directory appears incomplete. Kept the previous version.")
    followed = list(db.execute("SELECT url FROM employer_directory WHERE followed"))
    db.execute("DELETE FROM employer_directory")
    db.executemany("""INSERT INTO employer_directory
        (url,company,provider,token,kind,retired,contribution,search) VALUES(?,?,?,?,?,?,?,?)""",records)
    db.executemany("UPDATE employer_directory SET followed=1 WHERE url=? AND NOT retired AND kind<>''",followed)
    db.execute("DELETE FROM directory_version")
    db.execute("INSERT INTO directory_version VALUES(?,?)",(revision,now()))


def search(db, term, sources):
    query = term.strip().casefold()
    if len(query)>120:
        raise ValueError("Search with a shorter employer name.")
    boards = {token.casefold():kind for kind,token in sources}
    version = db.execute("SELECT * FROM directory_version").fetchone()
    total,scannable = db.execute("SELECT count(*),count(nullif(kind,'')) FROM employer_directory WHERE retired=0").fetchone()
    select = "SELECT url,company,provider,token,kind,followed FROM employer_directory WHERE retired=0 AND "
    if query:
        found = rows(db,select+"""instr(search,?)>0 ORDER BY lower(company)=? DESC,instr(search,?),
                      kind='' ASC,length(company),company LIMIT 15""",(query,query,query))
    else:
        found = rows(db,select+"followed=1 ORDER BY company")
    for row in found:
        kind = boards.get(row["token"].casefold())
        row["tracked"] = bool(kind and kind==row["kind"])
        row["canFollow"] = bool(row["kind"] and not kind)
    return dict(total=total,scannable=scannable,version=dict(version) if version else None,boards=found)


def follow(db, url, selected, sources):
    if not isinstance(url,str):
        raise ValueError("Choose an employer from the directory.")
    board = db.execute("SELECT kind,token,followed FROM employer_directory WHERE url=? AND NOT retired",(url,)).fetchone()
    if not board or not board["kind"] or bool(board["followed"])==selected:
        raise ValueError("Recheck the employer in the directory.")
    if selected and any(token.casefold()==board["token"].casefold() for _,token in sources):
        raise ValueError("This account is already in the scan list.")
    db.execute("UPDATE employer_directory SET followed=? WHERE url=?",(selected,url))
