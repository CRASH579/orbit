// Browser regression test. Use a private, empty tracker and never contact employers.
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const {mkdtempSync, rmSync} = require('node:fs');
const {tmpdir} = require('node:os');
const {join} = require('node:path');
const {test} = require('node:test');
const {chromium} = require('playwright');

test('Find, track, draft and review outcomes in Orbit Jobs', async t=>{
  const folder=mkdtempSync(join(tmpdir(),'orbit-jobs-'));
  const app=spawn('.venv/bin/python',['-B','-c',`
from pathlib import Path
import sys
from application_server import make_server
from study import now, today
folder = Path(sys.argv[1])
tracker = folder / "tracker.md"
tracker.touch()
with make_server(0, folder, tracker=tracker) as server:
    server.gmail.setup = lambda: {"sender":"personal@example.org", "resume":"résumé.pdf"}
    with server.storage.connect(write=True) as db:
        db.execute("INSERT INTO feeds VALUES ('mongodb',?,1,2)", (now(),))
        for city, code in [('Gurugram',8221290),('Bengaluru',8221291)]:
            url = f"https://www.mongodb.com/careers/jobs/{code}"
            db.execute("INSERT INTO openings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (url,'mongodb','MongoDB','Software Engineer 3',city,url,today().isoformat(),
                        '3 years of experience','Build cloud tools',None,None))
    print(server.server_port, flush=True)
    server.serve_forever()
`,folder],{stdio:['ignore','pipe','inherit']});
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
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>{
    const req=route.request();
    const path=new URL(req.url()).pathname;
    if (!req.url().startsWith(host+'/') || req.method()==='POST' && path!=='/api/jobs' &&
        !(path==='/api/openings' && req.postDataJSON().action==='shortlist')) {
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
  await search('MongoDB cloud');
  await page.locator('.alternative').waitFor();
  await page.selectOption('#area-filter','Bengaluru');
  assert.equal(await page.locator('.alternative').count(),0);
  await click('[data-save-role]');
  await page.locator('#record').waitFor();
  assert.equal(await page.getAttribute('[data-view=applications]','aria-pressed'),'true');
  assert.match(await page.locator('.role-facts').innerText(),/Bengaluru/);
  assert.equal(await page.locator('.role-actions a.primary').getAttribute('href'),'https://www.mongodb.com/careers/jobs/8221291');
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
  await click('#draft-form button');
  await click('#single-preview');
  assert.match(await page.locator('#dialog').innerText(),/evaluation tools/);
  await click('#back-preview');
  await click('#record');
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
