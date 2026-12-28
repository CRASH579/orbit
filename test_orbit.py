import hashlib
import json
import sqlite3
import tempfile
import threading
import unittest
from contextlib import nullcontext
from datetime import date, timedelta
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import application_server as server
import gmail_draft
import jobs
import openings
import study
import tracker
from practice import ACTIVITIES
from reading import CHAPTERS, applied_task, exercise
from guide_index import normalize


INDEX = server.STATE_DIR / "guide.sqlite3"


def memory():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(study.STUDY_TABLES + jobs.JOB_TABLES)
    return db


@unittest.skipUnless(server.guide_ready(INDEX), "Install the optional study guide first")
class StudyTests(unittest.TestCase):
    def setUp(self):
        self.db = memory()
        self.addCleanup(self.db.close)
        self.db.execute("ATTACH DATABASE ? AS guide", (str(INDEX),))

    def test_all_pages_sections_and_questions(self):
        db = self.db
        self.assertEqual(normalize("O↵-policy with ↵ij and ↵2"), "Off-policy with ↵ij and ↵2")
        self.assertEqual(normalize("Delbr¨uck"), "Delbrück")
        self.assertEqual(db.execute("SELECT count(*) FROM sections WHERE title LIKE '%↵%' OR title LIKE '%. .'").fetchone()[0], 0)
        self.assertEqual(db.execute("SELECT count(*) FROM pages").fetchone()[0], 10402)
        self.assertEqual(db.execute("SELECT last-first+1 FROM phases WHERE phase=9").fetchone()[0], 2861)
        self.assertEqual(study.lesson_info(db, "read-16-1")["page"], 16)
        self.assertIn("algorithm as a variational method", db.execute(
            "SELECT title FROM sections WHERE page=7975 AND number='33.7'").fetchone()[0])
        self.assertEqual(db.execute("SELECT title FROM sections WHERE page=5378 AND number='3.2'").fetchone()[0],
                         "Query & Document Encoders")
        self.assertEqual(dict(db.execute("SELECT kind,count(*) FROM units GROUP BY kind")),
                         {"Module": 25, "Paper": 97, "Book": 12})
        self.assertEqual({(unit,str(i)) for unit,notes in CHAPTERS.items() for i,note in enumerate(notes,1) if note},
                         set(map(tuple, db.execute("SELECT unit,number FROM sections WHERE layer='chapter'"))))
        self.assertEqual([tuple(row) for row in db.execute("""SELECT s.page,s.layer FROM sections s
                         LEFT JOIN lessons l ON s.id=l.section WHERE l.id IS NULL""")], [(10028, "source-gap")])
        covered, types, bosses = set(), set(), []
        for row in db.execute("SELECT * FROM lessons ORDER BY position"):
            if row["kind"] == "Boss":
                bosses.append(row["phase"])
            else:
                covered.update(range(row["first"], row["last"]+1))
            activity = exercise(db, row)
            self.assertTrue(activity["explanation"] and activity["steps"], row["id"])
            if row["exercise"] == "source":
                targets = [step["page"] for step in activity["steps"]]
                self.assertEqual(targets, sorted(targets), row["id"])
            for step in activity["steps"]:
                types.add(step["type"])
                self.assertIn(step.get("page") or row["focus"], range(row["first"], row["last"]+1), row["id"])
                self.assertTrue(step["hint"] and step["feedback"], row["id"])
                if step["type"] == "choice":
                    self.assertEqual(len(set(step["options"])), len(step["options"]), row["id"])
                    self.assertIn(step["answer"], step["options"])
                if step["type"] == "order":
                    self.assertCountEqual(step["answer"], step["options"])
                    self.assertNotEqual(step["answer"], step["options"])
                if step["type"] == "python":
                    self.assertTrue(step["tests"])
                    for case in step["tests"]:
                        compile(case, row["id"], "exec")
        self.assertEqual(covered, set(range(1, 10403)))
        self.assertEqual(types, {"choice", "order", "number", "python", "work"})
        self.assertEqual(bosses, list(range(11)))

    def test_practice_uses_the_caption_page(self):
        question = applied_task([(27, "Figure 1.1 shows an example."), (29, "Figure 1.1: Kernel regression")],
                                "Basis function regression")
        self.assertEqual(question["page"], 29)
        self.assertIn("Figure 1.1", question["question"])
        self.assertIn("listed here", exercise(self.db,study.lesson_row(self.db,"read-21-1"))["steps"][0]["question"])

    def test_order_retry_xp_and_review_intervals(self):
        db = self.db
        start = study.dashboard(db)
        self.assertEqual([x["id"] for x in start["upcoming"]], ["route", "device", "atlas", "three-passes"])
        study.save_study(db, dict(action="minutes", day=1, minutes=15))
        self.assertEqual(sum(item["planned"] for item in study.dashboard(db)["upcoming"]), 15)
        with self.assertRaises(ValueError):
            study.save_study(db, dict(action="equip", part=2))
        with self.assertRaises(ValueError):
            study.grade(db, dict(lesson="device", step=0, answer="return 0", tests=[True]*4))
        first = dict(lesson="route", step=0, answer=ACTIVITIES["route"]["steps"][0]["answer"])
        self.assertFalse(study.grade(db, {**first, "answer":first["answer"][::-1]})["correct"])
        self.assertEqual(study.grade(db, first)["xp"], 0)
        self.assertEqual(study.lesson_info(db, "route")["step"], 1)
        study.save_study(db, dict(action="tick", day=1, seconds=22))
        study.save_study(db, dict(action="end-day", day=1))
        second = dict(lesson="route", step=1, answer=ACTIVITIES["route"]["steps"][1]["answer"])
        self.assertEqual(study.grade(db, second)["xp"], 25)
        self.assertEqual(study.dashboard(db)["current"]["id"], "device")
        self.assertEqual(study.save_study(db, dict(action="equip", part=2))["part"], "Solar flare")
        with self.assertRaises(ValueError):
            study.grade(db, second)
        self.assertEqual(study.grade(db, dict(**second,mode="practice"))["xp"], 0)
        review = dict(**first, mode="review")
        with self.assertRaises(ValueError):
            study.grade(db, review)
        base = study.today()
        for gap in (1, 4, 11):
            with patch.object(study, "today", return_value=base + timedelta(days=gap)):
                self.assertEqual(len(study.dashboard(db)["due"]), 1)
                self.assertEqual(study.grade(db, review)["xp"], 0)
        after = study.dashboard(db)
        self.assertEqual((after["reviewCount"],after["totals"]["xp"],after["day"]["day"]), (0,25,2))

    def test_lookup_and_saved_work_leave_campaign_untouched(self):
        db = self.db
        study.save_study(db, dict(action="note", page=8400, value="Duality and feasibility"))
        study.save_study(db, dict(action="read", page=8400, value=True))
        study.save_study(db, dict(action="bookmark", page=8400, value=True))
        self.assertEqual(study.listing(db, 8172)["readPages"], [8400])
        self.assertEqual(study.library(db)["notes"][0]["note"], "Duality and feasibility")
        study.save_study(db, dict(action="paper", unit=6, scan="Abstract", analysis="Axes", reconstruction="Assumptions"))
        self.assertEqual(study.lesson_info(db, "three-passes")["journal"]["analysis"], "Axes")
        hits = study.search(db, "duality", 0, "8172")["results"]
        self.assertTrue(hits)
        self.assertTrue(all(8172 <= hit["page"] <= 8885 for hit in hits))
        lab = dict(mode="practice", lesson="lab-1a", step=0, answer="My scalar graph had a gradient error below 1e-6.")
        with self.assertRaises(ValueError):
            study.grade(db, {**lab, "checks":[True,True,False]})
        self.assertTrue(study.grade(db, {**lab, "checks":[True]*3})["correct"])
        self.assertEqual(study.lesson_info(db, "lab-1a")["drafts"][0], lab["answer"])
        self.assertEqual(study.dashboard(db)["current"]["id"], "route")
        self.assertEqual(study.dashboard(db)["totals"]["xp"], 0)

    def test_local_server_pdf_and_private_routes(self):
        with tempfile.TemporaryDirectory() as folder:
            with server.make_server(0,Path(folder)) as app:
                worker = threading.Thread(target=app.serve_forever, daemon=True)
                worker.start()
                connection = HTTPConnection("127.0.0.1",app.server_port,timeout=10)
                try:
                    def call(path, method="GET", headers=None):
                        connection.request(method, path, headers=headers or {})
                        response = connection.getresponse()
                        return response.status, response.read()
                    self.assertEqual(call("/guide.pdf", headers={"Range":"bytes=0-4"}), (206, b"%PDF-"))
                    self.assertEqual(call("/frontier-applications.md")[0], 404)
                    self.assertEqual(call("/api/jobs",headers={"Host":"example.org"})[0], 403)
                    self.assertEqual(call("/api/jobs","POST",{"Origin":"https://example.org"})[0], 403)
                    self.assertEqual(call("/api/assist","POST",{"Origin":"https://example.org"})[0], 403)
                    self.assertEqual(call("/assist.py")[0], 404)
                    words = json.loads(call("/api/words?page=2365")[1])["words"]
                    self.assertIn("Attention Is All You Need", " ".join(w[-1] for w in words))
                    self.assertTrue(all(0 <= v <= 1 for word in words for v in word[:4]))
                    self.assertEqual(call("/api/words?page=0")[0], 400)
                    for box in ("0,0,1,nan", "0.4,0.3,0.4,0.5", "-1,0,0.5,1", "0,0,1"):
                        self.assertEqual(call("/api/clip?page=6&box="+box)[0],400)
                    top = call("/api/clip?page=2365&box=0.2,0.1,0.8,0.3")[1]
                    self.assertTrue(top.startswith(b"\x89PNG"))
                    self.assertNotEqual(top,call("/api/clip?page=2365&box=0.2,0.7,0.8,0.9")[1])
                    images = []
                    for n in (1,2155,8400,10402):
                        status, image = call(f"/api/render?page={n}&width=800")
                        self.assertEqual(status,200)
                        self.assertTrue(image.startswith(b"\x89PNG"))
                        images.append(hashlib.sha256(image).digest())
                    self.assertEqual(len(set(images)),4)
                    self.assertEqual(call("/api/render?page=10403")[0],400)
                    self.assertEqual(json.loads(call("/api/home")[1])["totals"]["xp"],0)
                finally:
                    connection.close()
                    app.shutdown()
                    worker.join()


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.db = memory()
        self.addCleanup(self.db.close)

    @patch("jobs.today", return_value=date(2026,12,17))
    def test_role_specific_practice_and_rounds_survive_receipts(self, _):
        db = self.db
        posting = "https://job-boards.greenhouse.io/hackerrank/jobs/7461142"
        source = "https://mail.google.com/mail/u/0/#all/HackerRankFirstRound"
        contents = f"""## 15 December 2026
| Employer | Role | Résumé | Status |
| --- | --- | --- | --- |
| HackerRank | Forward Deployed Engineer · Bengaluru | Resume.pdf | Submitted. Saved hackerrank.png in the private receipts folder. [Posting]({posting}) |
| MaxRidge | AI Engineer · Noida | | Form started. [Posting](https://maxridge.ai/careers/ai-engineer) |
### Replies
- **HackerRank.** Interview invitation received at 13:40. [Invite]({source})
### Interview digest · HackerRank
Practice for [HackerRank]({posting})

**How should I prepare?** Plan · Check audio, then rehearse the pilot.
**What happens when the database is saturated?** Review the query volume.
**How would you pilot a rollout?** Start with one role.
### Interview rounds
| Interview invitation | Posting | Format | Minutes | Next step |
| --- | --- | --- | --- | --- |
| [Chakra]({source}) | [HackerRank]({posting}) | AI interview | 75 | Reserve 90 minutes. |
## 16 December 2026
| Posting | Receipt |
| --- | --- |
| [HackerRank]({posting}) | [Message](https://mail.google.com/mail/u/0/#all/ReceiptExample) |
| [MaxRidge](https://maxridge.ai/careers/ai-engineer) | [Reminder](https://example.org/reminder) |
"""
        for _ in range(2):
            tracker.ingest(db,contents)
        key = jobs.existing(db,posting,"Application")["id"]
        jobs.event(db,key,"2026-12-16","Applied","Delayed confirmation")
        data = jobs.pipeline(db,"2026-12-15")
        self.assertEqual([r["channel"] for r in data["receipts"]],["Email","Portal"])
        self.assertEqual(data["counts"],dict(applications=1,cold=0,interviews=1,failed=0))
        self.assertEqual(data["actions"][0]["job"],key)
        self.assertEqual(jobs.card(db,key)["stage"],"Interview")
        invite, = [e for e in data["events"] if e["stage"]=="Interview"]
        self.assertEqual((invite["format"],invite["minutes"],invite["instruction"]),("AI interview",75,"Reserve 90 minutes."))
        plan, first, second = data["digests"]
        self.assertEqual((plan['kind'],first['job'],second['job']),("Plan",key,key))
        self.assertTrue(plan["answer"].startswith("Check audio"))
        for q,answer in [(first["id"],"Two requests"),(second["id"],"One team"),("","Practice introduction")]:
            draft = dict(action="practice",id=key,version=jobs.card(db,key)["version"],question=q,practice=answer)
            jobs.save_job(db,draft)
            with self.assertRaisesRegex(ValueError,"changed"):
                jobs.save_job(db,draft)
        tracker.ingest(db,contents)
        self.assertEqual({r["question"]:r["answer"] for r in jobs.pipeline(db)["answers"]},
                         {first["id"]:"Two requests",second["id"]:"One team"})
        self.assertEqual(jobs.card(db,key)["practice"],"Practice introduction")
        jobs.save_job(db,dict(action="stage",id=key,version=jobs.card(db,key)["version"],
                             stage="Interview completed",detail="Completed independently"))
        self.assertNotIn(key,[r["job"] for r in jobs.pipeline(db)["actions"]])
        with self.assertRaises(ValueError):
            jobs.interview_info(db,"invalid","Live interview",0)
        jobs.save_job(db,dict(action="stage",id=key,version=jobs.card(db,key)["version"],stage="Interview",
                             detail="Second round",format="Live interview",minutes="45"))
        result = jobs.pipeline(db)
        self.assertEqual(result["campaign"]["formats"]["AI interview"],1)
        self.assertEqual(result["campaign"]["formats"]["Live interview"],0)
        self.assertEqual(result["counts"]["interviews"],0)
        self.assertEqual(result["events"][0]["minutes"],45)

    def test_annual_pay_and_qualifications_from_lever(self):
        for raw,expected in [("₹15 LPA fixed plus ESOPs",(15,15)),("up to ₹12 LPA",(None,12)),
                             ("₹5–8 LPA",(5,8)),("CTC ₹18 LPA+",(None,None)),
                             ("Annual base salary range (excluding equity and bonus): ₹4,408,400—₹4,408,400 INR",(44.084,44.084)),
                             ("Annual CTC: INR 12,00,000 to 15,99,999",(12,15.99999)),
                             ("₹1200000 - ₹1600000 per annum",(12,16)),
                             ("Monthly salary: ₹100,000–₹200,000",(None,None)),
                             ("Annual revenue of ₹4,000,000 to ₹8,000,000",(None,None)),
                             ("Annual salary: ₹1,20,000–₹1,80,000 per month",(None,None)),
                             ("Annual salary: $130,000–$150,000 USD",(None,None)),
                             ("$100,000 to $110,000 per year",(None,None))]:
            self.assertEqual(openings.pay_range(raw),expected, raw)
        data=[dict(text="Senior Data Engineer",categories={"location":"Noida, India"},
                   hostedUrl="https://jobs.lever.co/paytm/engineering",descriptionPlain="Build data pipelines.",
                   lists=[dict(content="<li>6+ years of Python experience.</li>")],
                   salaryRange=dict(currency="INR",interval="per-year",min=950000,max=1450000))]
        with patch("openings.read",return_value=data):
            _,(item,) = openings.fetch(("lever","Paytm"))
        self.assertEqual(openings.experience(item[5]),6)
        self.assertEqual(item[-2:],(9.5,14.5))

    def test_gmail_checks_sender_and_existing_content_before_writing(self):
        with tempfile.TemporaryDirectory() as folder:
            composer=gmail_draft.Composer(Path(folder))
            composer.account="candidate@example.org"
            state=dict(ready=True, url=gmail_draft.EDITOR, title="Compose - other@example.org - Gmail",
                       recipients=[],subject="",text="",attachments=[])
            with patch.object(composer,"inspect",return_value=state),patch.object(composer,"run") as act:
                with self.assertRaisesRegex(ValueError,"sending account"):
                    composer.write("tab",{})
                state.update(title="Compose - candidate@example.org - Gmail",text="Existing draft")
                with self.assertRaisesRegex(ValueError,"empty draft"):
                    composer.write("tab",{})
                act.assert_not_called()

    def test_gmail_reservation_release_and_recorded_proof(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            source=root/"tracker.md"
            source.write_text("")
            resume=root/"resume.pdf"
            resume.write_bytes(b"%PDF-unit-test")
            composer=gmail_draft.Composer(root)
            composer.program="orca"
            composer.account="candidate@example.org"
            composer.resume=resume
            alternative=root/"backend.pdf"
            alternative.write_bytes(b"%PDF-backend")
            source.write_text("".join(f"- `{p.name}` · {p.stat().st_size:,} bytes · SHA-256 `{hashlib.sha256(p.read_bytes()).hexdigest()}`\n"
                                      for p in (resume,alternative)))
            composer.alternates=[alternative]
            self.assertEqual(composer.setup()["choices"],["resume.pdf","backend.pdf"])
            storage=server.Storage(root,INDEX,source)
            details=dict(recipient="team@example.org",subject="Software Engineer",
                         body="I worked on the assessment experience.",verified=True)
            with storage.connect(write=True) as db:
                job=jobs.ensure_job(db,"UpTroop","Software Engineer","Bengaluru",
                                    "https://www.uptroop.io/career/software-engineer-platform-product")
                def draft(db):
                    card=jobs.save_job(db,dict(action="draft",id=job,version=jobs.card(db,job)["version"],**details))
                    return dict(drafts=[dict(card,verified=True)])
                first=draft(db)
            with patch.object(composer,"run",return_value={"browserPageId":"tab"}) as open_tab:
                with self.assertRaisesRegex(ValueError,"configured"):
                    composer.prepare(storage,dict(first,resume="../private.pdf"))
                open_tab.assert_not_called()
                with patch.object(composer,"write",side_effect=ValueError("Slow upload")):
                    with self.assertRaisesRegex(ValueError,"Slow upload"):
                        composer.prepare(storage,first)
                    with self.assertRaisesRegex(ValueError,"review"):
                        composer.prepare(storage,first)
                open_tab.assert_called_once()
                with storage.connect(write=True) as db:
                    state=jobs.card(db,job)
                    self.assertTrue(state["composed"])
                    self.assertFalse(state["ready"])
                    self.assertEqual(jobs.pipeline(db)["counts"]["applications"],0)
                    action=dict(action="release",id=job,version=state["version"])
                    with self.assertRaisesRegex(ValueError,"discard"):
                        jobs.save_job(db,action)
                    jobs.save_job(db,dict(action,discarded=True))
                    second=draft(db)
                with patch.object(composer,"write") as typed:
                    self.assertTrue(composer.prepare(storage,dict(second,resume="backend.pdf"))["prepared"])
                    typed.assert_called_once_with("tab",dict(second["drafts"][0],file_hash=hashlib.sha256(alternative.read_bytes()).hexdigest()),alternative)
            with storage.connect(write=True) as db:
                action=dict(action="stage",id=job,version=jobs.card(db,job)["version"],stage="Emailed",**details)
                for link in ("https://mail.google.com/mail/u/0/#drafts/ExampleThreadID",
                             "https://mail.google.com/mail/u/0/#search/in%3Asent",
                             "https://example.org/mail/u/0/#sent/ExampleThreadID"):
                    with self.assertRaisesRegex(ValueError,"Gmail Sent"):
                        jobs.save_job(db,dict(action,link=link))
                action["link"]="https://mail.google.com/mail/u/0/#sent/ExampleThreadID"
                with self.assertRaisesRegex(ValueError,"Gmail Sent"):
                    jobs.save_job(db,dict(action,recipient="another@example.org"))
                recorded=jobs.save_job(db,action)
                data=jobs.pipeline(db)
                self.assertEqual(data["counts"]["applications"],1)
                evidence,=[r for r in data["events"] if r["link"]==action["link"]]
                self.assertEqual((evidence["resume"],evidence["body"]),("backend.pdf",details["body"]))
                with self.assertRaises(ValueError):
                    jobs.save_job(db,dict(action="release",id=job,version=recorded["version"],discarded=True))

    def test_first_invitation_and_offer_are_not_lost_or_double_counted(self):
        db = self.db
        job = jobs.ensure_job(db, "MongoDB", "Enterprise Architecture", "Gurugram",
                              "https://www.mongodb.com/careers/job/?gh_jid=8221290")
        cold = jobs.ensure_job(db, "Novalantis", "Applied AI", "Remote",
                               "https://novalantis.com/careers", "Cold email")
        jobs.event(db, job, "2026-12-15","Applied","Portal confirmation")
        jobs.event(db, cold,"2026-12-15","Emailed","Sent")
        jobs.event(db, cold,"2026-12-16","Replied","Requested résumé")
        jobs.event(db, job, "2026-12-19","Interview","Second round")
        jobs.event(db, job, "2026-12-17","Interview","First call")
        with patch("jobs.today", return_value=date(2026,12,22)):
            for stage in ("Offer","Accepted"):
                card = jobs.save_job(db,dict(action="stage",id=job,version=jobs.card(db,job)["version"],
                    stage=stage,ctc="31",detail="Written "+stage))
            data = jobs.pipeline(db,"2026-12-17")
            self.assertEqual(data["counts"]["interviews"],1)
            self.assertEqual(jobs.pipeline(db,"2026-12-19")["counts"]["interviews"],0)
            for key in ("invited","offers","accepted"):
                self.assertEqual(data["campaign"][key],[job])
            self.assertEqual(card["ctc"],31)
            self.assertEqual(data["campaign"]["channels"]["Portal"],
                             dict(sent=1,failed=0,replies=1,interviews=1,offers=1))
            self.assertEqual(data["campaign"]["channels"]["Cold email"],
                             dict(sent=1,failed=0,replies=1,interviews=0,offers=0))
            self.assertEqual(jobs.pipeline(db,"2026-12-14")["targets"],dict(applications=10,cold=5))
            self.assertEqual(jobs.pipeline(db,"2026-12-15")["targets"],dict(applications=30,cold=15))

    def test_batch_limits_and_reused_contacts_across_channels(self):
        db = self.db
        def prepare(purpose, recipient, path):
            job = jobs.ensure_job(db,"MongoDB","Software engineer","Gurugram",
                                  "https://www.mongodb.com/careers/jobs/"+path,purpose)
            card = jobs.save_job(db,dict(action="draft",id=job,version=jobs.card(db,job)["version"],
                  recipient=recipient,subject="Software engineer",body="Evaluation harnesses",verified=True))
            return dict(card,verified=True)
        with patch("jobs.today",return_value=date(2026,12,15)):
            for n in range(30):
                key = jobs.ensure_job(db,"GitLab","Engineering","Bengaluru",
                                      f"https://job-boards.greenhouse.io/gitlab/jobs/{8940982002+n}")
                jobs.event(db,key,"2026-12-15","Emailed","Sent",recipient=f"team{n}@example.org")
            self.assertEqual(jobs.pipeline(db,"2026-12-09")["remaining"],dict(applications=0,cold=15))
            application = prepare("Application","applications@example.org","8221290")
            with self.assertRaisesRegex(ValueError,"daily target"):
                jobs.prepare_batch(db,dict(limit=1,drafts=[application]))
            reused = prepare("Cold email","Team0@example.org","8415284")
            self.assertFalse(reused["ready"])
            cold = prepare("Cold email","hello@example.org","8071475")
            self.assertEqual(jobs.prepare_batch(db,dict(limit=1,drafts=[cold])),[cold])
            jobs.event(db,key,"2026-12-15","Failed","Bounced")
            self.assertEqual(jobs.prepare_batch(db,dict(limit=1,drafts=[application])),[application])

    def test_openings_screen_and_ats_redirects(self):
        db = self.db
        db.executescript(openings.TABLES)
        db.execute("INSERT INTO feeds VALUES('mongodb',?,1,2)",(study.now(),))
        url="https://www.mongodb.com/careers/job/?gh_jid=8221290"
        for code,location in [(8221290,"Gurugram"),(8415284,"Bengaluru")]:
            item = openings.screen("MongoDB","Software Engineer 3",location,url.replace("8221290",str(code)),
                                  "2026-12-14","Has 2 to 5 years of software engineering experience. Build APIs &amp;amp; tools. ₹12–15 LPA")
            db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",(jobs.identity(item[3]),"mongodb",*item))
        grouped = openings.available(db)["openings"]
        self.assertEqual((len(grouped),len(grouped[0]["alternatives"])),(1,1))
        self.assertEqual(grouped[0]["location"],"Gurugram")
        self.assertIn("APIs & tools",grouped[0]["summary"])
        self.assertFalse(grouped[0]["stretch"])
        self.assertTrue(openings.shortlist(db,jobs.identity(url))["payHold"])
        with self.assertRaisesRegex(ValueError,"already"):
            jobs.save_job(db,dict(action="add",company="MongoDB",title="Software Engineer 3",
                location="Gurugram",url="https://www.mongodb.com/careers/jobs/8221290"))
        self.assertEqual(jobs.listing_key("https://www.linkedin.com/jobs/view/ai-engineer-4497505456?trk=jobs"),
                         jobs.listing_key("https://linkedin.com/jobs/search/?currentJobId=4497505456"))
        self.assertEqual(openings.available(db)["openings"][0]["location"],"Bengaluru")
        db.execute("UPDATE feeds SET available=0")
        self.assertEqual(openings.available(db)["openings"],[])
        with self.assertRaisesRegex(ValueError,"Refresh"):
            openings.shortlist(db,grouped[0]["alternatives"][0]["posting"])
        args=("Rubrik","Senior AI Engineer","India","https://www.rubrik.com/careers","")
        data=openings.screen(*args,"1–2 years building AI agents.\n8+ years of hands-on software engineering experience.")
        self.assertEqual(openings.experience(data[5]),8)
        self.assertEqual(openings.experience("8–10 years in enterprise networking, with at least 4 years in a systems engineer role"),8)
        self.assertEqual(openings.experience("Our team was founded 12 years ago."),0)
        self.assertIsNone(openings.screen("Rubrik","AI engineer","Seattle",args[3],"",""))

    def test_listing_prefers_technical_work_and_reads_short_experience_units(self):
        role = ("Anaplan", "Platform Engineer", "Gurugram",
                "https://job-boards.greenhouse.io/anaplan/jobs/8906540002","2026-11-05")
        item = openings.screen(*role, """
            <li>Collaborate with engineers to build and operate tools for the platform.</li>
            <p>Build your career with us in an inclusive team.</p>""")
        self.assertIn("operate tools", item[6])
        item = openings.screen(*role, """
            <li>Build theNextJSweb app: dashboards, chat interface, and persona-based views.</li>
            <li>Implement data-heavy UI patterns: tables, drilldowns, charts, exports.</li>""")
        self.assertIn("data-heavy UI", item[6])
        data = [dict(text="Forward Deployed Engineer", categories={"location":"Bangalore, India"},
                     hostedUrl="https://jobs.lever.co/paytm/7e33e30e-af1e-4f21-ae0c-b91881731bb7",
                     descriptionPlain="Build voice and chat agents\n3 to 6 yrs as an FDE on client deployments")]
        with patch("openings.read",return_value=data):
            _, (item,) = openings.fetch(("lever","Paytm"))
        self.assertEqual(openings.experience(item[5]),3)
        self.assertFalse(openings.AI.search("Windows Desktop Agent Developer"))
        self.assertTrue(openings.AI.search("AI Agent Developer"))

    def test_recent_index_uses_current_parser_after_update(self):
        db = self.db
        db.executescript(openings.TABLES)
        storage = unittest.mock.Mock()
        storage.connect.side_effect = lambda **kwargs: nullcontext(db)
        stamp = "2026-12-15T14:38:42+05:30"
        db.execute("INSERT INTO feeds VALUES('Paytm',?,1,1)",(stamp,))
        url = "https://jobs.lever.co/paytm/7e33e30e-af1e-4f21-ae0c-b91881731bb7"
        role = ("Paytm","Forward Deployed Engineer","Bangalore, India",url,"2026-10-23")
        db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (jobs.identity(url),"Paytm",*role,"","",None,None))
        result = openings.screen(*role,"Build voice and chat agents\n3 to 6 yrs as an FDE on client deployments")
        with (patch("openings.BOARDS",{"lever":["Paytm"],"smart":[]}),
              patch("openings.now",return_value="2026-12-15T14:52:10+05:30"),
              patch("openings.PARSER_MTIME",openings.datetime.fromisoformat("2026-12-15T14:52:00+05:30").timestamp()),
              patch("openings.fetch",return_value=({},[result])) as fetch):
            openings.refresh(storage)
            self.assertEqual(openings.available(db)["openings"][0]["requirement"],result[5])
            openings.refresh(storage)
            fetch.assert_called_once_with(("lever","Paytm"),None)

    def test_public_role_fallback_and_same_employer_history(self):
        db = self.db
        db.executescript(openings.TABLES)
        data = [dict(text="SDE-III",categories={"location":"Pune, India"},
                     hostedUrl="https://jobs.lever.co/mindtickle/engineering",descriptionPlain="",
                     description="<div>Own it.</div><div>Design event delivery pipelines for customers.</div>")]
        with patch("openings.read",return_value=data):
            _, (hit,) = openings.fetch(("lever","Mindtickle"))
        self.assertEqual(hit[6],"Design event delivery pipelines for customers.")
        db.execute("INSERT INTO feeds VALUES('Mindtickle',?,1,1)",(study.now(),))
        db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",(jobs.identity(hit[3]),"Mindtickle",*hit))
        key = jobs.ensure_job(db,"Mindtickle Careers","Data engineer","Pune","https://jobs.lever.co/mindtickle/other")
        contact = study.today().isoformat()
        jobs.event(db,key,contact,"Applied","Submitted")
        row, = openings.available(db)["openings"]
        self.assertTrue(row["senior"])
        self.assertEqual(row["contacted"],contact)
        with patch("openings.today",return_value=study.today()+timedelta(days=30)):
            self.assertEqual(openings.available(db)["openings"][0]["contacted"],"")
        self.assertFalse(set(openings.employer_keys("HackerRank","https://www.linkedin.com/jobs/view/1")) &
                         set(openings.employer_keys("Sauce Labs","https://www.linkedin.com/jobs/view/2")))

    def test_previous_browser_preserves_incomplete_drafts_and_delivery_holds(self):
        db = self.db
        draft = dict(recipient="jobs@example.org", subject="AI engineer", body="Evaluation pipelines.", verified=True)
        saved = dict(resources=[], jobs=[dict(company=company, title="AI engineer", status="Ready to apply",
                     url="https://example.org/"+company, draft=copy, delivery=delivery) for company,copy,delivery in
                     [("Kantiv", draft, "uncertain"), ("Infer", draft, "sent"),
                      ("Shipsy", {**draft,"recipient":"invalid"}, ""), ("Axtria", draft, "")]])
        jobs.import_saved(db, saved, "Previous browser")
        jobs.import_saved(db, saved, "Previous browser")
        db.execute("UPDATE jobs SET follow_date='2026-01-01' WHERE company='Kantiv'")
        data = jobs.pipeline(db)
        roles = {job["company"]: job for job in data["jobs"]}
        self.assertEqual([job["company"] for job in data["jobs"] if job["ready"]], ["Axtria"])
        self.assertEqual(roles["Shipsy"]["body"], draft["body"])
        self.assertEqual(roles["Shipsy"]["stage"], "Drafting")
        self.assertEqual(roles["Infer"]["stage"], "Emailed")
        self.assertEqual(jobs.action_for(roles["Kantiv"], data["date"])[1], "Verify delivery before retrying")
        self.assertEqual(data["counts"]["applications"], 0)

    def test_imports_repeat_and_correct_prior_receipts(self):
        # Exercise the same transitions in a new checkout, without private mail or links.
        history = """## 9 December 2026 job search
| Employer | Role | Status |
| --- | --- | --- |
| Google | Engineer | Unconfirmed [Posting](https://example.org/93716158804304582) |
| Shipsy | Engineer | Not submitted [Posting](https://example.org/software) |
| Shipsy | Platform | Not submitted [Posting](https://example.org/platform) |

| Employer | Role | Evidence |
| --- | --- | --- |
| Novalantis | Research | Emailed [Posting](https://example.org/research) |
| MindMap Digital | Platform | Delivery uncertain [Posting](https://example.org/mindmap) |
| Perform Digital | Engineer | Not sent [Posting](https://example.org/perform) |

### Revised drafts
**Perform Digital application**
**Subject** · Engineer
Hi Perform Digital team,
Sample message for the import test.
Priya Shah

## 14 December 2026 job search
### Previous employer replies and corrections
- **Google.** Application receipt for requisition 93716158804304582 submitted on 9 December.
- **Novalantis.** The recruiter replied on 10 December.

### Exact sent copy
**Novalantis · Follow-up**
Subject · Research
> Hi Arti,
> Sample follow-up for the import test.

### Outreach
Codevibe publishes ₹5–8 LPA. [Range](https://example.org/codevibe)

| Employer and purpose | Location | Posting or recruiting source | Status and evidence |
| --- | --- | --- | --- |
| Codevibe · Engineer | Remote | [Posting](https://example.org/codevibe) | Application emailed |
| Returned · Engineer | Remote | [Posting](https://example.org/failed) | Application failed · excluded |
"""
        for i in range(14):
            status = "Application emailed" if i < 9 else "Cold email sent"
            history += f"| Team {i} · Engineer | Remote | [Posting](https://example.org/team/{i}) | {status} |\n"
        self.check_replay(self.db, history)
        if jobs.TRACKER.is_file():
            # A new account can have an empty tracker or a different application history.
            original = memory()
            self.addCleanup(original.close)
            contents = jobs.TRACKER.read_text()
            tracker.ingest(original, contents)
            before = jobs.pipeline(original)
            tracker.ingest(original, contents)
            after = jobs.pipeline(original)
            for key in ("jobs","events","receipts"):
                self.assertEqual(len(before[key]),len(after[key]))

    def check_replay(self, db, history):
        tracker.ingest(db,history)
        tracker.ingest(db,history)
        pipeline = jobs.pipeline(db,"2026-12-14")
        def find(name):
            return [j for j in pipeline["jobs"] if j["company"]==name]
        novalantis, = find("Novalantis")
        events = [e for e in pipeline["events"] if e["job"]==novalantis["id"]]
        self.assertEqual([e["stage"] for e in events], ["Followed up","Replied","Emailed"])
        self.assertTrue(events[0]["body"].startswith("Hi Arti,"))
        google, = [j for j in find("Google") if "93716158804304582" in j["url"]]
        self.assertEqual((google["stage"],google["submitted"]), ("Applied","2026-12-09"))
        self.assertEqual(len(find("Shipsy")),2)
        self.assertEqual(find("MindMap Digital")[0]["stage"],"Check delivery")
        self.assertTrue(find("Codevibe")[0]["payHold"])
        self.assertTrue(any(row["body"].startswith("Hi Perform Digital") for row in pipeline["writing"]))
        self.assertEqual((pipeline["counts"]["applications"],pipeline["counts"]["cold"]), (10,5))
        tracker.ingest(db, history + """
## 15 December 2026 job search
### Previous employer replies and corrections
- **Google.** The dashboard for requisition 93716158804304582 shows Google declined the application.
""")
        updated = jobs.card(db,google["id"])
        self.assertEqual((updated["stage"],updated["submitted"]), ("Closed","2026-12-09"))
        self.assertEqual(db.execute("SELECT count(*) FROM job_events WHERE job=? AND stage='Applied'",
                                    (google["id"],)).fetchone()[0],1)

    def test_tracker_dates_holds_and_pay_follow_the_opening(self):
        db = self.db
        contents = """## 9 January 2027 job search
| Employer and purpose | Location | Posting or recruiting source | Recipient | Status and evidence |
| --- | --- | --- | --- | --- |
| Shipsy · AI engineer | Gurugram | [Posting](https://example.org/ai) | team@example.org | Sent, delivery uncertain |
| Shipsy · Full stack | Gurugram | [Posting](https://example.org/full) | jobs@example.org | Not sent |
| Kantiv · AI engineer | Gurugram | [Posting](https://example.org/agents) | | Submitted |

Shipsy publishes ₹5 – ₹8.5 LPA. [Published range](https://example.org/full)
- Kantiv sent a 9 January application receipt.
"""
        tracker.ingest(db,contents)
        pipeline = jobs.pipeline(db,"2027-01-09")
        ai, full, kantiv = [next(row for row in pipeline["jobs"] if row["url"].endswith(path))
                            for path in ("/ai","/full","/agents")]
        self.assertEqual(ai["stage"],"Check delivery")
        self.assertFalse(ai["payHold"])
        self.assertEqual((full["stage"],full["max_pay"],full["payHold"]),("On hold",8.5,True))
        self.assertEqual((kantiv["stage"],kantiv["submitted"]),("Applied","2027-01-09"))
        self.assertEqual(pipeline["counts"]["applications"],1)
        jobs.save_job(db,dict(action="pay",id=full["id"],version=full["version"]))
        tracker.ingest(db,contents)
        self.assertFalse(jobs.card(db,full["id"])["payHold"])
        tracker.ingest(db,contents.replace("₹8.5","₹7"))
        self.assertTrue(jobs.card(db,full["id"])["payHold"])

    def test_reviewed_batch_pay_changes_and_duplicate_protection(self):
        db = self.db
        added = jobs.save_job(db, dict(action="add", company="Kantiv", title="Agentic Systems Engineer",
                             url="https://example.org/engineer", location="Gurugram", max_pay=8))
        with self.assertRaises(ValueError):
            jobs.save_job(db,dict(action="add", company="Kantiv", title="Agentic Systems Engineer",
                                  url="https://example.org/engineer/?utm_source=board", location="Remote"))
        draft = dict(recipient="review@example.org", subject="Agentic Systems Engineer",
                     body="I built evaluation harnesses across languages.", verified=True)
        card = jobs.save_job(db, dict(action="draft",id=added["id"],version=added["version"],**draft))
        def preview(record):
            return jobs.prepare_batch(db,dict(limit=1,drafts=[{**draft,"id":record["id"],"version":record["version"],"url":record["url"]}]))
        with self.assertRaises(ValueError):
            preview(card)
        reviewed = jobs.save_job(db,dict(action="pay",id=card["id"],version=card["version"]))
        self.assertEqual(preview(reviewed)[0]["body"], draft["body"])
        edited = jobs.save_job(db,dict(action="edit",id=card["id"],version=reviewed["version"],max_pay=13))
        self.assertTrue(edited["payHold"])
        with self.assertRaises(ValueError):
            preview(reviewed)
        allowed = jobs.save_job(db,dict(action="edit",id=card["id"],version=edited["version"],max_pay=16))
        selected = preview(allowed)
        self.assertFalse(jobs.held_for_pay({"max_pay":None}))
        jobs.record_results(db, selected, [dict(status="uncertain",previous=False)])
        self.assertFalse(jobs.card(db,card["id"])["ready"])
        with self.assertRaises(ValueError):
            preview(allowed)

    def test_archive_cannot_turn_a_failed_send_into_an_application(self):
        db = self.db
        key = jobs.ensure_job(db, "Saaya", "Speech & Language", "Remote", "https://saaya.ai/careers")
        jobs.event(db, key, "2026-12-09", "Emailed", "Sent")
        jobs.event(db, key, "2026-12-10", "Failed", "Address not found")
        jobs.event(db, key, "2026-12-12", "Closed", "Archived")
        jobs.event(db, key, "2026-12-08", "Shortlisted", "Earlier shortlist")
        self.assertEqual(jobs.card(db,key)["stage"],"Closed")
        self.assertEqual(jobs.pipeline(db,"2026-12-09")["counts"]["applications"],0)

    @patch("jobs.today", return_value=date(2026,12,15))
    def test_previous_message_recovery_changes_evidence_only(self, _):
        db=self.db
        role="https://perform.digital/careers/"
        key=jobs.ensure_job(db,"Perform Digital","Agentic engineer","Remote",role)
        jobs.event(db,key,"2026-12-07","Emailed","Sent",recipient="team@example.org")
        jobs.event(db,key,"2026-12-12","Replied","Asked for a résumé")
        text=f"""## 7 December 2026
### Exact sent copy
**Perform Digital · Application**

Subject · Agentic engineer

> I build harnesses.
## 15 December 2026
| First contact | Posting | Purpose | Résumé | Sent thread |
| --- | --- | --- | --- | --- |
| 2026-12-07 | [Perform Digital]({role}) | Application | Approved.pdf | [Sent](https://mail.google.com/mail/u/0/#sent/ExampleThreadID) |
| 2026-12-07 | [Other](https://example.org/other) | Application | Wrong.pdf | [Sent](https://example.org/other) |
"""
        tracker.ingest(db,text)
        tracker.ingest(db,text)
        d=jobs.pipeline(db)
        self.assertEqual((len(d["jobs"]),len(d["events"]),d["counts"]["applications"]),(1,2,0))
        self.assertEqual(d["jobs"][0]["stage"],"Replied")
        self.assertEqual(d["events"][1]["body"],"I build harnesses.")
        self.assertEqual(d["campaign"]["resumes"]["Approved.pdf"]["replies"],1)
        self.assertEqual(d["campaign"]["channels"]["Application email"]["sent"],1)


if __name__ == "__main__":
    unittest.main()
