"""Local-only checks for discovery, reservations, and form assistance."""

from contextlib import nullcontext
import hashlib
import time
from io import BytesIO
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from zipfile import ZipFile

import jobs
import application_server
import candidate
import employers
import mailer
import openings
import portal
import study
import tracker
from test_orbit import memory


GREENHOUSE = "https://job-boards.greenhouse.io/zscaler/jobs/5267221007"
ASHBY = "https://jobs.ashbyhq.com/handshake/2fb1a992-f512-43ed-bce3-28027b0e53cf"


class Automation(unittest.TestCase):
    def setUp(self):
        self.db = memory()
        self.addCleanup(self.db.close)
        self.db.executescript(openings.TABLES)
        self.storage = Mock()
        self.storage.connect.side_effect = lambda **kwargs:nullcontext(self.db)

    def add(self, url=GREENHOUSE, **data):
        return jobs.save_job(self.db,dict(action="add",company="Zscaler",title="Software Engineer II",
                                          location="Bengaluru",url=url,**data))

    def change(self, job, action, **data):
        return jobs.save_job(self.db,dict(id=job["id"],version=job["version"],action=action,**data))

    def test_registry_is_local_only_and_retired_boards_leave_history_intact(self):
        archive = BytesIO()
        url = "https://job-boards.greenhouse.io/razorpaysoftwareprivatelimited"
        manual = "https://visa.wd5.myworkdayjobs.com/en-US/VisaCareers"
        with ZipFile(archive,"w") as files:
            files.comment = b"a"*40
            def board(name,ats,token,link,retired=False):
                return json.dumps(dict(name=name,ats=ats,board=token,careers_url=link,retired=retired,contribution="external"))
            base = "career-ops-main/employers/boards/"
            files.writestr(base+"greenhouse/r.ndjson","\n".join([
                board("Razorpay\u200b","greenhouse","razorpaysoftwareprivatelimited",url),
                board("Inactive","greenhouse","old",url.rsplit("/",1)[0]+"/old",True),
                board("Wrong host","greenhouse","wrong","https://example.org/wrong"),
                board("Private","greenhouse","local","https://test.local/wrong"),
                board("Private","greenhouse","hidden","https://127.0.0.1/hidden"),
                board("Unexpected","lever","lever","https://jobs.lever.co/lever")]))
            files.writestr(base+"workday/v.ndjson",board("Visa","workday","visa",manual))
            files.writestr("tests/"+base+"lever/h.ndjson",board("Ignored","lever","fake","https://jobs.lever.co/fake"))
        self.add()
        def run(action,address=""):
            return openings.change_boards(self.storage,dict(action=action,url=address))["updated"]
        def search(query):
            return employers.search(self.db,query,openings.sources(self.db))
        with patch("openings.read",return_value=archive.getvalue()) as get:
            self.assertTrue(run("sync"))
            self.assertFalse(run("sync"))
            self.assertEqual((search("")["total"],search("")["scannable"]),(3,1))
            self.assertFalse(search("Inactive")["boards"])
            self.assertFalse(search("Visa")["boards"][0]["canFollow"])
            self.assertTrue(search("RAZOR")["boards"][0]["canFollow"])
            for unsupported in (manual,"https://example.org/wrong","https://jobs.lever.co/fake",None):
                with self.assertRaises(ValueError):
                    run("follow",unsupported)
            self.assertTrue(run("follow",url))
            get.assert_called_once_with(employers.ARCHIVE)
        selected, = search("")["boards"]
        self.assertEqual((selected["company"],selected["tracked"],selected["followed"]),("Razorpay",True,1))
        token = selected["token"]
        with self.assertRaises(ValueError):
            run("follow",url)
        self.db.execute("INSERT INTO feeds VALUES (?,?,1,0)",(token,study.now()))
        self.assertTrue(run("unfollow",url))
        self.assertFalse(search("")["boards"])
        self.assertFalse(self.db.execute("SELECT * FROM feeds WHERE board=?",(token,)).fetchall())
        run("follow",url)
        revision,records = employers.parse_archive(archive.getvalue())
        employers.replace(self.db,revision,records)
        self.assertEqual(len(search("")["boards"]),1)
        employers.replace(self.db,"b"*40,[(*r[:5],True,*r[6:]) if r[0]==url else r for r in records])
        self.assertFalse(search("razor")["boards"])
        self.assertNotIn(("greenhouse",token),openings.sources(self.db))
        self.assertEqual(self.db.execute("SELECT url FROM jobs").fetchone()[0],GREENHOUSE)
        with self.assertRaises(ValueError):
            employers.parse_archive(b"not a zip")

    def test_sources_and_canonical_requisitions(self):
        self.add("https://jobs.lever.co/100ms/aaabbb?source=job")
        self.add("https://jobs.ashbyhq.com/abnormal.ai/aaabbb/application")
        self.add("https://jobs.lever.co.evil.example/unsafe/aaabbb")
        self.add("https://jobs.lever.co/unsafe%2fpath/aaabbb")
        sources = openings.sources(self.db)
        self.assertIn(("lever","100ms"),sources)
        self.assertIn(("ashby","abnormal.ai"),sources)
        self.assertNotIn("unsafe",str(sources))
        for left,right in [
            (GREENHOUSE+"?ref=z",GREENHOUSE.replace("job-boards","boards")+"#app"),
            (ASHBY, ASHBY+"/application?source=mail"),
            ("https://jobs.lever.co/100ms/aaabbb","https://jobs.lever.co/100ms/aaabbb/apply"),
            ("https://jobs.smartrecruiters.com/ixigo/1234-front-end","https://jobs.smartrecruiters.com/ixigo/1234"),
            ("https://in.linkedin.com/jobs/view/1234","https://www.linkedin.com/jobs/search/?currentJobId=1234"),
            ("https://www.amazon.jobs/en/jobs/10634074/azai-sde-ii","https://amazon.jobs/jobs/10634074"),
            ("https://atoz.amazon/en-us/jobs/job/10634074","https://amazon.jobs/en/jobs/10634074/azai-sde-ii"),
            ("https://wellfound.com/jobs/4544645-backend-engineer","https://wellfound.com/jobs/4544645"),
            ("https://careers.americanexpress.com/en/sites/CX_1/job/26017802/",
             "https://careers.americanexpress.com/jobs/26017802?source=jobs"),
            ("https://apply.workable.com/crewai/j/4ECF2B97E3/","https://apply.workable.com/crewai/j/4ECF2B97E3/apply/"),
            ("https://adobe.wd5.myworkdayjobs.com/en-US/ext/job/Noida/Engineer_R100",
             "https://adobe.wd5.myworkdayjobs.com/ext/job/Noida/Developer_R100/apply")]:
            self.assertEqual(jobs.listing_key(left),jobs.listing_key(right),left)
        self.assertNotEqual(jobs.listing_key(ASHBY),jobs.listing_key(ASHBY.replace("handshake","openai")))
        with self.assertRaisesRegex(ValueError,"already"):
            self.add("https://jobs.lever.co/100ms/aaabbb/apply")
        self.add("https://www.mongodb.com/careers/job/?gh_jid=8333589")
        with self.assertRaisesRegex(ValueError,"already"):
            self.add("https://job-boards.greenhouse.io/mongodb/jobs/8333589")

    def test_one_rate_limit_pauses_provider_across_refreshes(self):
        instant = "2026-12-23T13:50:00+05:30"
        failure = HTTPError("https://api.lever.co",429,"Slow down",{"Retry-After":"7200"},None)
        self.addCleanup(failure.close)
        with patch.object(openings,"BOARDS",{"lever":["100ms","Paytm"]}),patch.object(openings,"now",return_value=instant), \
             patch.object(openings,"fetch",side_effect=failure) as remote:
            openings.refresh(self.storage)
            openings.refresh(self.storage)
            remote.assert_called_once_with(("lever","100ms"),None)
            results = openings.feed_status(self.db)
            self.assertEqual(len(results),2)
            self.assertEqual({s["retry_at"] for s in results},{"2026-12-23T15:50:00+05:30"})
            self.assertTrue(all(s["reason"]=="Rate limit" for s in results))
        with patch.object(openings,"now",return_value=instant):
            with HTTPError("",503,"Busy",{"Retry-After":"Wed, 23 Dec 2026 12:00:00 GMT"},None) as busy:
                openings.pause(self.db,"smart","Freshworks",busy)
            self.assertEqual(self.db.execute("SELECT retry_at FROM feed_limits WHERE source='@smart'").fetchone()[0],
                             "2026-12-23T17:30:00+05:30")

    def test_success_status_challenge_stops_the_provider_and_preserves_other_cached_boards(self):
        self.db.execute("INSERT INTO feeds VALUES ('Paytm','2026-01-01',1,1)")
        url = "https://jobs.lever.co/paytm/software-engineer"
        self.db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (url,"Paytm","Paytm","SDE-2","India",url,"","3 years of experience","",None,None))
        response = BytesIO(b"  <!DOCTYPE html><h1>Verify you are human</h1>")
        response.headers = {}
        with patch.object(openings,"BOARDS",{"lever":["100ms","Paytm"]}),patch("openings.build_opener") as client:
            client.return_value.open.return_value = response
            openings.refresh(self.storage)
            openings.refresh(self.storage)
            client.return_value.open.assert_called_once()
            feed = openings.available(self.db)
        cached, = feed["openings"]
        self.assertTrue(cached["sourcePaused"])
        self.assertFalse(cached["priority"])
        with self.assertRaisesRegex(ValueError,"paused or stale"):
            openings.shortlist(self.db,url,reserve=True)
        self.assertTrue(all(f["reason"]=="Access denied" for f in feed["feeds"]))
        self.assertIsNone(openings.FeedRedirects().redirect_request(
            Mock(full_url=GREENHOUSE),None,302,"Moved",{},"https://external.example/retry"))

    def test_scopes_required_years_and_repeated_listings(self):
        self.db.execute("INSERT INTO feeds VALUES('handshake',?,1,5)",(study.now(),))
        for n,(title,location,years) in enumerate([
            ("Member of Technical Staff II","India",3),("Staff Software Engineer","Gurugram",3),
            ("AI Engineer","Remote · United States",2),("Senior Software Engineer","India",4),
            ("SDE-3","Remote · Worldwide",3)]):
            role = openings.screen("Handshake",title,location,ASHBY+str(n),study.today().isoformat(),
                                   f"{years}+ years of software development experience. Build Python and React services.",worldwide=True)
            self.db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",(role[3],"handshake",*role))
        rows = openings.available(self.db,skills={"Python","React","Java"})["openings"]
        self.assertEqual(len(rows),3)
        self.assertTrue(rows[0]["priority"] and rows[0]["level"] and not rows[0]["stretch"])
        self.assertEqual(rows[0]["skills"],["Python","React"])
        self.assertEqual([r["stretch"] for r in rows],[False,True,True])
        self.assertEqual(len(openings.available(self.db,"world")["openings"]),5)
        self.assertEqual([r["title"] for r in openings.available(self.db,"remote")["openings"]],["SDE-3"])
        self.db.execute("INSERT INTO listing_info VALUES(?,?,1)",(ASHBY+"0","expired"))
        self.assertEqual(len(openings.available(self.db)["openings"]),2)
        with self.assertRaisesRegex(ValueError,"Refresh"):
            openings.shortlist(self.db,ASHBY+"0")

    def test_specialty_experience_is_not_general_development(self):
        self.db.execute("INSERT INTO feeds VALUES ('zscaler',?,1,3)",(study.now(),))
        for n,requirement in enumerate(["3+ years of professional software development experience.",
                                        "3 years of experience. 1 year of ML infrastructure.",
                                        "2–4 years of hands-on experience in model evaluations."]):
            row = openings.screen("\u200eZscaler","Software Engineer II","Pune",GREENHOUSE+str(n),
                                  study.today().isoformat(),requirement)
            self.db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",(row[3],"zscaler",*row))
        first, = openings.available(self.db)["openings"]
        self.assertEqual((first["company"],first["minimum"],first["priority"]),("Zscaler",3,True))
        others = first["alternatives"]
        self.assertEqual(len(others),2)
        self.assertTrue(all(h["checkTenure"] and not h["priority"] for h in others))
        self.assertTrue(any("ML infrastructure" in h["requirement"] and h["minimum"]==3 for h in others))

    def test_bounded_detail_checks_rank_target_roles_and_reuse_the_result(self):
        db = self.db
        db.execute("INSERT INTO feeds VALUES('SopraSteria1',?,1,3)",(study.now(),))
        site = "https://jobs.smartrecruiters.com/SopraSteria1/"
        for n,title,place in [(1,"DevOps Engineer","Gurugram"),(2,"Full Stack Developer (Python, AWS & React)","Bengaluru"),
                              (3,"Software Engineer II","Paris")]:
            url = site+str(n)
            db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (url,"SopraSteria1","Sopra Steria",title,place,url,study.today().isoformat(),"","",None,None))
        def fetch(url):
            return dict(id=url.rsplit("/",1)[-1],jobAd=dict(sections=dict(
                         qualifications=dict(text="8–9 years of overall software development experience."))))
        with patch("openings.read",side_effect=fetch) as get:
            self.assertEqual(openings.fill_details(self.storage,1,openings.skill_pattern({"Python","AWS","React"})),1)
            get.assert_called_once_with("https://api.smartrecruiters.com/v1/companies/SopraSteria1/postings/2")
            self.assertTrue(any(h["stretch"] and h["minimum"]==8 for h in openings.available(db)["openings"]))
            self.assertIn("8–9 years",openings.requirements(self.storage,site+"3")["requirement"])
            openings.requirements(self.storage,site+"3")
            for invalid in [None,"https://untrusted.example/a",site+"fake"]:
                with self.assertRaises(ValueError):
                    openings.requirements(self.storage,invalid)
            jobs.save_job(db,dict(action="pause_employer",company="Sopra Steria",detail="Check limit"))
            with self.assertRaises(ValueError):
                openings.requirements(self.storage,site+"1")
            self.assertEqual(get.call_count,2)

    def test_expired_smart_listing_disappears_without_deleting_saved_work(self):
        url = "https://jobs.smartrecruiters.com/SopraSteria1/744000167367239"
        self.db.execute("INSERT INTO feeds VALUES('SopraSteria1',?,1,1)",(study.now(),))
        self.db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (url,"SopraSteria1","Sopra Steria","Full Stack Developer","Bengaluru",url,"","","",None,None))
        saved = openings.shortlist(self.db,url)
        with HTTPError(url,410,"Gone",{},None) as error,patch("openings.read",side_effect=error) as get:
            for _ in range(2):
                with self.assertRaisesRegex(ValueError,"Listing unavailable"):
                    openings.requirements(self.storage,url)
            self.assertEqual(get.call_count,1)
        self.assertEqual(self.db.execute("SELECT found FROM feeds").fetchone()[0],0)
        self.assertEqual(jobs.card(self.db,saved["id"])["stage"],"Shortlisted")

    def test_use_public_names_without_losing_local_holds(self):
        careers = "https://jobs.lever.co/"
        employers.replace(self.db,"a"*40,[(careers+t,name,"lever",t,"lever",0,"test",name.casefold())
            for t,name in [("brillio-2","Brillio"),("payugpo","PayU GPO"),("zscaler","Zscaler Careers")]])
        self.add(careers+"zscaler/another")
        for name in ("Zscaler","payugpo"):
            jobs.save_job(self.db,dict(action="pause_employer",company=name,detail="Review on portal"))
        def listing(url):
            return [dict(text="Software Engineer II",categories=dict(location="Gurugram"),
                         hostedUrl=careers+url.split("?")[0].split("/")[-1]+"/opening")]
        with patch("openings.BOARDS",{"lever":["brillio-2","payugpo"]}),patch("openings.read",side_effect=listing):
            openings.refresh(self.storage)
            hits = openings.available(self.db)["openings"]
            self.assertEqual({h["company"]:bool(h["pause"]) for h in hits},
                             {"Brillio":False,"payugpo":True,"Zscaler":True})

    def test_secondary_location_and_remote_feed_contracts(self):
        job = dict(text="SDE2",categories=dict(location="Boston",allLocations=["Boston","Pune"]),
                   workplaceType="remote",hostedUrl="https://jobs.lever.co/100ms/123")
        with patch("openings.read",return_value=[job]):
            _,(item,) = openings.fetch(("lever","100ms"))
            self.assertEqual(item[2],"Remote · Pune / Boston")
        url = "https://himalayas.app/companies/gitlab/jobs/ai?utm_source=api"
        item = dict(companyName="GitLab",guid="gh",title="AI Engineer",locationRestrictions=["India"],
                    applicationLink=url,pubDate=1797992575,expiryDate=1803176574,description="Build ML tools.")
        with patch("openings.read",return_value={"jobs":[item,item]}) as read:
            _,(result,) = openings.fetch(("himalayas","Himalayas"))
            self.assertEqual((result[3],result[-1]),(url,1803176574))
            self.assertEqual(read.call_count,4)
        with patch("openings.read",return_value={"jobs":[dict(company_name="Tether",url="https://remotive.com/remote-jobs/test",
                publication_date="2026-12-23",candidate_required_location="Worldwide",title="SDE-2",description="Build APIs.")] }):
            _,(result,) = openings.fetch(("remotive","Remotive"))
            self.assertEqual(result[2],"Remote · Worldwide")
        job = dict(id=456,companyName="GitLab",jobTitle="AI Engineer",jobGeo="Anywhere",
                   url="https://jobicy.com/jobs/456",expiryDate="2027-03-10T12:00:00Z",
                   pubDate="2026-12-23",jobDescription="3 years of development experience.")
        with patch("openings.read",return_value={"jobs":[job]}):
            _,(result,) = openings.fetch(("jobicy","Jobicy"))
            self.assertEqual(result[2],"Remote · Worldwide")
            self.assertGreater(result[-1],0)

    def test_discovery_listings_need_a_verified_employer_link(self):
        for site,source in jobs.LEAD_SITES.items():
            job = self.add("https://"+site+"/jobs/ai-engineer")
            self.assertEqual(job["discovery"],source)
            with self.assertRaisesRegex(ValueError,"direct posting"):
                self.change(job,"reserve",owner="Daily")
            with self.assertRaisesRegex(ValueError,"direct posting"):
                self.change(job,"draft",subject="Application")
        self.assertFalse(self.add()["discovery"])

    def test_public_xml_uses_the_careers_link_and_expiring_secondary_location(self):
        url = "https://infoprolearning.recruitee.com/o/ai-developer"
        self.assertEqual(jobs.listing_key(url),jobs.listing_key(url+"/c/new?source=jobs"))
        self.assertIsNone(jobs.board_post("https://jobs.recruitee.com.example/o/developer"))
        self.assertIsNone(jobs.board_post("https://careers.other.recruitee.com/o/developer"))
        xml = f"""<?xml version="1.0" encoding="UTF-8"?>
           <offers><offer><company_name>Infopro Learning</company_name><title>AI Developer</title>
           <remote>true</remote><locations>
           <location><city>Berlin</city><country>Germany</country></location>
           <location><city>Noida</city><country>Indien</country><country_code>IN</country_code></location>
           </locations><careers_url>{url}</careers_url><published_at>2026-12-22 00:00:00 UTC</published_at>
           <close_at>2026-12-31 00:00:00 UTC</close_at>
           <mailbox_email>unused@example.org</mailbox_email><requirements>3 years of software development experience</requirements>
           </offer><offer><employment_type_code>internship</employment_type_code></offer></offers>"""
        with patch("openings.build_opener") as client:
            def response(body):
                value = BytesIO(body.encode())
                value.headers = {}
                client.return_value.open.return_value = value
            response(xml)
            _,(item,) = openings.fetch(("recruitee","infoprolearning"))
            self.assertEqual(client.return_value.open.call_args.args[0].full_url,
                             "https://infoprolearning.recruitee.com/api/feeds/offers.xml")
            self.assertEqual(item[2:5],("Remote · Noida, India / Berlin, Germany",url,"2026-12-22"))
            self.assertEqual(item[-1],openings.datetime.fromisoformat("2026-12-31T00:00:00Z").timestamp())
            self.assertNotIn("unused",str(item))
            response('<?xml version="1.0"?><!DOCTYPE offers><offers/>')
            with self.assertRaisesRegex(ValueError,"XML"):
                openings.fetch(("recruitee","infoprolearning"))
            with self.assertRaisesRegex(ValueError,"subdomain"):
                openings.fetch(("recruitee","wrong.host"))

    def test_new_direct_listing_precedes_old_listing_and_queue_avoids_pending_employer(self):
        db = self.db
        db.execute("INSERT INTO feeds VALUES ('zscaler',?,1,2)",(study.now(),))
        for code,place,day in [(1,"Delhi","2024-01-02"),(2,"Pune",study.today().isoformat())]:
            url = GREENHOUSE+str(code)
            db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (url,"zscaler","Zscaler","Software Engineer II",place,url,day,"3 years of experience","",None,None))
        feed = openings.available(db)
        first, = feed["openings"]
        self.assertEqual(first["location"],"Pune")
        self.assertEqual(first["alternatives"][0]["location"],"Delhi")
        self.assertTrue(first["priority"])
        self.assertFalse(first["alternatives"][0]["priority"])
        self.change(self.add(),"stage",stage="On hold",detail="Needs verification",reason="Human verification")
        with patch("portal.orbit",side_effect=[feed,jobs.pipeline(db)]),patch("builtins.print") as output:
            portal.queue(False,10)
            self.assertNotIn(GREENHOUSE,str(output.call_args_list))

    def test_match_beyond_the_excerpt_and_drop_retired_skills_and_listings(self):
        role = dict(text="Backend Engineer",categories=dict(location="Gurugram"),createdAt=int(time.time()*1000),
                    hostedUrl="https://jobs.lever.co/paytm/software-engineer",
                    descriptionPlain="Build payment services. 3 years of software development experience. "
                                     "Core stack includes FASTAPI, PostgreSQL and Reactivity.")
        terms = {"FastAPI","PostgreSQL","React","SQL"}
        with patch("openings.BOARDS",{"lever":["Paytm"]}),patch("candidate.skills",return_value=terms), \
             patch("openings.read",side_effect=[[role],[]]) as fetch:
            openings.refresh(self.storage)
            row, = openings.available(self.db,skills=terms)["openings"]
            self.assertNotIn("FastAPI",row["summary"])
            self.assertEqual(row["skills"],["FastAPI","PostgreSQL"])
            self.assertTrue(row["priority"])
            self.assertFalse(openings.available(self.db,skills={"React"})["openings"][0]["skills"])
            self.assertFalse(openings.available(self.db)["openings"][0]["priority"])
            self.assertEqual(fetch.call_args.args[0],"https://api.lever.co/v0/postings/paytm?mode=json")
            self.db.execute("UPDATE feeds SET checked=''")
            openings.refresh(self.storage)
            self.assertFalse(self.db.execute("SELECT * FROM posting_skills").fetchall())

    def test_question_check_cache_validation_and_closed_form(self):
        db = self.db
        db.execute("INSERT INTO feeds VALUES('zscaler',?,1,1)",(study.now(),))
        db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (GREENHOUSE,"zscaler","Zscaler","AI Engineer","India",GREENHOUSE,"","","",None,None))
        db.execute("INSERT INTO listing_info VALUES(?,?,NULL)",(GREENHOUSE,"5267221007"))
        data = dict(id=5267221007,questions=[dict(label="First Name",required=True),
            dict(label="Resume",fields=[dict(type="input_file")],required=True)],
            location_questions=[dict(label="Longitude",fields=[dict(type="input_hidden")],required=True)],
            demographic_questions={"questions":[dict(label="Voluntary disclosure")]},
            data_compliance=[dict(requires_processing_consent=True)])
        with patch("openings.read",return_value=data) as get:
            with self.assertRaises(ValueError):
                openings.check_form(self.storage,"http://localhost/")
            result = openings.check_form(self.storage,GREENHOUSE)
            self.assertEqual([r["kind"] for r in result["fields"]],["Answer","File","Personal choice","Consent"])
            self.assertEqual(openings.check_form(self.storage,GREENHOUSE),result)
            get.assert_called_once_with("https://boards-api.greenhouse.io/v1/boards/zscaler/jobs/5267221007?questions=true")
        db.execute("DELETE FROM form_checks")
        with HTTPError("",404,"Removed",{},None) as error,patch("openings.read",side_effect=error):
            self.assertIn("no longer",openings.check_form(self.storage,GREENHOUSE)["issue"])
            self.assertFalse(openings.available(db)["openings"])

    def test_exclusive_claim_does_not_count_and_cannot_be_silently_replayed(self):
        job = self.add()
        claim = self.change(job,"reserve",owner="Daily")
        with self.assertRaisesRegex(ValueError,"changed"):
            self.change(job,"reserve",owner="Personal")
        with self.assertRaisesRegex(ValueError,"owns"):
            self.change(claim,"reserve",owner="Personal")
        with self.assertRaisesRegex(ValueError,"hold"):
            self.change(claim,"draft",body="second application")
        with self.assertRaisesRegex(ValueError,"reviewer"):
            self.change(claim,"intent",owner="Personal",reviewed=True)
        state = jobs.pipeline(self.db)
        self.assertEqual((state["available"]["applications"],state["counts"]["applications"]),(29,0))
        pending = self.change(claim,"intent",owner="Daily",reviewed=True)
        self.assertTrue(pending["pending"])
        with self.assertRaises(ValueError):
            self.change(pending,"intent",owner="Daily",reviewed=True)
        with self.assertRaises(ValueError):
            self.change(pending,"release_form",owner="Daily",unsent=True)
        held = self.change(pending,"stage",stage="Check delivery",detail="No confirmation after clicking.")
        self.assertTrue(held["blocked"])
        self.assertFalse(held["owner"])
        self.assertEqual(jobs.pipeline(self.db)["counts"]["applications"],0)
        with self.assertRaises(ValueError):
            self.change(held,"reserve",owner="Daily")
        self.change(held,"stage",stage="Applied",detail="Employer confirmation received.")
        self.assertEqual(jobs.pipeline(self.db)["counts"]["applications"],1)

    def test_hold_and_duplicate_route_and_budget(self):
        job = self.add()
        with patch.dict(jobs.TARGETS,applications=0),self.assertRaisesRegex(ValueError,"slots"):
            self.change(job,"reserve",owner="Daily")
        claimed = self.change(job,"reserve",owner="Daily")
        released = self.change(claimed,"release_form",owner="Daily",unsent=True)
        self.assertFalse(released["owner"])
        held = self.change(released,"stage",stage="On hold",reason="Human verification",detail="Requires CAPTCHA")
        self.assertEqual(jobs.action_for(held,study.today().isoformat())[1],"Human verification")
        with self.assertRaisesRegex(ValueError,"hold"):
            self.change(held,"reserve",owner="Personal")
        alternate = self.add(GREENHOUSE+"?ref=search",purpose="Cold email")
        draft = self.change(alternate,"draft",recipient="jobs@example.org",verified=True,subject="Question",body="Hello")
        with self.assertRaisesRegex(ValueError,"previous attempt"):
            jobs.prepare_batch(self.db,dict(limit=1,drafts=[dict(draft,verified=True)]))

    def test_employer_pause_applies_to_both_routes_and_requires_explicit_release(self):
        first = self.add()
        second = self.add(GREENHOUSE+"1")
        draft = self.change(second,"draft",recipient="hiring@example.org",verified=True,subject="Role",body="Hello")
        self.change(first,"stage",stage="On hold",reason="Site limit",detail="Application limit reached")
        paused = jobs.pipeline(self.db)["pauses"][0]
        self.assertFalse(jobs.card(self.db,second["id"])["ready"])
        with self.assertRaisesRegex(ValueError,"review"):
            jobs.prepare_batch(self.db,dict(limit=1,drafts=[dict(draft,verified=True)]))
        third = self.add(GREENHOUSE+"2")
        with self.assertRaisesRegex(ValueError,"hold"):
            self.change(third,"reserve",owner="Daily")
        with self.assertRaisesRegex(ValueError,"changed"):
            jobs.save_job(self.db,dict(action="resume_employer",company="Zscaler",changed="old"))
        jobs.save_job(self.db,dict(action="resume_employer",**paused))
        self.assertTrue(jobs.card(self.db,second["id"])["ready"])
        self.assertTrue(self.change(third,"reserve",owner="Daily")["owner"])

    def test_legacy_hold_group_is_a_hint_only(self):
        job = self.add()
        note = "Not submitted. The application limit was reached."
        held = self.change(job,"stage",stage="On hold",detail=note)
        self.assertEqual(held["holdReason"],"Site limit")
        self.assertEqual(held["last_detail"],note)
        self.assertIsNone(held["stop"])
        self.assertFalse(jobs.pipeline(self.db)["pauses"])
        self.assertTrue(self.change(self.add(GREENHOUSE+"2"),"reserve",owner="Daily")["owner"])

    def test_portal_qualification_uncertainty_does_not_create_a_delivery_attempt(self):
        day = study.today().isoformat()
        cases = [
            ("Not submitted. Experience unconfirmed.", "On hold"),
            ("Experience unconfirmed. Not submitted.", "On hold"),
            ("**Not yet submitted.** Eligibility unverified.", "On hold"),
            ("Unsubmitted. Location uncertain.", "On hold"),
            ("Form started. Not submitted. Eligibility unconfirmed.", "Form started"),
            ("Not submitted. Applications have closed.", "Closed"),
            ("Submission unconfirmed after clicking Submit.", "Check delivery"),
            ("No receipt. Not submitted again.", "Check delivery"),
            ("Not submitted again. Submission unconfirmed.", "Check delivery"),
            ("Not submitted again.", "On hold"),
            ("Submitted. Receipt confirmed.", "Applied"),
        ]
        for i,(note,expected) in enumerate(cases):
            with self.subTest(note=note):
                url = GREENHOUSE+str(i)
                row = {"Employer":"Zscaler","Role":"Software Engineer II · Bangalore","Status":note+" [Posting]("+url+")"}
                tracker.import_portal(self.db,row,day,{})
                job = jobs.card(self.db,jobs.existing(self.db,url,"Application")["id"])
                self.assertEqual(job["stage"],expected)
                self.assertEqual(bool(job["blocked"]),expected in ("Applied","Check delivery"))
        self.assertEqual(jobs.pipeline(self.db)["counts"]["applications"],1)

    def test_cold_email_hold_and_an_uncertain_first_attempt_are_distinct(self):
        for i,(note,expected) in enumerate((
            ("Not yet sent. Team unverified.", "On hold"),
            ("Delivery uncertain. Not sent again.", "Check delivery"),
        )):
            url = GREENHOUSE+str(i)
            row = {"Employer and purpose":"Zscaler · Hiring inquiry","Location":"Bangalore",
                   "Posting or recruiting source":"[Posting]("+url+")","Status and evidence":note}
            tracker.import_outreach(self.db,row,"",study.today().isoformat(),{})
            job = jobs.card(self.db,jobs.existing(self.db,url,"Cold email")["id"])
            self.assertEqual(job["stage"],expected)
        self.assertEqual(jobs.pipeline(self.db)["counts"]["cold"],0)

    def test_bounce_evidence_and_manual_recipient_check_are_idempotent(self):
        row = {"Employer and purpose":"Zscaler · Software Engineer II","Recipient":"hiring@example.org",
               "Posting or recruiting source":"[Posting]("+GREENHOUSE+")","Location":"Bangalore",
               "Status and evidence":"Application failed · excluded · [Sent](https://example.org/sent) · "
                                     "[550 5.1.1 unknown recipient](https://example.org/receipt)"}
        for _ in range(2):
            tracker.import_outreach(self.db,row,"",study.today().isoformat(),{})
        data = jobs.pipeline(self.db)
        self.assertEqual((data["counts"]["applications"],data["counts"]["failed"]),(0,1))
        self.assertEqual(len(data["events"]),2)
        self.assertIn("550 5.1.1",data["jobs"][0]["last_detail"])
        self.assertEqual(data["campaign"]["channels"]["Application email"]["failed"],1)
        with patch("portal.orbit",return_value=data) as local,patch("builtins.print") as display:
            with self.assertRaisesRegex(ValueError,"failed"):
                portal.check_recipient(ASHBY,"Handshake",True,"Hiring@example.org")
            with self.assertRaisesRegex(ValueError,"Posting"):
                portal.check_recipient(GREENHOUSE.replace("job-boards","boards"),"Zscaler",False,"new@example.org")
            portal.check_recipient(ASHBY,"Handshake",False,"new@example.org")
            local.assert_called_with("jobs")
            self.assertNotIn("new@example.org",str(display.call_args))
            data["available"]["applications"]=0
            with self.assertRaisesRegex(ValueError,"slots"):
                portal.check_recipient(ASHBY,"Handshake",False,"new@example.org")
            data["pauses"]=[{"company":"Handshake"}]
            with self.assertRaisesRegex(ValueError,"paused"):
                portal.check_recipient(ASHBY,"handshake",True,"new@example.org")

    def test_recipient_requires_exact_visible_address_on_the_same_open_source(self):
        account = "hiring@example.org"
        state = dict(url=ASHBY,text="Applications to hiring@EXAMPLE.org.",fields=[])
        with patch("portal.orbit",return_value=jobs.pipeline(self.db)),patch("portal.browser_session") as session, \
             patch("builtins.print") as display:
            browser = session.return_value
            def check(**change):
                browser.run.return_value = dict(result=json.dumps(dict(state,**change)))
                portal.check_recipient(ASHBY,"Handshake",False,account,"tab")
            check()
            self.assertIn("Exact address found",str(display.call_args_list))
            browser.run.assert_called_once_with("eval","--expression",portal.INSPECT,"--page","tab","--expect-url",ASHBY)
            for change in [dict(url=GREENHOUSE),dict(challenge=True),dict(login=True),
                           dict(text="Apply online only. "+account),dict(text="No unsolicited applications. "+account),
                           dict(text="other-"+account),dict(text=account+".in")]:
                with self.assertRaises(ValueError):
                    check(**change)
            self.assertNotIn(account,str(browser.run.call_args_list)+str(display.call_args_list))

    @unittest.skipUnless((application_server.STATE_DIR/"guide.sqlite3").is_file(),"Build the guide index first")
    def test_local_cli_queue_atomic_claim_rollback_and_handoff(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tracker = root/"history.md"
            tracker.touch()
            with application_server.make_server(0,root,tracker=tracker) as app,patch.object(portal,"PORT",app.server_port):
                with app.storage.connect(write=True) as db:
                    db.execute("INSERT INTO feeds VALUES('zscaler',?,1,1)",(study.now(),))
                    db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                               (GREENHOUSE,"zscaler","Zscaler","Software Engineer II","India",GREENHOUSE,
                                study.today().isoformat(),"3+ years of software development experience","Build APIs",None,None))
                    db.execute("INSERT INTO listing_info VALUES(?,?,NULL)",(GREENHOUSE,"5267221007"))
                thread = threading.Thread(target=app.serve_forever,daemon=True)
                thread.start()
                def command(*args):
                    with patch("sys.argv",["portal.py",*args]),patch.dict("os.environ",ORCA_TERMINAL_HANDLE="Daily"), \
                            patch("builtins.print") as output:
                        portal.main()
                        return output
                try:
                    command("queue").assert_any_call(GREENHOUSE)
                    with patch("openings.read",return_value=dict(id=5267221007,questions=[
                            dict(label="Portfolio",required=False),dict(label="Work authorization",required=True)])):
                        result = command("questions",GREENHOUSE)
                        result.assert_called_once_with("Answer","·","Work authorization")
                    with patch.dict(jobs.TARGETS,applications=0),self.assertRaisesRegex(ValueError,"slots"):
                        command("reserve",GREENHOUSE,"--reviewed")
                    self.assertFalse(any(j["url"]==GREENHOUSE for j in portal.orbit("jobs")["jobs"]))
                    command("reserve",GREENHOUSE,"--reviewed")
                    job, = [j for j in portal.orbit("jobs")["jobs"] if j["url"]==GREENHOUSE]
                    self.assertEqual(job["owner"],"Daily")
                    with self.assertRaisesRegex(ValueError,"already"):
                        command("reserve",GREENHOUSE,"--reviewed")
                    command("hold",job["id"],"--reason","Sign-in","--detail","Requires a personal sign-in")
                    state = portal.orbit("jobs")
                    held, = [j for j in state["jobs"] if j["id"]==job["id"]]
                    self.assertEqual((held["owner"],held["stage"],held["stop"]),(None,"On hold","Sign-in"))
                    self.assertEqual(state["counts"]["applications"],0)
                finally:
                    app.shutdown()
                    thread.join()

    def test_attachment_hash_and_unverified_replacement(self):
        with tempfile.TemporaryDirectory() as folder:
            tracker = Path(folder)/"tracker.md"
            path = Path(folder)/"approved.pdf"
            approved = b"%PDF-approved"
            digest = hashlib.sha256(approved).hexdigest()
            tracker.write_text(f"- `approved.pdf` · 13 bytes · SHA-256 `{digest}`\n")
            self.assertEqual(mailer.check_attachment(tracker,path,approved),digest)
            with self.assertRaisesRegex(ValueError,"approved"):
                mailer.check_attachment(tracker,path,b"%PDF-replaced")
            with self.assertRaises(ValueError):
                mailer.check_attachment(tracker,Path("other.pdf"),approved)

    def test_only_approved_contact_fields_for_the_actual_sender(self):
        lines = ["Ada Lovelace","Gurugram | +91 0000000000 | local@example.org",
                 "github.com/example | linkedin.com/in/example | https://example.org"]
        with patch("candidate.Composer") as profile,patch("candidate.resume_text",return_value=lines):
            profile.return_value.account = "local@example.org"
            data = candidate.contact(None,None)
            self.assertEqual(data["first name"],"Ada")
            self.assertEqual(data["github"],"https://github.com/example")
            self.assertNotIn("address",data)
            fields = [dict(kind="Answer",label="Email *"), dict(kind="Personal choice",label="Email"),
                      dict(kind="Answer",label="Referral Email")]
            candidate.mark_contacts(self.storage,fields)
            self.assertEqual([f["kind"] for f in fields],["Contact","Personal choice","Answer"])
            self.assertNotIn("local@example.org",repr(fields))
            profile.return_value.account = "other@example.org"
            with self.assertRaisesRegex(ValueError,"sender"):
                candidate.contact(None,None)
            fields = [dict(kind="Answer",label="Email")]
            candidate.mark_contacts(self.storage,fields)
            self.assertEqual(fields[0]["kind"],"Answer")


class Forms(unittest.TestCase):
    def setUp(self):
        self.email = dict(id="email",label="Email *",type="email",empty=True,required=True,writable=True)
        self.profile = {"email":"local@example.org"}
        self.state = dict(fields=[self.email],text="Application form",url=GREENHOUSE)

    def test_blockers_and_required_unknown_never_fill(self):
        self.assertIsNone(jobs.form_signal("No AI experience required."))
        for text in ("Please review the NDA and indicate your agreement by typing your full name below",
                     "Your electronic signature","I acknowledge that I have read the privacy notice"):
            with self.subTest(text=text),patch("candidate.contact",return_value={"full name":"Private Name"}):
                info = [dict(kind="Answer",label=text)]
                candidate.mark_contacts(Mock(),info)
                self.assertIn(info[0]["kind"],("Consent","Candidate declaration"))
                field = dict(self.email,label="Full Name",type="text",id="name")
                self.assertEqual(portal.plan(dict(self.state,text=text,fields=[field]),{"full name":"Private Name"}),
                                 (info[0]["kind"],[],[]))
        for text,reason in [("Verify you are human","Human verification"),("Sign in to apply","Sign-in"),
                            ("Check reCAPTCHA","Human verification"),("Candidate consent is required","Consent"),
                            ("Login required","Sign-in"),("Personal data processing notice","Consent"),
                            ("No AI assistance in the application","No AI assistance"),
                            ("Please do not use generative AI to respond","No AI assistance"),
                            ("AI tools are prohibited","No AI assistance"),("Human Check required","Human verification"),
                            ("Too many requests","Site limit"),("I certify I completed this","Candidate declaration"),
                            ("Start the assessment","Assessment"),("File too large","File upload"),
                            ("Already applied","Duplicate"),("Position has been filled","Closed posting"),
                            ("Sorry, the job you're looking for is not available","Closed posting"),
                            ("Verify you’re human","Human verification")]:
            self.assertEqual(portal.plan(dict(self.state,text=text),self.profile),(reason,[],[]))
        description = "Build workflows with human checkpoints, security checklists and restart the testbench."
        self.assertIsNone(portal.blocker(dict(self.state,text=description),form=False))
        self.assertEqual(portal.blocker(dict(self.state,text=description,challenge=True)),"Human verification")
        for change in [dict(id=""),dict(writable=False),dict(label="Salary"),dict(type="checkbox"),dict(label="Reference email")]:
            state = dict(self.state,fields=[dict(self.email,**change)])
            self.assertEqual(portal.plan(state,self.profile)[0],"Missing answer")
        self.assertEqual(portal.plan(dict(self.state,fields=[dict(self.email,empty=False)]),self.profile),("",[],[]))

    def test_fill_is_bound_to_one_url_job_and_fresh_form(self):
        browser = Mock()
        def page(data):
            return dict(result=json.dumps(data))
        job = dict(url=GREENHOUSE)
        browser.run.return_value = dict(result=ASHBY)
        with self.assertRaisesRegex(ValueError,"does not match"):
            portal.prepare(browser,"tab",job,self.profile,True,self.fail)
        for url in (ASHBY+"/confirmation","https://infoprolearning.recruitee.com/o/ai-developer"):
            browser.run.return_value = dict(result=url)
            with self.assertRaisesRegex(ValueError,"does not match"):
                portal.prepare(browser,"tab",dict(url=url),self.profile,True,self.fail)
        browser.run.reset_mock()
        browser.run.side_effect = [dict(result=GREENHOUSE),page(self.state),page(dict(self.state,challenge=True))]
        with self.assertRaisesRegex(ValueError,"changed"):
            portal.prepare(browser,"tab",job,self.profile,True,lambda:None)
        self.assertFalse(any(c.args[0]=="fill" for c in browser.run.call_args_list))
        browser.run.side_effect = [dict(result=GREENHOUSE),page(self.state),page(self.state),{},
                                   page(dict(self.state,fields=[dict(self.email,empty=False)]))]
        with patch("builtins.print"):
            self.assertTrue(portal.prepare(browser,"tab",job,self.profile,True,lambda:None))
        write, = [c for c in browser.run.call_args_list if c.args[0]=="fill"]
        self.assertEqual(write.args,("fill","--page","tab","--expect-url",GREENHOUSE,"--selector","#email","--value-stdin"))
        self.assertEqual(write.kwargs,{"stdin":"local@example.org"})
