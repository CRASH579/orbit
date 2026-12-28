// Browser regression test. Use a private, empty tracker and never contact employers.
const assert = require('node:assert/strict');
const {spawn,execFileSync} = require('node:child_process');
const {mkdtempSync, rmSync} = require('node:fs');
const {tmpdir} = require('node:os');
const {join} = require('node:path');
const {test} = require('node:test');
const {chromium} = require('playwright');

async function workspace(t,seed) {
  const folder=mkdtempSync(join(tmpdir(),'orbit-jobs-'));
  const app=spawn('.venv/bin/python',['-B','-c',seed,folder],{stdio:['ignore','pipe','inherit']});
  t.after(()=>{app.kill();rmSync(folder,{recursive:true,force:true});});
  const port=await new Promise((resolve,reject)=>{
    app.stdout.once('data',buffer=>resolve(Number(buffer)));
    app.once('error',reject);
    app.once('exit',()=>reject(new Error('Orbit could not start')));
  });
  const host='http://127.0.0.1:'+port;
  const browser=await chromium.launch();
  t.after(()=>browser.close());
  const page=await browser.newPage();
  page.setDefaultTimeout(4000);
  return {host,page};
}

test('Find, track, draft and review outcomes in Orbit Jobs', async t=>{
  const {host,page}=await workspace(t,`
from pathlib import Path
import sys
from application_server import make_server, openings, candidate, employers
from study import now, today
folder = Path(sys.argv[1])
tracker = folder / "tracker.md"
tracker.touch()
with make_server(0, folder, tracker=tracker) as server:
    def questions(url):
        if url=="https://api.smartrecruiters.com/v1/companies/SopraSteria1/postings/744000167367239":
            return {"id":"744000167367239","jobAd":{"sections":{"qualifications":{
                "text":"8–9 years of overall software development experience."}}}}
        assert url=="https://boards-api.greenhouse.io/v1/boards/mongodb/jobs/8415284?questions=true"
        return {"id":8415284,"questions":[{"label":"First Name","required":True},
                {"label":"Resume","required":True,"fields":[{"type":"input_file"}]},
                {"label":"Portfolio &lt;script&gt;","required":False}],
                "data_compliance":[{"requires_consent":True}]}
    openings.read = questions
    openings.BOARDS = {"greenhouse":["mongodb"],"smart":["SopraSteria1"]}
    candidate.contact = lambda folder,tracker: {"first name":"PrivateGivenName"}
    server.gmail.setup = lambda: {"sender":"personal@example.org", "resume":"résumé.pdf"}
    with server.storage.connect(write=True) as db:
        employers.replace(db,"a"*40,[
            ("https://job-boards.greenhouse.io/razorpaysoftwareprivatelimited","Razorpay","greenhouse",
             "razorpaysoftwareprivatelimited","greenhouse",0,"test","razorpay razorpaysoftwareprivatelimited"),
            ("https://visa.wd5.myworkdayjobs.com/en-US/VisaCareers","Visa","workday","visa","",0,"test","visa")])
        db.execute("INSERT INTO feeds VALUES ('mongodb',?,1,2)", (now(),))
        db.execute("INSERT INTO feeds VALUES ('SopraSteria1',?,1,1)",(now(),))
        target = "https://jobs.smartrecruiters.com/SopraSteria1/744000167367239"
        db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (target,'SopraSteria1','Sopra Steria','Full Stack Developer (Python, AWS & React)',
                    'Bengaluru',target,today().isoformat(),'','',None,None))
        for city, code in [('Gurugram',8221290),('Bengaluru',8415284)]:
            url = f"https://www.mongodb.com/careers/jobs/{code}"
            db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (url,'mongodb','MongoDB','Software Engineer 3',city,url,today().isoformat(),
                        '3 years of experience','Build cloud tools',None,None))
        db.execute("INSERT INTO listing_info VALUES(?, '8415284',NULL)",(url,))
        for title,place,code in [('SDE II','Remote · Worldwide',12345),('AI Engineer','New York',67890)]:
            role=f"https://www.mongodb.com/careers/jobs/{code}"
            db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (role,'mongodb','MongoDB',title,place,role,today().isoformat(),
                        '3 years of experience','Build cloud tools',None,None))
    print(server.server_port, flush=True)
    server.serve_forever()
`);
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>{
    const req=route.request();
    const path=new URL(req.url()).pathname;
    if (!req.url().startsWith(host+'/') || req.method()==='POST' && path!=='/api/jobs' &&
        !(path==='/api/employers' && ['follow','unfollow'].includes(req.postDataJSON().action)) &&
        !(path==='/api/openings' && ['shortlist','questions','requirements'].includes(req.postDataJSON().action))) {
      errors.push('Unexpected request '+req.url());
      return route.abort();
    }
    return route.continue();
  });
  const click=selector=>page.locator(selector).click();
  const fill=(name,value)=>page.locator('#dialog [name='+name+']').fill(value);
  const search=term=>page.locator('#job-search').fill(term);
  await page.goto(host+'/#jobs');
  await page.locator('.job-hub').waitFor();
  assert.equal(await page.locator('body').evaluate(el=>getComputedStyle(el).colorScheme),'dark');
  assert.equal(await page.locator('#add-job').evaluate(el=>getComputedStyle(el).borderRadius),'0px');
  await click('#find-jobs');
  await search('Sopra Steria');
  await click('[data-requirements]');
  await page.locator('#dialog').filter({hasText:'8–9 years'}).waitFor();
  await click('#dialog [data-close]');
  await click('#clear-jobs');
  await click('#more-filters');
  await click('[name=stretch]');
  await search('Sopra Steria');
  await page.locator('.role-head').filter({hasText:'Stretch'}).waitFor();
  assert.equal(await page.locator('[data-requirements]').count(),0);
  await search('');
  await click('[name=stretch]');
  await page.selectOption('[name=scope]','remote');
  await page.locator('.role-head h2').filter({hasText:'SDE II'}).waitFor();
  assert.match(await page.locator('.role-head').innerText(),/Check location eligibility/);
  await page.selectOption('[name=scope]','world');
  await search('New York');
  await page.locator('.role-head h2').filter({hasText:'AI Engineer'}).waitFor();
  await page.selectOption('[name=scope]','india');
  await page.locator('#clear-jobs').waitFor();
  await click('#clear-jobs');
  await page.selectOption('[name=focus]','level');
  await page.locator('.alternative').waitFor();
  await click('#more-filters');
  await search('MongoDB cloud');
  await page.locator('.alternative').waitFor();
  await page.selectOption('#area-filter','Bengaluru');
  assert.equal(await page.locator('.alternative').count(),0);
  await click('[data-form-check]');
  await page.locator('#dialog .form-fields').first().waitFor();
  assert.match(await page.locator('#dialog').innerText(),/Required · 3/);
  assert.match(await page.locator('#dialog').innerText(),/Contact matches · First Name/);
  assert.match(await page.locator('#dialog').innerText(),/Review · 2/);
  assert.doesNotMatch(await page.locator('#dialog').innerText(),/PrivateGivenName/);
  await click('#dialog summary');
  assert.match(await page.locator('#dialog').innerText(),/Portfolio <script>/);
  assert.equal(await page.locator('#dialog script').count(),0);
  await click('#dialog [data-close]');
  await click('[data-save-role]');
  await page.locator('#record').waitFor();
  assert.equal(await page.getAttribute('[data-view=applications]','aria-pressed'),'true');
  assert.match(await page.locator('.role-facts').innerText(),/Bengaluru/);
  assert.equal(await page.locator('.role-actions a.primary').getAttribute('href'),'https://www.mongodb.com/careers/jobs/8415284');
  await click('[data-form-check]');
  await page.locator('#dialog .form-fields').first().waitFor();
  assert.match(await page.locator('#dialog').innerText(),/Review · 2/);
  await click('#dialog [data-close]');
  await click('#boards');
  const directory=page.locator('#directory-search');
  const originalSources=await page.locator('#scan-sources').innerText();
  await directory.fill('Razorpay');
  await page.getByRole('button',{name:'Add to scans'}).click();
  await page.locator('#scan-sources .sources').filter({hasText:'razorpaysoftwareprivatelimited · next refresh'}).waitFor();
  await directory.fill('');
  await page.getByRole('button',{name:'Remove from scans'}).click();
  await page.locator('#scan-sources .sources').filter({hasText:'razorpaysoftwareprivatelimited'}).waitFor({state:'hidden'});
  assert.equal(await page.locator('#scan-sources').innerText(),originalSources);
  await directory.fill('Visa');
  await page.locator('#directory-results').filter({hasText:'Open manually'}).waitFor();
  assert.equal(await page.locator('#directory-results button').count(),0);
  assert.match(await page.locator('#directory-results a').getAttribute('href'),/myworkdayjobs\.com/);
  await directory.fill('');
  await click('#dialog details summary');
  await fill('company','MongoDB');
  await fill('detail','Check the employer submission limit');
  await click('#pause-employer button');
  await page.locator('[data-resume-employer]').waitFor();
  assert.equal(await page.locator('#reserve-form').count(),0);
  assert.equal(await page.locator('[data-form-check]').count(),0);
  page.once('dialog',d=>d.accept());
  await click('[data-resume-employer]');
  await page.locator('#reserve-form').waitFor();
  await click('#dialog [data-close]');
  await click('#reserve-form');
  await page.locator('#release-form').waitFor();
  assert.equal(await page.locator('#draft-email').count(),0);
  assert.match(await page.locator('#targets').innerText(),/Applications\s*0\s*\//);
  page.once('dialog',d=>d.accept());
  await click('#release-form');
  await page.locator('#reserve-form').waitFor();
  await click('#record');
  const stage=page.locator('#outcome-form [name=stage]');
  assert.equal(await stage.inputValue(),'');
  await fill('detail','Candidate must finish verification.');
  await click('#outcome-form button');
  assert.equal(await stage.evaluate(el=>el.validity.valueMissing),true);
  await page.selectOption('#outcome-form [name=stage]','On hold');
  await page.selectOption('#outcome-form [name=reason]','Human verification');
  await click('#outcome-form button');
  await page.locator('.pay-warning').filter({hasText:'Human verification'}).waitFor();
  await page.selectOption('#job-filter','hold/Human verification');
  assert.equal(await page.locator('.job-row').count(),1);
  assert.match(await page.locator('.job-row').innerText(),/MongoDB/);
  await page.selectOption('#job-filter','');
  await search('MongoDB');
  assert.equal(await page.locator('#reserve-form').count(),0);
  assert.equal(await page.locator('#draft-email').count(),0);
  await click('[data-section=Overview]');
  await click('#edit-notes');
  await fill('private_note','Discuss backup consistency');
  await click('#edit-role button');
  await page.getByText('Discuss backup consistency').waitFor();
  await click('#record');
  await page.selectOption('#outcome-form [name=stage]','Check delivery');
  await fill('detail','Portal timed out before confirmation');
  await click('#outcome-form button');
  await page.locator('#dialog').waitFor({state:'hidden'});
  await click('#daily-evidence');
  await page.locator('[data-history]').filter({hasText:'MongoDB'}).click();
  assert.match(await page.locator('.job-detail').innerText(),/Portal timed out/);
  assert.equal(await page.locator('#draft-email').count(),0);
  await click('#find-jobs');
  assert.equal(await page.inputValue('#area-filter'),'Bengaluru');
  await click('#clear-jobs');
  assert.match(await page.locator('.role-facts').innerText(),/Gurugram/);
  assert.equal(await page.locator('.alternative').count(),0);
  await click('[data-view=cold]');
  await click('#add-job');
  await fill('company','Novalantis');
  await fill('title','Applied AI');
  await fill('url','https://novalantis.example.org/careers');
  await click('#dialog form button');
  await fill('recipient','careers@example.org');
  await fill('subject','Model evaluation');
  await fill('body','I build evaluation tools for speech systems.');
  await click('#draft-form [name=verified]');
  await click('#draft-form button.primary');
  await click('#single-preview');
  assert.match(await page.locator('#dialog').innerText(),/evaluation tools/);
  await click('#back-preview');
  await click('#record');
  assert.equal(await stage.inputValue(),'');
  await page.selectOption('#outcome-form [name=stage]','Emailed');
  await click('#outcome-form button');
  await page.getByText(/Add the Sent link/).waitFor();
  assert.match(await page.locator('#targets').innerText(),/Cold emails\s*0\s*\//);
  await fill('link','https://mail.google.com/mail/u/0/#sent/confirmedmessage');
  await click('#outcome-form button');
  await page.locator('#dialog').waitFor({state:'hidden'});
  await page.reload();
  await click('[data-view=cold]');
  await search('novalantis speech');
  assert.match(await page.locator('.mail-copy').innerText(),/careers@example.org/);
  assert.equal(await page.getAttribute('.mail-copy a','href'),'https://mail.google.com/mail/?authuser=personal%40example.org#sent/confirmedmessage');
  assert.equal(await page.locator('#draft-email').count(),0);
  assert.match(await page.locator('#targets').innerText(),/Applications\s*0\s*\/\s*\d+\s*Cold emails\s*1\s*\//);
  await page.setViewportSize({width:320,height:568});
  await click('.job-row');
  await click('[data-section=Activity]');
  await click('#back-list');
  await click('[data-view=applications]');
  await click('[data-view=cold]');
  assert.equal(await page.inputValue('#job-search'),'novalantis speech');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),320);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollHeight),568);
  assert.deepEqual(errors,[]);
});

test('New installation searches saved listings, connects each client and reviews a draft',async t=>{
  const {host,page}=await workspace(t,`
import json,sys
from pathlib import Path
from application_server import make_server, assist, openings
from study import today
root = Path(sys.argv[1])
with make_server(0,root,index=None,tracker=root/"tracker.md") as app:
    assist.providers = lambda: [dict(id=k,name=v,login=assist.LOGINS[k],status="ready") for k,v in assist.NAMES.items()]
    assist.executable = lambda key:key
    def reply(command,folder,provider,prompt):
        assert command[0]==provider
        current = json.loads(prompt)["current"]
        assert "Zscaler" in current["excerpt"] and "@" not in current["excerpt"]
        result = dict(answer="Review the API position at Zscaler.",video_query="")
        return json.dumps(dict(structured_output=result) if provider=="claude" else result)
    app.assistant.run = reply
    openings.BOARDS = {"greenhouse":["zscaler"]}
    openings.read = lambda url: dict(jobs=[dict(title="Software Engineer II",company_name="Zscaler",
        location=dict(name="Bengaluru, India"),first_published=today().isoformat(),id=5267221007,
        absolute_url="https://job-boards.greenhouse.io/zscaler/jobs/5267221007",
        content="4 years of software development experience. Build Python services and APIs.")])
    print(app.server_port,flush=True)
    app.serve_forever()
`);
  const errors=[], requests=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>{
    const req=route.request();
    const path=new URL(req.url()).pathname;
    if (!req.url().startsWith(host+'/') || req.method()==='POST' &&
        !['/api/settings','/api/assist','/api/openings'].includes(path)) {
      errors.push('Unexpected request '+path);
      return route.abort();
    }
    if (req.method()==='POST') requests.push(req.postDataJSON());
    return route.continue();
  });
  const click=selector=>page.locator(selector).first().click();
  const wait=selector=>page.locator(selector).first().waitFor();
  const choose=(name,value)=>page.selectOption('#dialog [name='+name+']',value);
  const save=async()=>{
    await click('#dialog .primary');
    await wait('.job-row');
    await page.locator('#dialog').waitFor({state:'hidden'});
  };
  await page.goto(host);
  await wait('.job-row');
  assert.equal(await page.isVisible('nav'),false);
  assert.equal(await page.inputValue('#feed-filters [name=source]'),'saved');
  assert.equal(await page.isDisabled('[name=focus] [value=priority]'),true);
  assert.equal(await page.innerText('[data-view=tracker] small'),'0');
  assert.deepEqual(requests,[]);
  await page.setViewportSize({width:320,height:568});
  await click('#settings');
  await wait('#connections');
  assert.equal(await page.locator('#dialog').evaluate(el=>el.scrollWidth<=el.clientWidth),true);
  assert.equal(await page.locator('.settings-fields').evaluate(el=>el.scrollWidth<=el.clientWidth),true);
  await choose('provider','claude');
  await choose('scope','remote');
  await page.fill('#dialog [name=skills]','Python, Python');
  await page.fill('#dialog [name=companies]','Zscaler, zscaler');
  await page.fill('#dialog [name=years]','4');
  await click('#dialog [name=startTracker]');
  await save();
  await page.reload();
  await wait('.job-row');
  assert.equal(await page.inputValue('[name=scope]'),'remote');
  assert.equal(await page.isVisible('#warning'),false);
  await page.setViewportSize({width:1240,height:870});
  await click('#settings');
  await wait('#connections');
  assert.equal(await page.inputValue('#dialog [name=provider]'),'claude');
  assert.equal(await page.inputValue('#dialog [name=skills]'),'Python');
  assert.equal(await page.inputValue('#dialog [name=companies]'),'Zscaler');
  assert.equal(await page.locator('#dialog [name=startTracker]').count(),0);
  await choose('scope','india');
  await save();
  await click('#sync-jobs');
  await wait('#sync-jobs:enabled');
  await page.locator('.role-head').filter({hasText:'Zscaler'}).waitFor();
  assert.equal(await page.inputValue('#feed-filters [name=source]'),'live');
  assert.equal(await page.isDisabled('[name=focus] [value=priority]'),false);
  assert.match(await page.innerText('#job-reader'),/Matching skills\s+Python/);
  await click('[data-people]');
  await wait('[data-team]');
  assert.equal(await page.inputValue('#people-search'),'Zscaler');
  assert.match(await page.innerText('.lead'),/Priority employer/);
  await click('[data-team]');
  assert.match(await page.inputValue('#lead-form [name=opening]'),/zscaler\/jobs\/5267221007/);
  assert.equal(await page.inputValue('#lead-form [name=source]'),'');
  assert.equal(await page.inputValue('#lead-form [name=route]'),'Research only');
  await click('#dialog [data-close]');
  await click('[data-fit]');
  await wait('#assist-send:enabled');
  assert.equal(await page.inputValue('#provider'),'claude');
  assert.equal(requests.filter(r=>r.action==='ask').length,0);
  await click('#assist-send');
  await wait('.answered');
  assert.match(await page.innerText('.answered'),/Review the API position/);
  await click('#assist-close');
  await click('[data-save-role]');
  await click('#draft-email');
  await page.fill('#draft-form [name=recipient]','private@example.org');
  await click('#draft-form [name=verified]');
  await click('#suggest-email');
  await page.selectOption('#provider','codex');
  await click('#assist-send');
  await click('[data-use-answer]');
  assert.equal(await page.inputValue('#mail-body'),'Review the API position at Zscaler.');
  assert.equal(await page.isChecked('#draft-form [name=verified]'),false);
  assert.equal(await page.inputValue('#draft-form [name=recipient]'),'private@example.org');
  const asks=requests.filter(r=>r.action==='ask');
  assert.deepEqual(asks.map(r=>r.provider),['claude','codex']);
  assert.equal(asks.some(r=>r.thread || JSON.stringify(r).includes('private@example.org')),false);
  await page.keyboard.press('Escape');
  await click('[data-view=openings]');
  await click('#more-filters');
  await page.selectOption('#feed-filters [name=source]','saved');
  await wait('#feed-filters [name=source]:enabled');
  await wait('[data-save-role]');
  await click('[data-save-role]');
  await wait('#draft-email');
  await click('[data-view=openings]');
  await wait('#feed-filters [name=source]:enabled');
  assert.equal(await page.inputValue('#feed-filters [name=source]'),'saved');
  await wait('.job-row');
  await click('[data-fit]');
  await wait('#assist-send:enabled');
  assert.equal(await page.inputValue('#provider'),'claude');
  await click('#assist-close');
  assert.deepEqual(errors,[]);
});

test('Hiring sources stay private and a reviewed invitation can start one unsent email',async t=>{
  const {host,page}=await workspace(t,`
import sys
from pathlib import Path
from application_server import make_server
root = Path(sys.argv[1])
tracker = root/"tracker.md"
tracker.touch()
with make_server(0,root,index=None,tracker=tracker) as server:
    print(server.server_port,flush=True)
    server.serve_forever()
`);
  const errors=[],actions=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>{
    const req=route.request();
    if (!req.url().startsWith(host+'/') || req.method()==='POST' && req.url()!==host+'/api/people') {
      errors.push(req.url());
      return route.abort();
    }
    if (req.method()==='POST') actions.push(req.postDataJSON().action);
    return route.continue();
  });
  const field=name=>page.locator('#lead-form [name='+name+']');
  await page.goto(host+'/#jobs/people');
  await page.click('#new-person');
  for (const [key,value] of Object.entries({name:'Platform hiring team',company:'Zscaler',title:'Software Engineer II',
    location:'Bengaluru',source:'https://www.zscaler.com/careers',years:'2',
    evidence:'For questions about this Python role, contact hiring@example.org.'})) await field(key).fill(value);
  await field('segment').selectOption({label:'Big tech'});
  await field('route').selectOption({label:'Email invited'});
  await field('confirmed').fill(await field('confirmed').getAttribute('max'));
  await field('existing').check();
  await page.click('#lead-form .primary');
  await page.waitForSelector('[data-edit]');
  assert.equal(await page.inputValue('#people-view'),'held');
  assert.match(await page.innerText('.lead'),/existing conversation/);
  assert.equal(await page.locator('[data-write]').count(),0);
  await page.click('[data-edit]');
  assert.ok(await field('existing').isChecked());
  await field('existing').uncheck();
  await page.click('#lead-form .primary');
  await page.waitForSelector('[data-write]');
  await page.selectOption('#people-view','invited');
  assert.equal(await page.locator('.lead').count(),1);
  await page.setViewportSize({width:320,height:568});
  assert.ok(await page.locator('#dialog').evaluate(el=>el.scrollWidth<=el.clientWidth));
  await page.selectOption('#people-type','AI lab');
  assert.equal(await page.locator('.lead').count(),0);
  await page.selectOption('#people-type','Big tech');
  await page.click('[data-write]');
  await page.waitForSelector('#draft-form');
  assert.equal(await page.inputValue('#draft-form [name=recipient]'),'hiring@example.org');
  assert.ok(await page.locator('#draft-form [name=recipient]').getAttribute('readonly')!==null);
  assert.match(await page.innerText('#draft-form'),/Platform hiring team/);
  assert.equal(await page.isChecked('#draft-form [name=verified]'),false);
  await page.keyboard.press('Escape');
  await page.setViewportSize({width:1280,height:800});
  await page.click('#people');
  await page.selectOption('#people-view','held');
  assert.match(await page.innerText('.lead'),/Address already used/);
  assert.equal(await page.locator('[data-write]').count(),0);
  const state=await (await page.request.get(host+'/api/jobs')).json();
  assert.equal(state.counts.cold,0);
  assert.equal(state.jobs.length,1);
  assert.deepEqual(actions,['save','save','draft']);
  await page.click('[data-edit]');
  await field('route').selectOption({label:'Apply online'});
  await field('evidence').fill('Applications through the careers page only.');
  await page.click('#lead-form .primary');
  await page.waitForSelector('[data-edit]');
  await page.click('#dialog [data-close]');
  assert.equal(await page.locator('#draft-email').count(),0);
  assert.match(await page.innerText('#job-reader'),/invitation changed or expired/);
  await page.click('#people');
  await page.click('#new-person');
  for (const [key,value] of Object.entries({name:'Engineering team',company:'Zendesk',title:'Backend Engineer',
    location:'India',source:'https://www.zendesk.com/jobs',evidence:'DM the team to ask about Python roles.'}))
    await field(key).fill(value);
  await field('route').selectOption({label:'DM invited'});
  await field('confirmed').fill(await field('confirmed').getAttribute('max'));
  await page.click('#lead-form .primary');
  await page.click('[data-intro]');
  await page.waitForSelector('#assistant[open]');
  assert.match(await page.inputValue('#assist-question'),/private message/);
  assert.deepEqual(actions,['save','save','draft','save','save']);
  assert.deepEqual(errors,[]);
});

test('The form reader ignores hidden controls and flags challenges without reading answers',async t=>{
  const expression=execFileSync('.venv/bin/python',['-B','-c','import portal; print(portal.INSPECT)'],{encoding:'utf8'});
  const browser=await chromium.launch();
  t.after(()=>browser.close());
  const page=await browser.newPage();
  await page.setContent(`<form>
    <label>First Name *<input id="first" required></label>
    <label>Email<input type="email" required value="private@example.org"></label>
    <label>Consent <input type="checkbox" required></label>
    <input type="hidden" value="secret">
    <input style="display:none" name="invisible">
    <div class="g-recaptcha" hidden>Verification</div>
  </form>`);
  const read=async()=>JSON.parse(await page.evaluate(expression));
  const state=await read();
  assert.doesNotMatch(JSON.stringify(state),/secret|private@example/);
  assert.equal(state.challenge,false);
  assert.equal(state.fields.length,3);
  assert.equal(state.fields[0].label,'First Name *');
  assert.deepEqual(state.fields.map(f=>f.empty),[true,false,true]);
  await page.locator('.g-recaptcha').evaluate(el=>el.hidden=false);
  assert.equal((await read()).challenge,true);
});
