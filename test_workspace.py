"""Portable job search and private setup on a fresh checkout."""

from contextlib import closing, nullcontext
from datetime import timedelta
import fcntl
from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
import pymupdf

import application_server as server
import candidate
import catalog
import jobs
import openings
import people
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
        link = "https://news.ycombinator.com/item?id=50723810"
        self.db.execute("UPDATE openings SET url=?",(link,))
        catalog.export(self.db,self.path)
        original = self.path.read_bytes()
        self.assertIn(link.encode(),original)
        for url in (ROLE+"?token=secret",ROLE+"#contact",ROLE+"/confirmation",ROLE+"?board=private",
                    ROLE+"?id=50723810",link+"private",link+"&auth=private",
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

    def test_a_tracked_direct_job_hides_the_mirror_but_not_a_different_location(self):
        db = self.db
        direct = "https://jobs.lever.co/netomi/3d500423-7cac-4ef0-9834-5f895f03a00e"
        mirror = "https://himalayas.app/companies/netomi/jobs/sde-ii-backend"
        db.execute("DELETE FROM openings")
        for url,location in [(direct,"Remote - India"),(mirror,"Remote · India"),(direct+"2","Delhi")]:
            db.execute("INSERT INTO openings VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (url,"zscaler","Netomi","SDE II - Backend",location,url,today().isoformat(),"","",None,None))
        catalog.export(db,self.path)
        catalog.install(db,self.path)
        openings.shortlist(db,direct)
        for source in ("live","saved"):
            job, = openings.available(db,source=source)["openings"]
            self.assertEqual((job["location"],job["alternatives"]),("Delhi",[]))
        db.execute("UPDATE jobs SET url=?,posting=?",(mirror,mirror))
        job, = openings.available(db)["openings"]
        self.assertEqual({r["url"] for r in [job,*job["alternatives"]]},{direct,direct+"2"})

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


class HiringResearch(unittest.TestCase):
    def setUp(self):
        self.db = memory()
        self.addCleanup(self.db.close)
        self.db.executescript(openings.TABLES)
        self.day = today().isoformat()
        self.lead = dict(company="Zscaler",segment="Big tech",name="Platform hiring team",title="Software Engineer II",
                         location="Bengaluru",source="https://www.zscaler.com/careers",route="Email invited",
                         evidence="For questions about the Python role, contact hiring@example.org.",years=2,confirmed=self.day)

    def lead_for(self,**changes):
        key = people.save(self.db,dict(self.lead,**changes))["id"]
        return next(p for p in people.find(self.db,{"Python"})["people"] if p["id"]==key)

    def test_private_signal_becomes_one_unreviewed_contact_only_on_request(self):
        person = self.lead_for()
        self.assertEqual((person["score"],person["status"],person["draft"]),(5,"Contact invited",True))
        self.assertEqual(jobs.pipeline(self.db)["jobs"],[])
        with self.assertRaisesRegex(ValueError,"already"):
            self.lead_for(company="Cloud",name="Recruitment",source="https://example.org/jobs")
        job = jobs.card(self.db,people.start_draft(self.db,person)["id"])
        self.assertEqual((job["contact"],job["purpose"],job["stage"]),("hiring@example.org","Cold email","Shortlisted"))
        self.assertFalse(job["verified"] or job["ready"] or job["submitted"])
        self.assertEqual(jobs.pipeline(self.db)["counts"]["cold"],0)
        with self.assertRaises(ValueError):
            people.start_draft(self.db,person)
        self.assertEqual(people.find(self.db)["people"][0]["status"],"On hold")
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/"listings.tsv"
            catalog.export(self.db,file)
            self.assertNotIn("Zscaler",file.read_text())
            self.assertNotIn("hiring@",file.read_text())

    def test_routes_date_and_experience_are_distinct(self):
        old = self.lead_for(confirmed=(today()-timedelta(days=30)).isoformat())
        self.assertEqual(old["status"],"Verify first")
        person = old
        for fields,status in ((dict(question="Has this reopened?"),"Verify first"),
                              (dict(years=4),"On hold"),(dict(location="Seattle"),"Verify first"),
                              (dict(route="Apply by email",evidence="Send a resume to hiring@example.org."),"Application only"),
                              (dict(route="DM invited",evidence="DM the team for a referral."),"Contact invited")):
            person = self.lead_for(id=person["id"],version=person["version"],**fields)
            self.assertEqual(person["status"],status)
            self.assertFalse(person["draft"])
            with self.assertRaises(ValueError):
                people.start_draft(self.db,person)
        with self.assertRaisesRegex(ValueError,"changed"):
            people.save(self.db,dict(self.lead,id=old["id"],version=old["version"]))
        with self.assertRaises(ValueError):
            people.start_draft(self.db,old)
        self.assertEqual(jobs.pipeline(self.db)["jobs"],[])

    def test_conversation_pauses_other_cold_contacts_even_on_an_existing_draft(self):
        first = self.lead_for()
        job = people.start_draft(self.db,first)
        self.lead_for(name="Recruiting team",company="Z-Scaler",route="DM invited",
                      source="https://www.zscaler.com/jobs",evidence="Message me about the Python team.",existing=True)
        self.assertTrue(all("existing conversation" in p["hold"] for p in people.find(self.db)["people"]))
        saved = jobs.card(self.db,job["id"])
        self.assertIn("existing conversation",saved["pause"])
        with self.assertRaisesRegex(ValueError,"hold"):
            jobs.save_job(self.db,dict(action="draft",id=saved["id"],version=saved["version"]))
        with patch("portal.orbit",return_value=jobs.pipeline(self.db)),self.assertRaisesRegex(ValueError,"existing conversation"):
            portal.check_recipient(ROLE,"Z Scaler",True,"new@example.org")
        application = jobs.save_job(self.db,dict(action="add",company="Zscaler",title="Backend",
                                                 location="India",url=ROLE))
        self.assertFalse(application["pause"])

    def test_daily_refresh_includes_only_invited_cold_email_sources(self):
        person = self.lead_for()
        self.lead_for(company="Zendesk",name="Referrals",source="https://www.zendesk.com/jobs",
                      route="DM invited",evidence="Message the team for a referral.")
        state = jobs.pipeline(self.db)
        with patch("portal.orbit",side_effect=[openings.available(self.db),state,people.find(self.db)]),patch("builtins.print") as output:
            portal.queue(True,5)
        shown = str(output.call_args_list)
        self.assertIn(person["source"],shown)
        self.assertNotIn("Zendesk",shown)
        self.assertNotIn(person["address"],shown)
        self.assertFalse(jobs.pipeline(self.db)["jobs"])

    def test_changed_or_expired_invitation_blocks_an_old_preview_without_erasing_work(self):
        db = self.db
        p = self.lead_for()
        job = jobs.card(db,people.start_draft(db,p)["id"])
        message = dict(action="draft",id=job["id"],version=job["version"],recipient=job["contact"],
                       subject="Team engineering role",body="A question about the Python opening.",verified=True)
        with self.assertRaisesRegex(ValueError,"verified invitation"):
            jobs.save_job(db,dict(message,recipient="different@example.org"))
        reviewed = jobs.save_job(db,message)
        self.assertTrue(reviewed["ready"])
        preview = dict(drafts=[dict(reviewed,verified=True)],limit=1)
        self.assertEqual(len(jobs.prepare_batch(db,preview)),1)
        with patch("jobs.today",return_value=today()+timedelta(days=30)):
            with self.assertRaisesRegex(ValueError,"review"):
                jobs.prepare_batch(db,preview)
        edited = self.lead_for(id=p["id"],version=p["version"],route="Apply online",evidence="Use the portal only.")
        after = jobs.card(db,job["id"])
        self.assertFalse(after["ready"] or after["verified"])
        self.assertEqual((after["stage"],after["body"]),("Drafting",message["body"]))
        self.assertIn("invitation",after["pause"])
        with self.assertRaisesRegex(ValueError,"review"):
            jobs.prepare_batch(db,preview)
        self.lead_for(id=p["id"],version=edited["version"])
        restored = jobs.card(db,job["id"])
        self.assertFalse(restored["pause"] or restored["ready"])
        self.assertTrue(jobs.save_job(db,dict(message,version=restored["version"]))["ready"])

    def test_priority_employers_sort_within_status_and_do_not_override_stale_posts(self):
        self.lead_for()
        candidate = self.lead_for(name="Platform",company="Zendesk",route="DM invited",years=None,
                                  source="https://www.zendesk.com/jobs",evidence="Message me about the team.")
        self.assertEqual(people.find(self.db)["people"][0]["company"],"Zscaler")
        prefs = jobs.preferences(self.db)
        jobs.save_preferences(self.db,dict(prefs,companies=["Zen-desk"]))
        self.assertEqual(people.find(self.db)["people"][0]["company"],"Zendesk")
        self.lead_for(id=candidate["id"],version=candidate["version"],name="Platform",company="Zendesk",
                      source=candidate["source"],route=candidate["route"],evidence=candidate["evidence"],confirmed="")
        self.assertEqual(people.find(self.db)["people"][0]["company"],"Zscaler")

    def test_draft_rechecks_activity_pause_and_capacity(self):
        db = self.db
        person = self.lead_for()
        prefs = jobs.preferences(db)
        jobs.save_preferences(db,dict(prefs,cold=0))
        with self.assertRaises(ValueError):
            people.start_draft(db,person)
        jobs.save_preferences(db,prefs)
        jobs.save_job(db,dict(action="pause_employer",company="Z-Scaler",detail="Review the earlier submission."))
        with self.assertRaises(ValueError):
            people.start_draft(db,person)
        db.execute("DELETE FROM employer_pauses")
        job = jobs.ensure_job(db,"Cloud","Applications","Remote","https://example.org/role")
        jobs.event(db,job,self.day,"Failed","Rejected",recipient="HIRING@example.org")
        self.assertIn("Address",people.find(db)["people"][0]["hold"])
        with self.assertRaises(ValueError):
            people.start_draft(db,person)

    def test_no_addresses_from_footers_or_forbidden_channels(self):
        for unsafe in ("For disability accommodations, contact team@example.org about this job.",
                       "For role questions, email team@example.org. Apply online only.",
                       "Report hiring fraud to security@example.org.", "Contact info@example.org.", "Email hiring@example.org.",
                       "For job questions email one@example.org or two@example.org.",
                       "Send your resume to team@example.org."):
            with self.assertRaises(ValueError):
                self.lead_for(evidence=unsafe)
        for bad in (dict(route="DM invited"),dict(source="javascript:alert(1)"),dict(source="https://mail.google.com/u/1"),
                    dict(source="https://example.org/?token=secret"),dict(confirmed="2999-01-01"),dict(years=-1),dict(existing="false")):
            with self.assertRaises(ValueError):
                self.lead_for(**bad)
        self.assertFalse(people.find(self.db)["people"])

    def test_live_hiring_instructions_are_extracted_before_truncation_and_removed_when_retired(self):
        db = self.db
        role = dict(title="Software Engineer II",location=dict(name="Bengaluru"),company_name="Zscaler",
                    absolute_url=ROLE,first_published=self.day,id=5267221007,
                    content="<p>Build Python services.</p><p>3 years of software engineering experience.</p>"+
                            "Build technical APIs. "*90+"<p>"+self.lead["evidence"]+"</p>")
        storage=Mock(connect=lambda **kwargs:nullcontext(db))
        with patch("openings.BOARDS",{"greenhouse":["zscaler"]}),patch("candidate.skills",return_value={"Python"}), \
             patch("openings.read",side_effect=[dict(jobs=[role]),dict(jobs=[])]):
            openings.refresh(storage)
            report=people.find(db,{"Python"})
            self.assertFalse(report["people"])
            self.assertEqual(report["teams"][0]["invitation"],self.lead["evidence"])
            self.assertEqual(report["teams"][0]["url"],ROLE)
            # A senior job at the same company must not hide a separate suitable team.
            self.lead_for(years=8,route="DM invited",evidence="DM the team about senior positions.")
            self.assertEqual(len(people.find(db)["teams"]),1)
            db.execute("UPDATE feeds SET checked='2020-01-01'")
            openings.refresh(storage)
            self.assertEqual(people.find(db)["teams"],[])
            self.assertFalse(db.execute("SELECT 1 FROM posting_invites").fetchone())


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
