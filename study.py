"""Persistent study sessions, lesson checks and access to the local guide."""

from datetime import date, datetime, timedelta, timezone
import math
import re
import sqlite3
from urllib.parse import urlparse

from practice import BOSSES
from reading import exercise


ZONE = timezone(timedelta(hours=5, minutes=30))
PARTS = [
    ("hull", "Survey white", 0), ("drive", "Ion drive", 0),
    ("drive", "Solar flare", 1), ("hull", "Aurora", 3),
    ("shield", "Orbital shield", 5), ("drive", "Twin plasma", 12),
    ("hull", "Deep space", 25), ("shield", "Pulsar field", 50),
    ("hull", "Solar gold", 100), ("drive", "Warp drive", 250)
]

STUDY_TABLES = """
CREATE TABLE IF NOT EXISTS days(
    day INTEGER PRIMARY KEY, minutes INTEGER NOT NULL, seconds INTEGER DEFAULT 0, ended TEXT
);
INSERT OR IGNORE INTO days(day,minutes) VALUES(1,45);
CREATE TABLE IF NOT EXISTS clears(
    lesson TEXT PRIMARY KEY, day INTEGER, xp INTEGER, finished TEXT
);
CREATE TABLE IF NOT EXISTS attempts(
    id INTEGER PRIMARY KEY, lesson TEXT, step INTEGER, day INTEGER, answered TEXT, mode TEXT,
    correct INTEGER, value TEXT, check_count INTEGER, test_count INTEGER
);
CREATE INDEX IF NOT EXISTS attempts_lesson ON attempts(lesson,mode,step);
CREATE TABLE IF NOT EXISTS reviews(
    lesson TEXT, step INTEGER, due TEXT, successes INTEGER DEFAULT 0, PRIMARY KEY(lesson,step)
);
CREATE TABLE IF NOT EXISTS answers(
    lesson TEXT, step INTEGER, content TEXT, updated TEXT, PRIMARY KEY(lesson,step)
);
CREATE TABLE IF NOT EXISTS notebook(
    page INTEGER PRIMARY KEY, note TEXT DEFAULT '', bookmark INTEGER DEFAULT 0, read_at TEXT
);
CREATE TABLE IF NOT EXISTS paper_notes(
    unit INTEGER PRIMARY KEY, scan TEXT DEFAULT '', analysis TEXT DEFAULT '', reconstruction TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS equipment(slot TEXT PRIMARY KEY, part INTEGER);
CREATE TABLE IF NOT EXISTS resume(
    lesson TEXT PRIMARY KEY, page INTEGER, updated TEXT
);
CREATE TABLE IF NOT EXISTS saved_links(
    url TEXT PRIMARY KEY, title TEXT, track TEXT, task TEXT, complete INTEGER DEFAULT 0
);
"""


def now():
    return datetime.now(ZONE).isoformat(timespec="seconds")


def today():
    return datetime.now(ZONE).date()


def rows(db, query, args=()):
    return [dict(row) for row in db.execute(query, args)]


def text_field(value, size=10000):
    if not isinstance(value, str) or len(value) > size:
        raise ValueError(f"Use text up to {size:,} characters.")
    return value


def link_url(raw):
    url = text_field(raw, 2048).strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None or any(char.isspace() for char in url):
        raise ValueError("Enter a valid HTTP or HTTPS link.")
    return url


def session(db):
    return dict(db.execute("SELECT * FROM days ORDER BY day DESC LIMIT 1").fetchone())


def xp_for(lesson):
    return {"Boss": 150, "Lab": 75, "Capstone": 100, "Python": 50, "Interview": 40,
            "Design": 50, "Paper": 35}.get(lesson["kind"], 25)


def public_lesson(row):
    result = dict(row)
    if result["kind"] == "Boss":
        result["title"] = BOSSES[result["phase"]][0]
    result["xp"] = xp_for(result)
    return result


def lesson_row(db, identifier):
    lesson = db.execute("""SELECT l.*, u.title AS source, u.kind AS source_kind, u.last AS source_end,
                          s.number AS section_number, c.finished AS cleared
                          FROM lessons l JOIN units u ON u.first=l.unit
                          LEFT JOIN sections s ON l.section=s.id
                          LEFT JOIN clears c ON c.lesson=l.id WHERE l.id=?""", (identifier,)).fetchone()
    if lesson is None:
        raise ValueError("Choose a lesson from the map.")
    return public_lesson(lesson)


def current_position(db):
    return db.execute("""SELECT min(position) FROM lessons l
                         WHERE NOT EXISTS(SELECT 1 FROM clears c WHERE c.lesson=l.id)""").fetchone()[0]


def current_step(db, identifier):
    return db.execute("""SELECT coalesce(max(step)+1,0) FROM attempts
                         WHERE lesson=? AND mode='voyage' AND correct=1""", (identifier,)).fetchone()[0]


def dashboard(db):
    day = session(db)
    daily = rows(db, """SELECT l.*,c.finished AS cleared FROM clears c JOIN lessons l ON l.id=c.lesson
                         WHERE c.day=? ORDER BY l.position""", (day["day"],))
    estimated = sum(row["minutes"] for row in daily)
    used = estimated
    position = current_position(db)
    upcoming = []
    if position:
        for row in db.execute("SELECT * FROM lessons WHERE position>=? ORDER BY position LIMIT 12", (position,)):
            if used >= day["minutes"]:
                break
            lesson = public_lesson(row)
            lesson["planned"] = min(row["minutes"], day["minutes"] - used)
            upcoming.append(lesson)
            used += row["minutes"]
    totals = dict(db.execute("""SELECT count(*) AS cleared,coalesce(sum(xp),0) AS xp,
                                coalesce(sum(kind='Boss'),0) AS bosses FROM clears JOIN lessons ON lessons.id=clears.lesson""").fetchone())
    phases = rows(db, """SELECT p.*,count(l.id) AS total,count(c.lesson) AS cleared
                         FROM phases p JOIN lessons l USING(phase) LEFT JOIN clears c ON c.lesson=l.id
                         GROUP BY p.phase ORDER BY p.phase""")
    for phase in phases:
        phase["boss"] = BOSSES[phase["phase"]][0]
    progress = dict(db.execute("""SELECT count(read_at) AS pages_read,coalesce(sum(bookmark),0) AS bookmarks,
                                  coalesce(sum(note!=''),0) AS notes FROM notebook""").fetchone())
    due = rows(db, """SELECT r.*,l.title FROM reviews r JOIN lessons l ON l.id=r.lesson
                      JOIN clears c ON c.lesson=l.id WHERE r.due<=? ORDER BY due,position,step""", (today().isoformat(),))
    review_count = db.execute("SELECT count(*) FROM reviews").fetchone()[0]
    sessions = rows(db, """SELECT d.day,d.minutes,d.seconds,d.ended,count(c.lesson) AS cleared,
                           coalesce(sum(c.xp),0) AS xp FROM days d LEFT JOIN clears c USING(day)
                           WHERE d.ended IS NOT NULL GROUP BY d.day ORDER BY d.day DESC""")
    equipped = {"hull": 0, "drive": 1}
    equipped.update({row[0]: row[1] for row in db.execute("SELECT slot,part FROM equipment")})
    parts = [dict(id=index, slot=slot, name=name, required=required, equipped=equipped.get(slot) == index)
             for index, (slot, name, required) in enumerate(PARTS)]
    current = None
    if position:
        current = public_lesson(db.execute("SELECT * FROM lessons WHERE position=?", (position,)).fetchone())
        current["started"] = bool(db.execute("SELECT 1 FROM resume WHERE lesson=?", (current["id"],)).fetchone())
    return dict(day=day, current=current, daily=[public_lesson(row) for row in daily],
                upcoming=upcoming, totals=totals, phases=phases, parts=parts, due=due,
                reviewCount=review_count, progress=progress, date=today().isoformat(), sessions=sessions,
                dayComplete=estimated >= day["minutes"] or day["seconds"] >= day["minutes"]*60)


def lesson_info(db, identifier):
    lesson = lesson_row(db, identifier)
    activity = exercise(db, lesson)
    steps = [{key: value for key, value in step.items() if key not in ("answer", "feedback")}
             for step in activity["steps"]]
    resume = db.execute("SELECT page FROM resume WHERE lesson=?", (identifier,)).fetchone()
    drafts = {row[0]: row[1] for row in db.execute("SELECT step,content FROM answers WHERE lesson=?", (identifier,))}
    attempts = rows(db, """SELECT step,answered,correct,mode,value FROM attempts
                           WHERE lesson=? ORDER BY id DESC LIMIT 30""", (identifier,))
    unit = lesson["unit"]
    journal = db.execute("SELECT * FROM paper_notes WHERE unit=?", (unit,)).fetchone()
    position = current_position(db)
    index = current_step(db, identifier) if position == lesson["position"] else 0
    start = lesson["first"] if index == 0 and lesson["kind"] != "Boss" else steps[index].get("page") or lesson["focus"]
    return dict(lesson=lesson, explanation=activity["explanation"], steps=steps, drafts=drafts, attempts=attempts,
                step=index, page=resume[0] if resume and position == lesson["position"] else start,
                journal=dict(journal) if journal else {},
                canEarn=position == lesson["position"])


def checked_value(step, payload):
    answer = payload.get("answer")
    kind = step["type"]
    if kind == "order":
        if not isinstance(answer, list) or not all(isinstance(entry, str) for entry in answer) or sorted(answer) != sorted(step["options"]):
            raise ValueError("Arrange each step once.")
        return answer == step["answer"], "\n".join(answer), 0, 0
    answer = text_field(answer, 60000).strip()
    if not answer:
        raise ValueError("Enter your answer first.")
    if kind == "number":
        try:
            numeric = float(answer.replace(",", ""))
        except ValueError:
            raise ValueError("Enter a numeric answer.") from None
        return math.isclose(numeric, step["answer"], rel_tol=1e-5, abs_tol=1e-7), answer, 0, 0
    if kind == "choice":
        if answer not in step["options"]:
            raise ValueError("Choose one of the answers shown.")
        return answer == step["answer"], answer, 0, 0
    if kind == "work":
        checks = payload.get("checks")
        if len(answer) < 20 or not isinstance(checks, list) or len(checks) != len(step["rubric"]) or not all(item is True for item in checks):
            raise ValueError("Save a specific response or lab result and check it against every criterion.")
        return True, answer, len(checks), 0
    if kind == "python":
        tests = payload.get("tests")
        if not isinstance(tests, list) or not tests or len(tests) != len(step["tests"]):
            raise ValueError("Run this solution against all its tests.")
        passed = sum(item is True for item in tests)
        return passed == len(tests), answer, passed, len(tests)
    raise ValueError("Unknown type of practice.")


def grade(db, data):
    identifier = data.get("lesson")
    lesson = lesson_row(db, identifier)
    activities = exercise(db, lesson)["steps"]
    index = data.get("step")
    if type(index) is not int or not 0 <= index < len(activities):
        raise ValueError("Reopen this lesson to load its questions.")
    mode = data.get("mode", "voyage")
    if mode not in ("voyage", "review", "practice"):
        raise ValueError("Choose a practice mode.")
    if mode == "voyage" and (lesson["position"] != current_position(db) or index != current_step(db, identifier)):
        raise ValueError("Progress changed. Reopen the current lesson to continue.")
    if mode == "review":
        review = db.execute("SELECT successes,due FROM reviews WHERE lesson=? AND step=?", (identifier, index)).fetchone()
        if not lesson["cleared"] or not review or review["due"] > today().isoformat():
            raise ValueError("This review is already complete or scheduled for later.")
    step = activities[index]
    correct, value, checks, test_count = checked_value(step, data)
    day = session(db)["day"]
    db.execute("""INSERT INTO attempts(lesson,step,day,answered,mode,correct,value,check_count,test_count)
                  VALUES(?,?,?,?,?,?,?,?,?)""", (identifier, index, day, now(), mode, correct, value, checks, test_count))
    if step["type"] in ("python", "work"):
        db.execute("INSERT OR REPLACE INTO answers VALUES (?,?,?,?)", (identifier, index, value, now()))
    xp = 0
    if not correct and mode != "practice":
        due = (today() + timedelta(days=1)).isoformat()
        db.execute("INSERT OR REPLACE INTO reviews VALUES(?,?,?,0)", (identifier, index, due))
    if correct and mode == "review":
        level = review["successes"] + 1
        if level >= 3:
            db.execute("DELETE FROM reviews WHERE lesson=? AND step=?", (identifier, index))
        else:
            due = today() + timedelta(days=3 if level == 1 else 7)
            db.execute("UPDATE reviews SET successes=?,due=? WHERE lesson=? AND step=?",
                       (level, due.isoformat(), identifier, index))
    finished = correct and (mode == "review" or index + 1 == len(activities))
    if finished and mode == "voyage":
        xp = lesson["xp"]
        db.execute("INSERT INTO clears VALUES(?,?,?,?)", (identifier, day, xp, now()))
    elif correct and mode == "voyage" and activities[index + 1].get("page"):
        db.execute("INSERT OR REPLACE INTO resume VALUES (?,?,?)", (identifier, activities[index + 1]["page"], now()))
    feedback = step["feedback"] if correct else step["hint"]
    scheduled = db.execute("SELECT due FROM reviews WHERE lesson=? AND step=?", (identifier, index)).fetchone()
    return dict(correct=correct, feedback=feedback, xp=xp, finished=finished,
                reviewDue=scheduled[0] if scheduled and mode != "practice" else None,
                page=step.get("page") or lesson["focus"], mode=mode)


def valid_page(db, page):
    if type(page) is not int or not db.execute("SELECT 1 FROM pages WHERE page=?", (page,)).fetchone():
        raise ValueError("Choose an existing page.")
    return page


def save_study(db, data):
    action = data.get("action")
    if action == "answer":
        return grade(db, data)
    if action in ("minutes", "tick", "end-day"):
        day = session(db)
        if data.get("day") != day["day"]:
            raise ValueError("A new day has started. Reload your voyage.")
        if action == "minutes":
            minutes = data.get("minutes")
            if minutes not in (15, 45):
                raise ValueError("Choose 15 or 45 minutes.")
            db.execute("UPDATE days SET minutes=? WHERE day=?", (minutes, day["day"]))
        elif action == "tick":
            seconds = data.get("seconds")
            if type(seconds) is not int or not 1 <= seconds <= 120:
                raise ValueError("Invalid study time.")
            db.execute("UPDATE days SET seconds=seconds+? WHERE day=?", (seconds, day["day"]))
        else:
            if not day["seconds"] and not db.execute("SELECT 1 FROM clears WHERE day=?", (day["day"],)).fetchone():
                raise ValueError("Start a lesson before ending the day.")
            db.execute("UPDATE days SET ended=? WHERE day=?", (now(), day["day"]))
            db.execute("INSERT INTO days(day,minutes) VALUES (?,?)", (day["day"] + 1, day["minutes"]))
        return session(db)
    if action == "equip":
        part = data.get("part")
        if type(part) is not int or not 0 <= part < len(PARTS):
            raise ValueError("Choose a ship part.")
        slot, name, required = PARTS[part]
        if required > db.execute("SELECT count(*) FROM clears").fetchone()[0]:
            raise ValueError("Earn this part by clearing more lessons.")
        if slot == "shield" and data.get("remove"):
            db.execute("DELETE FROM equipment WHERE slot=?", (slot,))
        else:
            db.execute("INSERT OR REPLACE INTO equipment VALUES(?,?)", (slot, part))
        return {"part": name}
    if action in ("bookmark", "note", "read", "resume"):
        page = valid_page(db, data.get("page"))
        if action == "resume":
            lesson = lesson_row(db, data.get("lesson"))
            if lesson["first"] <= page <= lesson["last"]:
                db.execute("INSERT OR REPLACE INTO resume VALUES (?,?,?)", (lesson["id"], page, now()))
            return {"page": page}
        db.execute("INSERT OR IGNORE INTO notebook(page) VALUES(?)", (page,))
        if action == "note":
            db.execute("UPDATE notebook SET note=? WHERE page=?", (text_field(data.get("value"), 30000), page))
        elif action == "bookmark":
            db.execute("UPDATE notebook SET bookmark=? WHERE page=?", (data.get("value") is True, page))
        else:
            db.execute("UPDATE notebook SET read_at=? WHERE page=?", (now() if data.get("value") is True else None, page))
        return page_info(db, page)
    if action == "paper":
        unit = data.get("unit")
        if not db.execute("SELECT 1 FROM units WHERE first=? AND kind='Paper'", (unit,)).fetchone():
            raise ValueError("Choose a research paper.")
        values = [text_field(data.get(field, ""), 30000) for field in ("scan", "analysis", "reconstruction")]
        db.execute("INSERT OR REPLACE INTO paper_notes VALUES(?,?,?,?)", (unit, *values))
        return {"unit": unit}
    if action == "draft":
        lesson = lesson_row(db, data.get("lesson"))
        index = data.get("step")
        if type(index) is not int or not 0 <= index < len(exercise(db, lesson)["steps"]):
            raise ValueError("Choose an exercise.")
        db.execute("INSERT OR REPLACE INTO answers VALUES (?,?,?,?)",
                   (lesson["id"], index, text_field(data.get("value"), 60000), now()))
        return {"saved": True}
    if action == "resource":
        url = link_url(data.get("url"))
        title = text_field(data.get("title"), 200).strip()
        if not title:
            raise ValueError("Name the resource.")
        try:
            db.execute("INSERT INTO saved_links VALUES (?,?,?,?,?)",
                       (url, title, text_field(data.get("track", ""), 128), text_field(data.get("task", ""), 2000), 0))
        except sqlite3.IntegrityError:
            raise ValueError("That resource is already in the library.") from None
        return {"saved": True}
    if action == "resource-complete":
        db.execute("UPDATE saved_links SET complete=? WHERE url=?", (data.get("value") is True, link_url(data.get("url"))))
        return {"saved": True}
    raise ValueError("Choose an available study action.")


def page_info(db, page):
    valid_page(db, page)
    data = dict(db.execute("""SELECT p.page,p.unit,p.method,p.width,p.height,u.title,u.phase,u.kind,u.last,
                                     coalesce(n.note,'') AS note,coalesce(n.bookmark,0) AS bookmark,n.read_at
                              FROM pages p JOIN units u ON u.first=p.unit LEFT JOIN notebook n USING(page)
                              WHERE p.page=?""", (page,)).fetchone())
    data["links"] = rows(db, "SELECT label,url FROM links WHERE page=?", (page,))
    data["lessons"] = rows(db, """SELECT id,title FROM lessons WHERE first<=? AND last>=?
                                  AND kind!='Boss' ORDER BY position""", (page, page))
    return data


def library(db):
    units = rows(db, """SELECT u.*,count(l.id) AS total,count(c.lesson) AS cleared,count(r.lesson) AS started
                        FROM units u JOIN lessons l ON u.first=l.unit AND l.kind!='Boss'
                        LEFT JOIN clears c ON c.lesson=l.id LEFT JOIN resume r ON r.lesson=l.id
                        GROUP BY u.first ORDER BY u.first""")
    pages = dict(db.execute("SELECT unit,count(*) FROM notebook JOIN pages USING(page) WHERE read_at IS NOT NULL GROUP BY unit"))
    for unit in units:
        unit["read"] = pages.get(unit["first"], 0)
    notes = rows(db, """SELECT n.*, u.title FROM notebook n JOIN pages p USING(page) JOIN units u ON p.unit=u.first
                        WHERE n.note!='' OR n.bookmark ORDER BY page""")
    resources = rows(db, "SELECT * FROM saved_links ORDER BY rowid DESC")
    links = rows(db, "SELECT page,label,url FROM links ORDER BY page,rowid")
    for item in links:
        item["label"] = re.split(r"https?://", item["label"])[0].strip() or urlparse(item["url"]).hostname
    papers = rows(db, """SELECT n.*, u.title FROM paper_notes n JOIN units u ON n.unit=u.first
                         WHERE n.scan!='' OR n.analysis!='' OR n.reconstruction!='' ORDER BY n.unit""")
    work = rows(db, """SELECT a.lesson,a.step,a.updated,a.content,l.title,l.first,l.kind FROM answers a
                       JOIN lessons l ON l.id=a.lesson WHERE trim(a.content)!='' ORDER BY a.updated DESC""")
    return dict(units=units, notes=notes, resources=resources, links=links, papers=papers, work=work,
                gaps=rows(db, "SELECT page,title FROM sections WHERE layer='source-gap'"))


def search(db, query, offset, units=None):
    query = text_field(query, 180).strip()
    tokens = re.findall(r"\w+", query)
    if not tokens or len(tokens) > 16 or offset < 0:
        raise ValueError("Search for one to sixteen words.")
    expression = " AND ".join('"' + token + '"*' for token in tokens)
    sources = [] if units is None else [int(source) for source in units.split(",")]
    if len(sources) > 200 or any(source < 1 or source > 10402 for source in sources):
        raise ValueError("Choose sources from the guide.")
    scope = " AND p.unit IN (" + ",".join("?" for _ in sources) + ")" if sources else ""
    pages = rows(db, f"""SELECT p.page,u.title,u.phase,snippet(fulltext,0,'','',' … ',18) AS snippet
                        FROM fulltext JOIN pages p ON p.page=fulltext.rowid JOIN units u ON p.unit=u.first
                        WHERE fulltext MATCH ?{scope} ORDER BY rank,p.page LIMIT 26 OFFSET ?""", (expression,*sources,offset))
    return {"results": pages[:25], "more": len(pages) > 25}


def listing(db, unit=None, phase=None):
    if unit:
        query = "l.unit=? AND l.kind!='Boss'"
        key = unit
    else:
        query = "l.phase=?"
        key = phase
    lessons = [public_lesson(row) for row in db.execute(
        f"""SELECT l.*,c.finished AS cleared,s.number AS section_number FROM lessons l
            LEFT JOIN clears c ON c.lesson=l.id LEFT JOIN sections s ON l.section=s.id
            WHERE {query} ORDER BY position""", (key,))]
    if not lessons:
        raise ValueError("This selection contains no lessons.")
    result = {"lessons": lessons}
    if unit:
        result["readPages"] = [row[0] for row in db.execute(
            "SELECT page FROM notebook JOIN pages USING(page) WHERE unit=? AND read_at IS NOT NULL", (unit,))]
    return result
