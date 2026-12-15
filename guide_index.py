"""Build the local, searchable edition of the combined study guide."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import unicodedata

import pymupdf

ROOT = Path(__file__).resolve().parent
GUIDE = ROOT / "AI_Master_Combined_Sequential_Guide.pdf"
DATA = Path.home() / ".local" / "share" / "interview-dashboard"
INDEX = DATA / "guide.sqlite3"
PAGE_COUNT = 10402
NEW_INDEX = DATA / "guide-building.sqlite3"
SOURCE_TABLES = """
    CREATE TABLE facts(key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE phases(phase INTEGER PRIMARY KEY, title TEXT, first INTEGER, last INTEGER);
    CREATE TABLE units(first INTEGER PRIMARY KEY, last INTEGER, phase INTEGER, kind TEXT, title TEXT);
    CREATE TABLE pages(page INTEGER PRIMARY KEY, unit INTEGER, text TEXT, method TEXT, width REAL, height REAL);
    CREATE INDEX pages_unit ON pages(unit);
    CREATE TABLE links(page INTEGER, label TEXT, url TEXT, PRIMARY KEY(page,url));
    CREATE VIRTUAL TABLE fulltext USING fts5(text, content='pages', content_rowid='page',
        tokenize='unicode61 remove_diacritics 2');
"""


def normalize(text):
    # In this edition ↵ after a Latin letter represents the ff ligature. In formulas it can be a symbol.
    text = re.sub(r"(?<=[A-Za-z])↵", "ff", text)
    text = re.sub(r"(?:¨| \u0308)([aeiouyAEIOUY])", r"\1" + "\u0308", text)
    return unicodedata.normalize("NFKC", text).replace("\u00ad", "").replace("\x00", "")


def tidy(text):
    return " ".join(normalize(text).split())


def fingerprint(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def outline(document):
    phase = -1
    phases, units = [], []
    for level, label, first in document.get_toc():
        prefix, _, title = label.partition(" · ")
        if level == 1:
            phase = int(prefix.split()[1])
            phases.append((phase, title, first))
        elif level == 2:
            kind = prefix if prefix in ("Book", "Paper") else "Module"
            units.append((first, phase, kind, title or label))
    if len(document) != PAGE_COUNT or len(phases) != 11 or len(units) != 134:
        raise ValueError("The guide's edition or outline differs from this course. Check the source PDF.")
    if [row[0] for row in phases] != list(range(11)) or units[0][0] != 1:
        raise ValueError("Unexpected phase order in the PDF outline.")
    for index, (number, title, first) in enumerate(phases):
        last = phases[index + 1][2] - 1 if index + 1 < len(phases) else len(document)
        phases[index] = (number, title, first, last)
    for index, (first, number, kind, title) in enumerate(units):
        last = units[index + 1][0] - 1 if index + 1 < len(units) else len(document)
        if not phases[number][2] <= first <= last <= phases[number][3]:
            raise ValueError(f"Broken outline range for {title}")
        units[index] = (first, last, number, kind, title)
    return phases, units


def ocr(image):
    operation = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "eng"],
        input=image, capture_output=True, timeout=120, check=True
    )
    return normalize(operation.stdout.decode("utf-8", "replace"))


def bad_text(text):
    count = sum(char == "\ufffd" or (ord(char) < 32 and not char.isspace()) for char in text)
    return count > 30 and count > len(text) * .01


def index_links(db, page, number):
    for link in page.get_links():
        url = link.get("uri", "")
        if not url.startswith(("https://", "http://")):
            continue
        rect = link["from"]
        label = tidy(page.get_textbox(rect + (-2, -3, 2, 3)))
        db.execute("INSERT OR IGNORE INTO links VALUES (?,?,?)", (number, label, url))


def extract(document, db):
    phases, units = outline(document)
    db.executescript(SOURCE_TABLES)
    db.executemany("INSERT INTO facts VALUES (?,?)", [
        ("sha256", fingerprint(GUIDE)), ("source_bytes", str(GUIDE.stat().st_size)),
        ("source_mtime", str(GUIDE.stat().st_mtime_ns))
    ])
    db.executemany("INSERT INTO phases VALUES (?,?,?,?)", phases)
    db.executemany("INSERT INTO units VALUES (?,?,?,?,?)", units)
    pending = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for first, last, phase, kind, title in units:
            for number in range(first, last + 1):
                page = document[number - 1]
                text = normalize(page.get_text())
                method = "text" if text.strip() else "blank"
                if bad_text(text) or (not text.strip() and page.get_images()) or 2155 <= number <= 2200:
                    if not shutil.which("tesseract"):
                        raise RuntimeError("Install Tesseract with English data to index scanned pages.")
                    pixels = page.get_pixmap(dpi=320 if not text.strip() else 235, colorspace=pymupdf.csGRAY)
                    pending[number] = pool.submit(ocr, pixels.tobytes("png"))
                if kind == "Module":
                    index_links(db, page, number)
                db.execute("INSERT INTO pages VALUES (?,?,?,?,?,?)",
                           (number, first, text, method, page.rect.width, page.rect.height))
                if number % 500 == 0:
                    print(f"Indexed {number:,} pages", flush=True)
                    db.commit()
                for finished in list(pending):
                    if pending[finished].done() or len(pending) >= 10 or number == len(document):
                        recognized = pending.pop(finished).result()
                        if recognized.strip():
                            db.execute("UPDATE pages SET text=?, method='ocr' WHERE page=?", (recognized, finished))
    db.execute("INSERT INTO fulltext(fulltext) VALUES('rebuild')")
    db.commit()
    print("Text sources", dict(db.execute("SELECT method,count(*) FROM pages GROUP BY method")), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract-only", action="store_true")
    parser.add_argument("--reuse", action="store_true", help="Rebuild lessons using the existing page index.")
    args = parser.parse_args()
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not args.reuse:
        if NEW_INDEX.exists():
            NEW_INDEX.unlink()
        with closing(sqlite3.connect(NEW_INDEX)) as db, pymupdf.open(GUIDE) as document:
            extract(document, db)
    if args.extract_only:
        return
    from curriculum import build_lessons
    if not NEW_INDEX.exists() and args.reuse:
        shutil.copyfile(INDEX, NEW_INDEX)
    with closing(sqlite3.connect(NEW_INDEX)) as db, pymupdf.open(GUIDE) as document:
        if fingerprint(GUIDE) != db.execute("SELECT value FROM facts WHERE key='sha256'").fetchone()[0]:
            raise ValueError("The PDF changed. Rebuild the entire index.")
        build_lessons(document, db)
        db.commit()
        print("Lessons by phase", dict(db.execute("SELECT phase,count(*) FROM lessons GROUP BY phase")))
        print("Content", Counter(row[0] for row in db.execute("SELECT kind FROM units")))
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("The course index failed its integrity check.")
    NEW_INDEX.replace(INDEX)


if __name__ == "__main__":
    main()
