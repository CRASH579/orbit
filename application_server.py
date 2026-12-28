"""Serve Orbit, the private study guide and the reviewed application sender on localhost."""

import argparse
from contextlib import closing, contextmanager
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import threading
from urllib.parse import urlsplit, parse_qs

import assist
import candidate
import catalog
import employers
import gmail_draft
import jobs
import openings
import people
from mailer import Mailer, check_attachment, send_batch
import study


ROOT = Path(__file__).resolve().parent
STATE_DIR = Path.home() / ".local/share/interview-dashboard"
GUIDE = ROOT / "AI_Master_Combined_Sequential_Guide.pdf"
MODULES = ROOT / "node_modules"
STATIC = {
    "/" + name: ROOT / name for name in (
        "index.html", "styles.css", "app.js", "learn.js", "jobs.js", "ui.js", "python-worker.js",
        "assist.js", "assist.css", "selection.js", "openings.js", "settings.js", "people.js",
        "assets/ship.png", "assets/planets.png", "assets/orbit.png"
    )
}
STATIC["/"] = STATIC["/index.html"]
for family in ("dm-sans", "space-grotesk"):
    STATIC[f"/assets/{family}.woff2"] = MODULES / f"@fontsource-variable/{family}/files/{family}-latin-wght-normal.woff2"
for filename in ("style.css", "Phosphor.woff2"):
    STATIC[f"/icons/{filename}"] = MODULES / "@phosphor-icons/web/src/regular" / filename
for filename in ("pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "pyodide-lock.json", "python_stdlib.zip"):
    STATIC[f"/python/{filename}"] = MODULES / "pyodide" / filename
for wheel in (ROOT / "assets").glob("numpy-*.whl"):
    STATIC["/python/" + wheel.name] = wheel


class Pages:
    def __init__(self, path):
        import pymupdf
        self.path = path
        self.document = pymupdf.open(path)
        self.lock = threading.Lock()

    @lru_cache(maxsize=14)
    def render(self, number, width):
        import pymupdf
        if not 1 <= number <= len(self.document) or width not in (800, 1400, 2000, 2800):
            raise ValueError("Choose a supported page and zoom level.")
        with self.lock:
            page = self.document[number - 1]
            scale = min(width / page.rect.width, 4200 / page.rect.height)
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
            return pixmap.tobytes("png")

    @lru_cache(maxsize=6)
    def crop(self, number, box):
        import pymupdf
        if not 1 <= number <= len(self.document):
            raise ValueError("Choose a page in the guide.")
        with self.lock:
            page = self.document[number - 1]
            w, h = page.rect.width, page.rect.height
            x0, y0, x1, y1 = assist.box_values(list(box))
            rect = pymupdf.Rect(x0*w,y0*h,x1*w,y1*h)
            if min(rect.width,rect.height) < 1:
                raise ValueError("Select a larger area.")
            scale = min(5, 1500 / max(rect.width,rect.height))
            return page.get_pixmap(clip=rect, matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")

    @lru_cache(maxsize=12)
    def words(self, number, method):
        import pymupdf
        from guide_index import normalize
        result = []
        def word(x,y,right,bottom,value):
            if value.strip() and 0 <= x < right <= w+1 and 0 <= y < bottom <= h+1:
                result.append([round(x/w,6),round(y/h,6),round((right-x)/w,6),round((bottom-y)/h,6),normalize(value)])
        with self.lock:
            page = self.document[number-1]
            if method != "ocr":
                w,h = page.rect.width,page.rect.height
                for x,y,right,bottom,value,*_ in page.get_text("words"):
                    word(*(pymupdf.Rect(x,y,right,bottom)*page.rotation_matrix),value)
                return result
            pix = page.get_pixmap(dpi=235,colorspace=pymupdf.csGRAY)
            w,h = pix.width,pix.height
            image = pix.tobytes("png")
        # OCR pages have a missing or corrupt text layer. TSV keeps coordinates for native selection.
        tesseract = assist.executable("tesseract")
        if tesseract:
            try:
                output = subprocess.run([tesseract,"stdin","stdout","-l","eng","tsv"], input=image,
                                        capture_output=True,timeout=25,check=True)
                for line in output.stdout.decode("utf-8","replace").splitlines():
                    fields = line.split("\t",11)
                    if len(fields) == 12 and fields[0] == "5":
                        x,y,width,height = map(int, fields[6:10])
                        word(x,y,x+width,y+height,fields[11])
            except (OSError,subprocess.SubprocessError):
                return []
        return result


def guide_ready(index):
    return bool(index and index.is_file() and GUIDE.is_file() and GUIDE.stat().st_size > 1024)


class Storage:
    def __init__(self, folder, index, tracker=jobs.TRACKER):
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = folder / "orbit.sqlite3"
        self.index = index if guide_ready(index) else None
        self.edition = ""
        self.tracker = tracker
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(study.STUDY_TABLES + jobs.JOB_TABLES + assist.TABLES + openings.TABLES)
            catalog.install(db)
            jobs.reconcile(db, tracker)
            if not self.index:
                return
            facts = dict(db.execute("SELECT key,value FROM guide.facts"))
            if (str(GUIDE.stat().st_size) != facts["source_bytes"]
                    or str(GUIDE.stat().st_mtime_ns) != facts["source_mtime"]):
                from guide_index import fingerprint
                if fingerprint(GUIDE) != facts["sha256"]:
                    raise ValueError("The source changed. Rebuild the course index before opening this edition.")
            self.edition = facts["sha256"]

    def receipt(self, job, day, name):
        if not (re.fullmatch(r"[a-f0-9]{24}",job) and re.fullmatch(r"\d{4}-\d\d-\d\d",day)
                and re.fullmatch(r"[a-z0-9-]{1,128}\.png",name)):
            return
        with self.connect() as db:
            if not db.execute("""SELECT 1 FROM job_receipts WHERE job=? AND day=?
                                  AND channel='Portal' AND reference=?""",(job,day,name)).fetchone():
                return
        root = self.path.parent.resolve()
        path = root / "receipts" / day / name
        if path.resolve()!=path or not path.is_file() or path.stat().st_size > 10_000_000:
            return
        image = path.read_bytes()
        if image.startswith(b"\x89PNG\r\n\x1a\n"):
            return image

    @contextmanager
    def connect(self, write=False):
        with closing(sqlite3.connect(self.path, uri=True, timeout=25)) as db:
            db.row_factory = sqlite3.Row
            if self.index:
                db.execute("ATTACH DATABASE ? AS guide", (self.index.resolve().as_uri() + "?mode=ro&immutable=1",))
            with db:
                if write:
                    db.execute("BEGIN IMMEDIATE")
                yield db


def summary(db):
    data = study.dashboard(db)
    pipeline = jobs.pipeline(db)
    queue = pipeline["actions"]
    next_job = None
    if queue:
        job = next(row for row in pipeline["jobs"] if row["id"] == queue[0]["job"])
        next_job = dict(company=job["company"], title=job["title"], id=job["id"], label=queue[0]["label"])
    data["jobs"] = dict(counts=pipeline["counts"], targets=pipeline["targets"], campaign=pipeline["campaign"],
                        next=next_job, total=len(pipeline["jobs"]))
    return data


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        if args and len(args) >= 2 and str(args[1]).startswith(("4", "5")):
            super().log_message(format, *args)

    def headers_for(self, code, content_type, length, cache="no-store"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        if content_type.startswith("text/html"):
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'")
        if urlsplit(self.path).path == "/python-worker.js":
            runtime = "http://" + self.headers["Host"] + "/python/"
            self.send_header("Content-Security-Policy", f"default-src 'none'; script-src {runtime} 'unsafe-eval' 'wasm-unsafe-eval'; connect-src {runtime}")
        self.end_headers()

    def reply(self, code, body, content_type, cache="no-store"):
        self.headers_for(code, content_type, len(body), cache)
        if self.command != "HEAD":
            self.wfile.write(body)

    def json_reply(self, code, payload):
        self.reply(code, json.dumps(payload, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def allowed_host(self):
        port = self.server.server_port
        return self.headers.get("Host") in {f"localhost:{port}", f"127.0.0.1:{port}"}

    def source_pdf(self):
        total = GUIDE.stat().st_size
        range_header = self.headers.get("Range", "")
        start, end = 0, total - 1
        if range_header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
            if not match or not any(match.groups()):
                self.send_error(416)
                return
            if match[1]:
                start = int(match[1])
                if match[2]:
                    end = min(end, int(match[2]))
            else:
                start = max(0, total - int(match[2]))
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{total}")
                self.end_headers()
                return
        self.send_response(206 if range_header else 200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Disposition", f'inline; filename="{GUIDE.name}"')
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "private, no-cache")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Length", str(end - start + 1))
        if range_header:
            self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
        self.end_headers()
        if self.command == "HEAD":
            return
        with GUIDE.open("rb") as source:
            source.seek(start)
            remaining = end - start + 1
            while remaining:
                chunk = source.read(min(remaining, 256 * 1024))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def api_get(self, path, params):
        if path == "/api/settings":
            storage = self.server.storage
            with storage.connect() as db:
                settings = jobs.preferences(db)
                previous = db.execute("SELECT 1 FROM imports WHERE source='Tracker'").fetchone()
            return dict(settings=settings, providers=assist.providers(), study=bool(storage.edition),
                        tracker="ready" if storage.tracker.is_file() else "missing" if previous else "new",
                        gmail=bool(self.server.gmail.setup()), mail=self.server.mailer.ready)
        if path == "/api/employers":
            with self.server.storage.connect() as db:
                result = employers.search(db,params.get("q",""),openings.sources(db))
                if "q" not in params:
                    result["feeds"] = openings.feed_status(db)
                return result
        if path == "/api/people":
            storage = self.server.storage
            skills = candidate.skills(storage)
            with storage.connect(write=True) as db:
                warning = jobs.reconcile(db,storage.tracker)
            with storage.connect() as db:
                result = people.find(db,skills)
                result["warning"] = warning
                return result
        if path == "/api/openings":
            skills = candidate.skills(self.server.storage)
            with self.server.storage.connect() as db:
                return openings.available(db,params.get("scope"),skills,params.get("source"))
        if path == "/api/assist":
            thread = params.get("thread")
            with self.server.storage.connect() as db:
                if thread:
                    return {"turns":assist.messages(db,thread)}
                history = assist.conversations(db)
                preferred = jobs.preferences(db)["provider"]
            return {"providers":assist.providers(), "threads":history, "preferred":preferred}
        if path == "/api/words":
            page = int(params.get("page",0))
            with self.server.storage.connect() as db:
                study.valid_page(db,page)
                method = db.execute("SELECT method FROM pages WHERE page=?",(page,)).fetchone()[0]
            return {"words":self.server.pages.words(page,method)}
        if path == "/api/applications/setup":
            mailer = self.server.mailer
            return dict(ready=mailer.ready, gmail=self.server.gmail.setup(), sender=mailer.sender if mailer.ready else "",
                        resume=mailer.resume.name if mailer.ready else "")
        storage = self.server.storage
        with storage.connect(write=path in ("/api/home", "/api/jobs")) as db:
            if path in ("/api/home", "/api/jobs"):
                warning = jobs.reconcile(db, storage.tracker)
                if path=="/api/jobs" and "card" in params:
                    job = jobs.card(db,params["card"])
                    fields = ("id","url","purpose","version","blocked","payHold","pause","owner","pending","stage")
                    return dict(warning=warning,**{key:job[key] for key in fields})
                if path == "/api/home" and not storage.edition:
                    return dict(edition="", warning=warning)
                result = summary(db) if path == "/api/home" else jobs.pipeline(db, params.get("day"))
                if path=="/api/jobs":
                    forms = openings.saved_forms(db)
                    for job in result["jobs"]:
                        job["form"] = job["posting"] in forms and not job["discovery"] and not job["pause"]
                result.update(warning=warning, edition=storage.edition)
                return result
            if path == "/api/lesson":
                return study.lesson_info(db, params.get("id"))
            if path == "/api/lessons":
                return study.listing(db, int(params.get("unit", 0)), int(params.get("phase", 0)))
            if path == "/api/page":
                return study.page_info(db, int(params.get("page", 0)))
            if path == "/api/library":
                return study.library(db)
            if path == "/api/search":
                return study.search(db, params.get("q"), int(params.get("offset", 0)), params.get("units"))
        return None

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self.allowed_host():
            self.send_error(403)
            return
        request = urlsplit(self.path)
        path = request.path
        params = {key: values[0] for key, values in parse_qs(request.query).items()}
        try:
            if not self.server.pages and path in ("/guide.pdf", "/api/words", "/api/lesson", "/api/lessons",
                    "/api/page", "/api/library", "/api/search", "/api/clip", "/api/render"):
                return self.json_reply(404, {"error":"The study guide is not installed."})
            if path in STATIC and STATIC[path].is_file():
                file = STATIC[path]
                content_type = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
                if content_type.startswith("text/"):
                    content_type += "; charset=utf-8"
                cache = "private, max-age=86400" if file.suffix in (".woff2", ".png", ".wasm", ".whl", ".zip") else "no-cache"
                self.reply(200, file.read_bytes(), content_type, cache)
            elif path == "/guide.pdf":
                self.source_pdf()
            elif path == "/api/receipt":
                proof = self.server.storage.receipt(*(params.get(k,"") for k in ("job","day","file")))
                if proof:
                    self.reply(200, proof, "image/png")
                else:
                    self.send_error(404)
            elif path == "/api/clip":
                box = assist.box_values([float(v) for v in params.get("box","").split(",")])
                image = self.server.pages.crop(int(params.get("page",0)),tuple(box))
                self.reply(200,image,"image/png")
            elif path == "/api/render":
                image = self.server.pages.render(int(params.get("page", 0)), int(params.get("width", 1400)))
                self.reply(200, image, "image/png", "private, max-age=3600")
            elif path.startswith("/api/"):
                result = self.api_get(path, params)
                if result is None:
                    self.send_error(404)
                else:
                    self.json_reply(200, result)
            else:
                self.send_error(404)
        except (ValueError, TypeError) as error:
            self.json_reply(400, {"error": str(error)})
        except (BrokenPipeError, ConnectionResetError):
            return
        except (sqlite3.Error, OSError) as error:
            self.log_error("Storage error: %s", error)
            self.json_reply(500, {"error": "Could not read the local library. Please reopen the app."})

    def send_applications(self, data):
        with self.server.send_lock:
            with self.server.storage.connect(write=True) as db:
                if jobs.reconcile(db, self.server.storage.tracker):
                    raise ValueError("Restore the application tracker before sending.")
                drafts = jobs.prepare_batch(db, data)
                mailer = self.server.mailer
                attachment = mailer.prepare()
                check_attachment(self.server.storage.tracker,mailer.resume,attachment)
                results = send_batch(self.server.ledger, lambda draft: mailer.deliver(draft, attachment),
                                     drafts, data["limit"])
                jobs.record_results(db, drafts, results)
                return {"results": results}

    def do_POST(self):
        if not self.allowed_host() or self.headers.get("Origin") != "http://" + self.headers["Host"]:
            self.json_reply(403, {"error": "Open the local dashboard to make changes."})
            return
        if self.headers.get_content_type() != "application/json":
            self.json_reply(415, {"error": "This endpoint accepts only JSON requests."})
            return
        path = urlsplit(self.path).path
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 5_500_000:
                raise ValueError("The request was too large or empty.")
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError("Check the submitted fields.")
            if not self.server.pages and (path == "/api/study" or path == "/api/assist" and payload.get("page") is not None):
                raise ValueError("Install the study guide to use pages.")
            if path == "/api/applications/send":
                result = self.send_applications(payload)
            elif path == "/api/applications/gmail":
                with self.server.send_lock:
                    result = self.server.gmail.prepare(self.server.storage,payload)
            elif path == "/api/assist":
                result = self.server.assistant.handle(self.server.storage, self.server.pages, payload)
            elif path == "/api/employers":
                with self.server.refresh_lock:
                    result = openings.change_boards(self.server.storage,payload)
            elif path == "/api/openings" and payload.get("action") == "requirements":
                with self.server.refresh_lock:
                    result = openings.requirements(self.server.storage,payload.get("posting"))
            elif path == "/api/openings" and payload.get("action") == "questions":
                with self.server.refresh_lock:
                    result = openings.check_form(self.server.storage,payload.get("posting"))
                candidate.mark_contacts(self.server.storage,result["fields"])
            elif path == "/api/openings" and payload.get("action") == "refresh":
                # Check freshness inside the lock, including when a form check finishes first.
                with self.server.refresh_lock:
                    with self.server.storage.connect(write=True) as db:
                        jobs.reconcile(db,self.server.storage.tracker)
                    openings.refresh(self.server.storage)
                skills = candidate.skills(self.server.storage)
                with self.server.storage.connect() as db:
                    result = openings.available(db,payload.get("scope"),skills,"live")
            else:
                with self.server.storage.connect(write=True) as db:
                    if path == "/api/people":
                        if payload.get("action")=="save":
                            result = people.save(db,payload)
                        elif payload.get("action")=="draft":
                            if jobs.reconcile(db,self.server.storage.tracker):
                                raise ValueError("Restore the private tracker before preparing a message.")
                            result = people.start_draft(db,payload)
                        else:
                            raise ValueError("Choose a hiring source action.")
                    elif path == "/api/settings":
                        if payload.get("startTracker") is True:
                            tracker = self.server.storage.tracker
                            if db.execute("SELECT 1 FROM imports WHERE source='Tracker'").fetchone() or tracker.exists():
                                raise ValueError("Restore the original tracker before outreach.")
                        result = jobs.save_preferences(db,payload)
                        if payload.get("startTracker") is True:
                            tracker.touch(mode=0o600,exist_ok=False)
                            jobs.reconcile(db,tracker)
                    elif path == "/api/study":
                        result = study.save_study(db, payload)
                    elif path == "/api/openings" and payload.get("action") in ("shortlist","reserve"):
                        warning = jobs.reconcile(db, self.server.storage.tracker)
                        result = openings.shortlist(db,payload.get("posting"),payload["action"]=="reserve",
                                                    saved=payload.get("source")=="saved")
                        if payload["action"]=="reserve":
                            if warning:
                                raise ValueError("Restore the private tracker before reserving a form.")
                            result = jobs.save_job(db,dict(action="reserve",id=result["id"],
                                                   version=result["version"],owner=payload.get("owner")))
                    elif path == "/api/jobs":
                        warning = jobs.reconcile(db, self.server.storage.tracker)
                        if warning and payload.get("action") in ("reserve","intent"):
                            raise ValueError("Restore the private tracker before working on a form.")
                        result = jobs.save_job(db, payload)
                    elif path == "/api/migrate":
                        jobs.import_saved(db, payload, "Previous browser")
                        result = {"imported": True}
                    else:
                        self.send_error(404)
                        return
            self.json_reply(200, result)
        except (ValueError, TypeError, KeyError) as error:
            self.json_reply(400, {"error": str(error)})
        except (BrokenPipeError, ConnectionResetError):
            return
        except (OSError, sqlite3.Error) as error:
            self.log_error("Save error: %s", error)
            self.json_reply(500, {"error": "Save interrupted. Reopen the dashboard to check the stored result."})


def make_server(port, folder=STATE_DIR, index=STATE_DIR / "guide.sqlite3", tracker=jobs.TRACKER, mailer=None):
    storage = Storage(folder, index, tracker)
    pages = Pages(GUIDE) if storage.index else None
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.storage = storage
    server.assistant = assist.Assistant()
    server.pages = pages
    server.mailer = mailer or Mailer()
    server.gmail = gmail_draft.Composer(folder)
    server.ledger = folder / "applications.sqlite3"
    server.send_lock = threading.Lock()
    server.refresh_lock = threading.Lock()
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", type=Path, default=STATE_DIR)
    args = parser.parse_args()
    with make_server(args.port, args.data_dir) as server:
        print(f"Orbit at http://127.0.0.1:{server.server_port}/", flush=True)
        if not server.pages:
            print("Jobs ready. To add your own copy of the optional guide, run ./setup.sh /path/to/guide.pdf.", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    local_python = ROOT / ".venv/bin/python"
    if local_python.is_file() and sys.prefix != str(ROOT / ".venv"):
        os.execv(str(local_python), [str(local_python), "-B", str(Path(__file__).resolve()), *sys.argv[1:]])
    main()
