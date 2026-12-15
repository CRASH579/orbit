"""Turn this edition's printed tables of contents and source pages into an ordered voyage."""

from collections import defaultdict
import re

from guide_index import PAGE_COUNT, tidy
from practice import MODULES


BOOKS = {
    16: (18, 20, 15, 8),
    205: (207, 209, 210, 12),
    626: (632, 634, 635, 13),
    1004: (1006, 1027, 1043, 21),
    3407: (3413, 3418, 3428, 17),
    3955: (3956, 3960, 3954, 17),
    4745: (4751, 4755, 4768, 10),
    5580: (5586, 5593, 5597, 10),
    7532: (7534, 7535, 7543, 50),
    8172: (8178, 8181, 8185, 11),
    8886: (8894, 8910, 8915, 23),
    9746: (9748, 9753, 9753, 26)
}

SCHEMA = """
    DROP TABLE IF EXISTS lessons;
    DROP TABLE IF EXISTS sections;
    CREATE TABLE sections(
        id INTEGER PRIMARY KEY, unit INTEGER, page INTEGER, number TEXT, title TEXT, layer TEXT,
        UNIQUE(unit, page, number, title)
    );
    CREATE INDEX sections_unit ON sections(unit,page);
    CREATE TABLE lessons(
        position INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, phase INTEGER,
        unit INTEGER, first INTEGER, last INTEGER, focus INTEGER, title TEXT,
        kind TEXT, minutes INTEGER, exercise TEXT, section INTEGER
    );
    CREATE INDEX lessons_phase ON lessons(phase, position);
    CREATE INDEX lessons_unit ON lessons(unit, position);
"""


def contents_lines(document, start, end):
    for page in range(start, end + 1):
        previous = ""
        for raw in document[page - 1].get_text(sort=True).splitlines():
            line = tidy(re.sub(r"(?:\.\s*){2,}", " ", raw.replace("■", " ")))
            line = re.sub(r"^Chapter\s+", "", line)
            if not line:
                continue
            if re.fullmatch(r"(?:\w+ )?contents(?: \w+)?", line, re.I):
                continue
            if previous and not re.match(r"^\d+(\.\d+)*\.?\s+", line):
                line = previous.rstrip("-") + ("" if previous.endswith("-") else " ") + line
            previous = ""
            if not re.search(r"\s+\d{1,4}$", line):
                if re.match(r"^\d+(\.\d+)*\.?\s+\D", line) and len(line) < 140:
                    previous = line
                continue
            yield line


def book_sections(document, first, last):
    start, end, offset, count = BOOKS[first]
    chapters = set()
    entries = []
    for line in contents_lines(document, start, end):
        name, printed = line.rsplit(" ", 1)
        page = int(printed) + offset
        if not first <= page <= last or not name:
            continue
        match = re.match(r"^(\d+(?:\.\d+)*|[A-Z](?:\.\d+)+)\.?\s+(.+)", name)
        if match:
            number, title = match.groups()
            if number.isdigit() and int(number) <= count:
                chapters.add(int(number))
                layer = "chapter"
            elif "." in number:
                layer = "section" if number.count(".") == 1 else "subsection"
            else:
                continue
        elif re.match(r"^(?:Exercises|Historical Notes|Problems|Appendix\b|Further Reading|Bibliography|References|Index|Foreword|Introduction|Notation)", name):
            number, title, layer = "", name, "support"
        elif first == 4745 and "Contents" not in name:
            number, title, layer = "", name, "section"
        else:
            continue
        if page == 10028 and first == 9746:
            layer = "source-gap"
        entries.append((page, number, title, layer))
    if first == 7532:
        # MacKay's contents only lists chapters. Each printed section heading fills one bold block.
        for page in range(first, last + 1):
            for block in document[page - 1].get_text("dict", flags=0)["blocks"]:
                lines = ("".join(s["text"] for s in line["spans"]) for line in block["lines"]
                         if any("CMSSBX" in s["font"] and s["size"] >= 10 for s in line["spans"]))
                label = re.sub(r"(?<=[a-z])-\s+(?=[a-z])", "", tidy(" ".join(lines)))
                match = re.match(r"^(\d+\.\d+)\s+(.+)", label)
                if match:
                    entries.append((page, *match.groups(), "section"))
    missing = set(range(1, count + 1)) - chapters
    if missing:
        raise ValueError(f"Review printed contents on pp. {start}–{end}. Chapters missing: {sorted(missing)}")
    return sorted(entries, key=lambda row: row[0])


def paper_labels(page):
    for block in page.get_text("dict", flags=0)["blocks"]:
        parts = []
        for line in block.get("lines", []):
            span = line["spans"][0]
            text = tidy("".join(piece["text"] for piece in line["spans"]))
            if not text:
                continue
            if parts and abs(span["origin"][1]-top)>2:
                if (abs(span["size"]-size)>1 or span["flags"] & 18 != flags & 18 or
                        re.match(r"^(?:\d{1,2}|[A-Z])(?:\.\d+)*\.?(?:\s+|$)", text)):
                    yield tidy(" ".join(parts)), size, flags
                    parts = []
            if not parts:
                size, flags, top = span["size"], span["flags"], span["origin"][1]
            parts.append(text)
        if parts:
            yield tidy(" ".join(parts)), size, flags


# Transcribed from the printed headings where the text layer splits a block or loses a ligature.
PRINTED_HEADINGS = {
    (3111, "C"): "Expert Specialization Patterns of the 16B Aux-Loss-Based and Aux-Loss-Free Models",
    (5378, "3.2"): "Query & Document Encoders",
    (5381, "4.2"): "Quality–Cost Tradeoff: Top-k Re-ranking",
    (5383, "4.5"): "Indexing Throughput & Footprint",
}


def paper_sections(document, first, last, db):
    entries = [(first, "", "Research question and contribution", "paper")]
    if first == 2155:
        for page, body in db.execute("SELECT page,text FROM pages WHERE unit=? ORDER BY page", (first,)):
            lines = body.splitlines()
            for index, raw in enumerate(lines):
                if raw.strip().lower() == "references":
                    entries.append((page, "", "References", "support"))
                    return entries
                match = re.match(r"^([IVX]+|[A-Z])\.\s+([A-Z].+)", raw)
                if match:
                    number, title = match.groups()
                    if len(number)>1 and index+1 < len(lines) and lines[index+1].isupper():
                        title += " " + lines[index+1]
                    entries.append((page, number, title, "section" if title.isupper() else "subsection"))
        return entries
    headings = {}
    references = []
    for page in range(first, last + 1):
        for label, size, flags in paper_labels(document[page-1]):
            label = re.sub(r"(?<=[a-z])-\s+(?=[a-z])", "", label)
            if size < 8.5 or not label or len(label)>155:
                continue
            if first == 6839:
                if page>first and size>=12 and len(label)>4:
                    entries.append((page, "", label, "section" if size>=16 else "subsection"))
                continue
            capitals = sum(char.isupper() for char in label) >= max(3, sum(char.isalpha() for char in label)*.85)
            if not (flags & 16 or capitals or (flags & 2 and size>=8.8)):
                continue
            if re.fullmatch(r"(?:\d+\.?\s+)?(?:references|bibliography)", label, re.I):
                references.append((page, "", "References", "support"))
                continue
            match = re.match(r"^(?:Appendix )?(\d{1,2}|[A-Z])((?:\.\d{1,2}){0,3})[.:]?\s+(\w.{1,})$", label)
            if not match:
                continue
            prefix, tail, title = match.groups()
            key = prefix + tail
            if flags & 2 and not flags & 16 and tail:
                title = title.partition(". ")[0]
            if prefix.isdigit() and tail and title[0].isdigit():
                continue
            if (len(title.split())>21 or title.endswith((",", ";")) or re.search(
                    r"\.{3}|\s+\.\s*\.|\d+\.\d+.*\d+\.\d+|https?:|\. [A-Z][a-z]+ [a-z]+", title)):
                continue
            if not any(char.isalpha() for char in title) or (prefix.isalpha() and not (flags & 16 or capitals)):
                continue
            if prefix.isalpha() and not tail and title[0].islower():
                continue
            priority = (not re.search(r" \d+$", title), round(size, 1), bool(flags & 16))
            if key not in headings or priority>headings[key][0]:
                headings[key] = (priority, page, title)
    def order(item):
        number, (_, page, _) = item
        head, *tail = number.split(".")
        main = int(head) if head.isdigit() else 100 + ord(head)-ord("A")
        return page, (main, *map(int, tail))
    last_number = (0,)
    for item in sorted(headings.items(), key=order):
        number, (_, page, title) = item
        _, parts = order(item)
        main = parts[0]
        if parts<=last_number or (main>last_number[0]+2 and main!=100):
            continue
        if main>=100 and last_number[0]<3:
            continue
        entries.append((page, number, PRINTED_HEADINGS.get((page, number), title),
                        "subsection" if len(parts)>1 else "section"))
        last_number = parts
    if references:
        entries.append(references[0])
    return sorted(entries, key=lambda row:row[0])


def add_source_lessons(db, first, last, phase, kind, title, sections):
    anchors = defaultdict(list)
    for page, number, section, layer in sections:
        cursor = db.execute("INSERT OR IGNORE INTO sections(unit,page,number,title,layer) VALUES(?,?,?,?,?)",
                            (first, page, number, section, layer))
        if cursor.rowcount:
            anchors[page].append((cursor.lastrowid, section, layer))
    texts = dict(db.execute("SELECT page,text FROM pages WHERE unit=?", (first,)))
    anchors.setdefault(first, [])
    starts = sorted(anchors)
    lesson_rows = []
    for index, page in enumerate(starts):
        stop = starts[index + 1] - 1 if index + 1 < len(starts) else last
        entries = [row for row in anchors[page] if row[2] != "source-gap"]
        if not entries and anchors[page] and lesson_rows:
            lesson_rows[-1][1] = stop
            continue
        if not entries:
            entries = [(None, "Opening pages", "opening")]
        for order, (section_id, label, layer) in enumerate(entries):
            end = stop if order == len(entries) - 1 else page
            span = end-page+1 if layer == "support" and label in ("Index", "References", "Bibliography") else 5
            chunks = range(page, end + 1, span)
            for chunk in chunks:
                chunk_end = min(chunk + span-1, end)
                if not any(texts[num].strip() for num in range(chunk, chunk_end + 1)) and lesson_rows:
                    lesson_rows[-1][1] = chunk_end
                    continue
                unit_title = title if layer in ("opening", "paper") else label
                if chunk > page:
                    unit_title += f" · Part {(chunk - page) // 5 + 1}"
                focus = next((num for num in range(chunk, chunk_end + 1) if len(texts[num].strip()) > 100), chunk)
                lesson_rows.append([chunk, chunk_end, focus, unit_title, section_id])
    page_counts = defaultdict(int)
    for start, end, focus, label, section_id in lesson_rows:
        page_counts[start] += 1
        identifier = f"read-{start}-{page_counts[start]}"
        minutes = min(45, 8 + 5 * (end - start + 1))
        db.execute("""INSERT INTO lessons(id,phase,unit,first,last,focus,title,kind,minutes,exercise,section)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                   (identifier, phase, first, start, end, focus, label, kind, minutes, "source", section_id))


def build_lessons(document, db):
    db.executescript(SCHEMA)
    for phase, start, end in db.execute("SELECT phase,first,last FROM phases ORDER BY phase").fetchall():
        units = db.execute("SELECT first,last,kind,title FROM units WHERE phase=? ORDER BY first", (phase,)).fetchall()
        for first, last, kind, title in units:
            if first in MODULES:
                for key, page, stop, name, minutes, activity in MODULES[first]:
                    if not first <= page <= stop <= last:
                        raise ValueError(f"Invalid source mapping for {name}")
                    section = db.execute("INSERT INTO sections(unit,page,number,title,layer) VALUES (?,?,?,?,?)",
                                         (first, page, key, name, "module")).lastrowid
                    db.execute("""INSERT INTO lessons(id,phase,unit,first,last,focus,title,kind,minutes,exercise,section)
                                  VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                               (key, phase, first, page, stop, page, name, activity, minutes, key, section))
            elif kind == "Book":
                add_source_lessons(db, first, last, phase, kind, title, book_sections(document, first, last))
            elif kind == "Paper":
                add_source_lessons(db, first, last, phase, kind, title, paper_sections(document, first, last, db))
            else:
                raise ValueError(f"Missing exercises for {title}")
        db.execute("""INSERT INTO lessons(id,phase,unit,first,last,focus,title,kind,minutes,exercise)
                      VALUES(?,?,?,?,?,?,?,?,?,?)""",
                   (f"boss-{phase}", phase, units[-1][0], start, end, start, f"Phase {phase} challenge", "Boss", 15, "boss"))
    covered = set()
    previous = 0
    for first, last in db.execute("SELECT first,last FROM lessons WHERE kind != 'Boss' ORDER BY position"):
        if first < previous or first > last:
            raise ValueError(f"Lesson out of order at {first}")
        covered.update(range(first, last + 1))
        previous = first
    missing = set(range(1, PAGE_COUNT + 1)) - covered
    if missing:
        raise ValueError(f"Missing pages: {sorted(missing)[:20]}")
    if db.execute("SELECT count(*) FROM sections WHERE layer IN ('chapter','source-gap')").fetchone()[0] != 218:
        raise ValueError("The course must include 218 numbered chapters.")
    unmapped = db.execute("""SELECT s.page,s.title FROM sections s LEFT JOIN lessons l ON s.id=l.section
                            WHERE s.layer!='source-gap' AND l.id IS NULL""").fetchall()
    if unmapped:
        raise ValueError(f"Sections without practice: {unmapped[:8]}")
    print("Pages assigned", len(covered), "sections", db.execute("SELECT count(*) FROM sections").fetchone()[0])
