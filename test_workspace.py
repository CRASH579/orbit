"""Portable job search and private setup on a fresh checkout."""

from contextlib import closing
from datetime import timedelta
import fcntl
from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import pymupdf

import application_server as server
import candidate
import catalog
import jobs
import openings
import portal
from study import now, today
from test_orbit import memory

ROLE = "https://job-boards.greenhouse.io/zscaler/jobs/5267221007"


class PublicListings(unittest.TestCase):
    def setUp(self):
        self.db = memory()
        self.addCleanup(self.db.close)
        self.db.executescript(openings.TABLES)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"listings.tsv"
        self.db.execute("INSERT INTO feeds VALUES('zscaler',?,1,1)", (now(),))
        self.db.execute("INSERT INTO openings VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (ROLE,"zscaler","Zscaler","Software Engineer II","Bengaluru",ROLE+"?utm_source=mail",
                         today().isoformat(),"4 years of experience","Build Python services. private@example.org",16,18))

    def test_export_is_public_only_and_preserves_older_listings(self):
        db = self.db
        jobs.ensure_job(db,"Stripe","Payments","Delhi","https://stripe.com/jobs/listing/1234",
                        note="private note",contact="example@example.org")
        jobs.save_preferences(db,dict(jobs.preferences(db),skills=["UniqueSkill"]))
        self.assertEqual(catalog.export(db,self.path),1)
        raw = self.path.read_text()
        self.assertIn(ROLE,raw)
        self.assertNotRegex(raw,"Stripe|Payments|private|@|UniqueSkill|4 years|utm_source")
        db.execute("UPDATE openings SET title='Software Engineer III',url=?", (ROLE,))
        self.assertEqual(catalog.export(db,self.path),1)
        db.execute("DELETE FROM openings")
        self.assertEqual(catalog.export(db,self.path),1)
        catalog.install(db,self.path)
        catalog.install(db,self.path)
        self.assertEqual(db.execute("SELECT title FROM catalog").fetchall()[0][0],"Software Engineer III")
        self.assertEqual(openings.available(db)["openings"],[])
        db.execute("DELETE FROM feeds")
        feed = openings.available(db)
        self.assertEqual(feed["source"],"saved")
        role, = feed["openings"]
        self.assertTrue(role["saved"])
        self.assertEqual((role["minimum"],role["max_pay"],role["stretch"]),(4,18,True))
        self.assertFalse(role["priority"] or role["form"] or role["needsDetails"])
        with patch("portal.orbit",side_effect=[feed,jobs.pipeline(db)]), patch("builtins.print") as output:
            portal.queue(False,10)
            self.assertIn("--refresh",str(output.call_args_list))
            self.assertNotIn(ROLE,str(output.call_args_list))
        with self.assertRaises(ValueError):
            openings.shortlist(db,ROLE,reserve=True,saved=True)
        self.assertIn("Last listed",openings.shortlist(db,ROLE,saved=True)["note"])
        self.assertEqual(openings.available(db,source="saved")["openings"],[])
        with self.assertRaises(ValueError):
            openings.shortlist(db,ROLE,saved=True)

    def test_reject_sensitive_links_or_formula_cells_before_replacing_file(self):
        catalog.export(self.db,self.path)
        original = self.path.read_bytes()
        for url in (ROLE+"?token=secret",ROLE+"#contact",ROLE+"/confirmation",ROLE+"?board=private",
                    "https://user@example.org/jobs/112233", "https://localhost/jobs/1"):
            with self.subTest(url=url),self.assertRaises(ValueError):
                self.db.execute("UPDATE openings SET url=?",(url,))
                catalog.export(self.db,self.path)
        for value in ("private@example.org","=HYPERLINK()","+1234567890","https://example.org/profile"):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.db.execute("UPDATE openings SET url=?,company=?",(ROLE,value))
                catalog.export(self.db,self.path)
        self.assertEqual(self.path.read_bytes(),original)

    def test_preferences_change_matching_and_pay_review(self):
        db = self.db
        initial = openings.available(db)["openings"][0]
        self.assertTrue(initial["stretch"])
        self.assertFalse(initial["skills"] or initial["below"])
        prefs = jobs.save_preferences(db,dict(jobs.preferences(db),years=4,floor=19,
                                              skills=["Python","python"],scope="remote"))
        self.assertEqual(openings.available(db)["openings"],[])
        best = openings.available(db,"world")["openings"][0]
        self.assertTrue(best["below"])
        self.assertFalse(best["stretch"])
        self.assertEqual(best["skills"],["Python"])
        saved = openings.shortlist(db,ROLE)
        self.assertTrue(saved["payHold"])
        jobs.save_preferences(db,dict(prefs,floor=18))
        self.assertFalse(jobs.card(db,saved["id"])["payHold"])
        for change in (dict(provider="shell"),dict(age=5),dict(stretch="on"),dict(skills=["a@b.com"]),
                       dict(years=4.1),dict(floor=float("nan")),dict(floor=-1),dict(scope="bad")):
            with self.assertRaises(ValueError):
                jobs.save_preferences(db,dict(prefs,**change))
        self.assertEqual(jobs.preferences(db),dict(prefs,floor=18))

    def test_best_match_prefers_software_when_experience_is_unset(self):
        db = self.db
        jobs.save_preferences(db,dict(jobs.preferences(db),years=None))
        db.execute("UPDATE openings SET title='Software Engineer',location='Bengaluru'")
        url = "https://job-boards.greenhouse.io/arcadis/jobs/3723465"
        db.execute("""INSERT INTO openings SELECT ?,board,'Arcadis','Hydrology Engineer','Gurugram',?,
                      posted,requirement,summary,min_pay,max_pay FROM openings""",(url,url))
        first, second = openings.available(db)["openings"]
        self.assertEqual((first["title"],second["title"]),("Software Engineer","Hydrology Engineer"))
        self.assertFalse(first["priority"] or first["stretch"])

    def test_queue_filters_old_postings_by_saved_age(self):
        db = self.db
        db.execute("UPDATE openings SET posted=?,requirement='3 years of experience'",
                   ((today()-timedelta(days=3)).isoformat(),))
        for age, expected in ((3,False),(7,True)):
            jobs.save_preferences(db,dict(jobs.preferences(db),age=age))
            feed = openings.available(db)
            with patch("portal.orbit",side_effect=[feed,jobs.pipeline(db)]), patch("builtins.print") as output:
                portal.queue(False,10)
            self.assertEqual(any(call.args==(feed["openings"][0]["url"],) for call in output.call_args_list),expected)

    def test_company_history_is_not_candidate_experience(self):
        background = "Building on more than 30 years of investing experience, the firm serves clients."
        for text in (background,"Backed by 25 years of experience and trusted by many businesses.",
                     "A veteran with 20 years in sales is your partner on new projects.",
                     "The company is a leader in payments, with over 35 years of experience."):
            self.assertEqual(openings.experience(text),0)
            self.assertFalse(openings.job_requirement(text))
            self.assertFalse(openings.check_tenure(text))
        requirement = "We are looking for a developer with 3–4 years of software development experience."
        self.assertEqual(openings.experience(requirement),3)
        listing = openings.screen("Point72","Software Engineer","India",ROLE,"",background+"\n"+requirement)
        self.assertEqual(listing[5],requirement)
        self.assertEqual(openings.experience("Minimum 20 years of engineering experience."),20)
        self.db.execute("UPDATE openings SET requirement=?",(background,))
        self.assertFalse(openings.available(self.db)["openings"][0]["requirement"])
        self.assertNotIn("investing",openings.shortlist(self.db,ROLE)["note"])

    def test_catalog_consistency(self):
        records = list(catalog.read(catalog.FILE.read_text()))
        self.assertTrue(any(r["company"]=="MongoDB" for r in records))
        seen = set()
        for r in records:
            keys = jobs.listing_keys(r["url"])
            self.assertFalse(keys & seen,r["url"])
            seen.update(keys)

    def test_daily_limits_apply_from_today_without_changing_history(self):
        db = self.db
        date = today()
        previous = (date - timedelta(days=1)).isoformat()
        prefs = jobs.preferences(db)
        changed = dict(prefs,applications=0,cold=2,currentPay=10.5,targetPay=22)
        jobs.save_preferences(db,changed)
        before = jobs.pipeline(db,previous)
        self.assertEqual(before["targets"],jobs.TARGETS)
        self.assertEqual(before["available"],dict(applications=0,cold=2))
        self.assertEqual(before["campaign"]["currentPay"],10.5)
        role = openings.shortlist(db,ROLE)
        with self.assertRaisesRegex(ValueError,"slots"):
            jobs.save_job(db,dict(action="reserve",id=role["id"],version=role["version"],owner="Personal review"))
        for change in (dict(applications=31),dict(cold=16),dict(applications=-1),dict(interviewBy="2020-01-01"),
                       dict(hireBy="Apr"),dict(currentPay=0)):
            with self.assertRaises(ValueError):
                jobs.save_preferences(db,dict(prefs,**change))
        self.assertEqual(jobs.preferences(db),changed)


class FreshInstall(unittest.TestCase):
    @patch("builtins.print")
    def test_local_profile_requires_review_and_respects_outreach_lock(self,_):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tracker = root/"tracker.md"
            tracker.write_text("Earlier history\n")
            path = root/"Software Engineer.pdf"
            with pymupdf.open() as doc:
                doc.new_page().insert_text((25,60),"Technical Skills\nStack: Python, React")
                doc.save(path)
            def setup(answer):
                with patch("builtins.input",side_effect=["personal@example.org",str(path),"",answer]):
                    return candidate.configure(root,tracker)
            with (root/"daily-outreach.lock").open("a") as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with self.assertRaises(BlockingIOError):
                    setup("APPROVE")
            self.assertFalse(setup("no"))
            self.assertFalse((root/"gmail.json").exists())
            self.assertEqual(tracker.read_text(),"Earlier history\n")
            self.assertTrue(setup("APPROVE"))
            self.assertTrue(tracker.read_text().startswith("Earlier history\n"))
            self.assertEqual((root/"gmail.json").stat().st_mode & 0o777,0o600)
            self.assertEqual(candidate.Composer(root).resume,path.resolve())
            self.assertEqual(candidate.skills(server.Storage(root,None,tracker)),{"Python","React"})
            path.write_bytes(path.read_bytes()+b"changed")
            with self.assertRaisesRegex(ValueError,"approved file"):
                candidate.resume_text(path,tracker)

    def test_jobs_without_guide_and_no_overwrite_of_tracker(self):
        with tempfile.TemporaryDirectory() as folder, patch("assist.providers",return_value=[]):
            root = Path(folder)
            tracker = root/"frontier-applications.md"
            with server.make_server(0,root,index=None,tracker=tracker) as app:
                worker = threading.Thread(target=app.serve_forever,daemon=True)
                worker.start()
                def call(path,data=None,status=200,origin=None):
                    with closing(HTTPConnection("127.0.0.1",app.server_port,timeout=10)) as conn:
                        conn.request("GET" if data is None else "POST",path,None if data is None else json.dumps(data),
                                     {"Origin":origin or f"http://127.0.0.1:{app.server_port}","Content-Type":"application/json"})
                        result = conn.getresponse()
                        raw = result.read()
                        self.assertEqual(result.status,status,raw[:120])
                        return json.loads(raw)
                try:
                    self.assertFalse(call("/api/home")["edition"])
                    self.assertEqual(call("/api/jobs")["jobs"],[])
                    self.assertEqual(call("/api/openings")["source"],"saved")
                    for path in ("/api/page?page=1","/api/words","/api/render","/api/search","/api/clip","/guide.pdf"):
                        call(path,status=404)
                    call("/api/study",{},400)
                    call("/api/assist",{"page":1,"action":"ask"},400)
                    original = call("/api/settings")
                    self.assertEqual(original["tracker"],"new")
                    new = dict(original["settings"],provider="claude",scope="world",startTracker=True)
                    call("/api/settings",new,403,"https://example.org")
                    call("/api/settings",dict(new,years=-1),400)
                    self.assertFalse(tracker.exists())
                    call("/api/settings",new)
                    self.assertEqual(call("/api/assist")["preferred"],"claude")
                    self.assertEqual(call("/api/openings")["scope"],"world")
                    self.assertEqual(call("/api/settings")["tracker"],"ready")
                    self.assertEqual(tracker.stat().st_mode & 0o777,0o600)
                    tracker.write_text("Existing history")
                    call("/api/settings",new,400)
                    self.assertEqual(tracker.read_text(),"Existing history")
                    tracker.unlink()
                    self.assertEqual(call("/api/settings")["tracker"],"missing")
                    call("/api/settings",new,400)
                    self.assertFalse(tracker.exists())
                finally:
                    app.shutdown()
                    worker.join()
            with server.Storage(root,None,tracker).connect() as db:
                self.assertEqual(jobs.preferences(db)["provider"],"claude")
