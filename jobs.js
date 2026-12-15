import {
  api, main, dialog, modal, toast, icon, targets, bindForm, dateLabel, escapeText as esc, external, errorMessage
} from './ui.js';
import {rehearse} from './assist.js';
import {findOpenings} from './openings.js';

function salary(job) {
  if (job.max_pay && job.max_pay===job.min_pay) return `₹${job.max_pay} LPA`;
  if (job.min_pay && job.max_pay) return `₹${job.min_pay}–${job.max_pay} LPA`;
  if (job.max_pay) return `Up to ₹${job.max_pay} LPA`;
  if (job.min_pay) return `From ₹${job.min_pay} LPA`;
  return '';
}

function payFields(job = {}) {
  return `<div class="pair">
    <label>Minimum (₹ LPA)<input name="min_pay" type="number" min="0.00001" step="0.00001" value="${job.min_pay ?? ''}"></label>
    <label>Maximum (₹ LPA)<input name="max_pay" type="number" min="0.00001" step="0.00001" value="${job.max_pay ?? ''}"></label>
    </div>`;
}

function tag(stage) {
  const style = ['Applied','Interview','Interview completed','Offer','Accepted','Replied'].includes(stage)?'positive':
    ['On hold','Check delivery','Failed'].includes(stage)?'attention':'';
  return `<span class="stage ${style}">${esc(stage)}</span>`;
}

function payTag(job) {
  return job.payHold ? `<span class="stage attention">${job.blocked?'Below target':'Pay review'}</span>` : '';
}

function jobRow(job) {
  return `<a href="#jobs/${job.id}" class="job-row">
    <span class="company-cell"><span class="company-symbol">${esc(job.company.slice(0,1))}</span>
      <span class="grow"><strong>${esc(job.company)}</strong><span class="meta">${esc(job.title)}</span></span>
    </span>
    <span class="place">${esc(job.location || 'Location unlisted')}<small>${salary(job)}</small>${job.purpose==='Cold email'?'<span class="compact-type"> · Cold email</span>':''}</span>
    <span class="job-kind">${esc(job.purpose)}</span>
    <span class="inline">${tag(job.stage)}${payTag(job)}</span>${icon('caret-right')}
    </a>`;
}

function proofMarkup(receipts) {
  if (!receipts.length) return '';
  return `<div class="inline receipts">${receipts.map(item=>{
    if (item.channel==='Portal') {
      const search=new URLSearchParams({job:item.job,day:item.day,file:item.reference});
      return `<a href="/api/receipt?${esc(search.toString())}" class="text-link" target="_blank" rel="noopener noreferrer">Portal confirmation ${icon('arrow-up-right')}</a>`;
    }
    return external(item.reference,'Email receipt');
  }).join('')}</div>`;
}

function historyMarkup(events, writing, receipts) {
  if (!events.length && !writing.length) return '<p class="empty">Saved opening. Record an outcome to start its history.</p>';
  const timeline = events.map(item=>`<article class="event">
    <div class="line">${tag(item.stage)}<span class="meta">${dateLabel(item.day)}</span></div>
    ${item.format||item.minutes?`<p class="meta">${interviewLabel(item)}</p>`:''}
    <p>${esc(item.detail)}</p>
    ${item.resume?`<p class="meta">${esc([item.resume,item.example].filter(Boolean).join(' · '))}</p>`:''}
    ${item.recipient?`<p class="meta">${esc(item.recipient)}</p>`:''}
    ${item.link && !receipts.some(r=>r.reference===item.link)?external(item.link,'View evidence'):''}
    ${item.body?`<details class="copy"><summary>${icon('envelope-open')} ${['Check delivery','Failed'].includes(item.stage)?'Attempted message':item.stage==='Applied'?'Application answers':'Sent message'}</summary>
      <p><strong>${esc(item.subject)}</strong></p><p class="pre">${esc(item.body)}</p></details>`:''}
    </article>`).join('');
  const archive = writing.map(item=>`<article class="event">
    <div class="meta">${esc(item.heading)}</div>
    <details class="copy"><summary>${icon('note-pencil')} Unsent draft</summary>
      <p><strong>${esc(item.subject)}</strong></p><p class="pre">${esc(item.body)}</p></details>
    ${item.link?external(item.link,'Contact source'):''}
    </article>`).join('');
  return proofMarkup(receipts)+timeline+archive;
}

function addJob(afterSave) {
  const form = modal('Add opening', `<form class="stack">
    <div class="pair"><label>Company<input name="company" maxlength="160" required autofocus></label>
      <label>Purpose<select name="purpose"><option>Application</option><option>Cold email</option></select></label></div>
    <label>Role or inquiry<input name="title" maxlength="200" required></label>
    <label>Posting or recruiting source<input name="url" type="url" maxlength="2048" placeholder="https://" required></label>
    <label>Location<input name="location" list="cities" value="Gurugram" maxlength="200" required></label>
    <datalist id="cities"><option>Gurugram</option><option>Delhi NCR</option><option>Remote, India</option><option>Bengaluru</option><option>Elsewhere in India</option></datalist>
    ${payFields()}
    <label>Why it fits<textarea rows="3" name="note" maxlength="4000"></textarea></label>
    <p role="alert" hidden></p><button class="primary">Save opening</button></form>`).querySelector('form');
  bindForm(form,async fields=>{
    const saved = await api('jobs',{action:'add',...fields});
    dialog.close();
    await afterSave();
    location.hash='#jobs/'+saved.id;
  });
}

function outcomeForm(job,data) {
  const options=data.stages.filter(stage=>!['Ready to apply','Gmail draft'].includes(stage)).map(stage=>
    `<option ${(job.stage==='Gmail draft'?'Emailed':job.stage)===stage?'selected':''}>${stage}</option>`).join('');
  return `<form id="outcome-form" class="stack">
    <div class="pair"><label>Stage<select name="stage">${options}</select></label>
    <label>Date<input type="date" name="day" value="${data.date}" max="${data.date}" required></label></div>
    <label>Outcome or reason<textarea name="detail" rows="3" placeholder="What happened, and what needs a response?" maxlength="3000"></textarea></label>
    <label>Receipt or thread<input name="link" type="url" placeholder="https://"></label>
    <div class="pair" id="interview-fields" hidden>
      <label>Interview type<select name="format"><option value="">Unspecified</option>
        ${data.interviewFormats.map(name=>`<option>${esc(name)}</option>`).join('')}</select></label>
      <label>Duration in minutes<input name="minutes" type="number" min="1" max="1440"></label>
    </div>
    <label id="offer-pay" hidden>Annual offer (₹ LPA)<input name="ctc" type="number" min="0.00001" step="0.00001" value="${job.ctc ?? ''}"></label>
    <div id="sent-copy" class="stack" hidden>
      <label>Recipient<input name="recipient" maxlength="254" value="${job.stage==='Gmail draft'?esc(job.recipient):''}"></label>
      <label>Subject<input name="subject" maxlength="240" value="${job.stage==='Gmail draft'?esc(job.subject):''}"></label>
      <label>Exact message sent<textarea name="body" rows="5" maxlength="10000">${job.stage==='Gmail draft'?esc(job.body):''}</textarea></label>
    </div>
    <p role="alert" hidden></p><button class="primary">Record update</button>
    </form>`;
}

function overview(job, data, receipts) {
  const employerLink = external(job.url, 'Open posting', 'button');
  return `<div class="stack">
    <div class="inline">${tag(job.stage)}${payTag(job)}${salary(job)?`<span class="muted">${salary(job)}</span>`:''}</div>
    ${job.last_detail?`<p class="callout">${esc(job.last_detail)}</p>`:''}
    ${proofMarkup(receipts)}
    ${job.composed&&!job.blocked?`<div class="inline">
      ${external('https://mail.google.com/mail/u/0/#search/'+encodeURIComponent('in:drafts to:'+job.recipient),'Find draft')}
      ${external('https://mail.google.com/mail/u/0/#search/'+encodeURIComponent('in:sent to:'+job.recipient),'Check Sent')}
      <button id="discarded" type="button">Return unsent draft to editing</button></div>`:''}
    ${job.ctc?`<p>₹${job.ctc} LPA · ${Math.round(100*(job.ctc/data.campaign.currentPay-1))}% change from ₹${data.campaign.currentPay} LPA</p>`:''}
    ${job.priorContact?'<p class="pay-warning">This inbox has prior outreach. Review the earlier thread before contacting the team.</p>':''}
    ${job.note?`<p>${esc(job.note)}</p>`:''}
    <div class="inline">${employerLink}
    ${job.ready?`<button class="primary" id="single-preview">${icon('paper-plane-tilt')} Review &amp; send</button>`:''}</div>
    ${job.payHold && !job.blocked?`<div class="pay-warning"><p>The published ceiling of ₹${job.max_pay} LPA falls below your ₹16 LPA target. This role is held out of batches.</p>
      <button id="review-pay">Include despite lower pay</button></div>`:''}
    <details class="edit-outcome"><summary>${icon('plus-circle')} Record an outcome</summary>${outcomeForm(job,data)}</details>
    <form id="edit-role" class="stack">
      <label>Follow up on<input type="date" name="follow_date" value="${esc(job.follow_date)}"></label>
      <label>Private notes<textarea name="private_note" rows="3" maxlength="10000">${esc(job.private_note)}</textarea></label>
      ${payFields(job)}
      <p role="alert" hidden></p><button>Save details</button>
    </form></div>`;
}

function draftForm(job) {
  return `<form id="draft-form" class="stack">
    <label>Recipient<input type="email" name="recipient" maxlength="254" value="${esc(job.recipient || job.contact)}"></label>
    <label>Subject<input name="subject" maxlength="240" value="${esc(job.subject ?? (job.purpose==='Application'?'Application for '+job.title:''))}"></label>
    <label>Message<textarea name="body" rows="10" maxlength="10000">${esc(job.body)}</textarea></label>
    <label class="check"><input name="verified" type="checkbox" ${job.verified?'checked':''}>
      ${job.purpose==='Cold email'?'I verified this recruiting address and message.':'The employer accepts applications at this address and I reviewed the message.'}</label>
    <p role="alert" hidden></p><button class="primary">Save draft</button>
    </form>`;
}

function digestCards(items) {
  return items.map(item=>`<details class="digest">
    <summary>${esc(item.question)}</summary><p>${esc(item.answer)}</p>
    ${item.url?external(item.url,'Source'):''}
    </details>`).join('');
}

function interviewLabel(item) {
  return esc([item.format||'Interview', item.minutes && item.minutes+' min'].filter(Boolean).join(' · '));
}

function practice(job, data, selected) {
  const plan = data.digests.find(item=>item.job===job.id && item.kind==='Plan');
  const relevant = data.digests.filter(item=>item.job ? item.job===job.id && item.kind==='Question' :
    item.question.toLowerCase().includes(job.company.toLowerCase()));
  const support = data.digests.filter(item=>!item.job && !relevant.includes(item) && item.question.includes('?') && !/interview question\./i.test(item.question));
  const sent = data.events.find(item=>item.job===job.id && item.body && ['Applied','Emailed'].includes(item.stage));
  const round = data.events.find(item=>item.job===job.id && item.stage==='Interview');
  const saved = new Map(data.answers.filter(a=>a.job===job.id).map(a=>[a.question,a.answer]));
  const current = selected===undefined ? relevant.find(d=>!saved.has(d.id))||relevant[0] :
    relevant.find(d=>d.id===selected);
  const number=relevant.indexOf(current);
  const count=relevant.filter(d=>saved.has(d.id)).length;
  return `<div class="stack">
    ${round?`<div class="interview-invite stack">
      <div class="line"><strong>${interviewLabel(round)}</strong>${round.link?external(round.link,'Open invitation'):''}</div>
      <p>${esc(round.instruction || round.detail)}</p></div>`:''}
    ${plan?digestCards([plan]):''}
    ${job.note?`<p class="callout">${esc(job.note)}</p>`:''}
    ${sent?`<details class="digest"><summary>What you told ${esc(job.company)}</summary><p class="pre">${esc(sent.body)}</p></details>`:''}
    <form class="stack" id="prep">
      ${relevant.length?`<div class="line"><strong>Practice</strong><span class="meta">${count} of ${relevant.length} answered</span></div>
        <select name="question" aria-label="Practice question"><option value="">Free practice</option>
          ${relevant.map((q,i)=>`<option value="${esc(q.id)}" ${i===number?'selected':''}>Question ${i+1}${saved.has(q.id)?' · Saved':''}</option>`).join('')}
        </select>`:''}
      <p class="practice-prompt">${current?esc(current.question):`Which part of your work best prepares you for ${esc(job.title)}? Explain one decision, the trade-off and how you checked the result.`}</p>
      ${current?`<details class="digest"><summary>Review an approach</summary><p>${esc(current.answer)}</p>
        ${current.url?external(current.url,'Source'):''}</details>`:''}
      <label>Your interview answer<textarea name="practice" rows="5" maxlength="30000">${esc(current?saved.get(current.id)||'':job.practice)}</textarea></label>
      <p role="alert" hidden></p><div class="inline"><button class="primary">Save answer</button>
      <button type="button" id="mock">${icon('sparkle')} Mock interview</button>
      ${current && number<relevant.length-1?`<button type="button" data-next="${relevant[number+1].id}">Next ${icon('arrow-right')}</button>`:''}</div>
    </form>
    ${support.length?`<details class="digest"><summary>More practice questions</summary>${digestCards(support)}</details>`:''}</div>`;
}

function showDigests(data) {
  const groups=new Map();
  for (const item of data.digests) {
    const group=item.day+' '+item.title;
    if (!groups.has(group)) groups.set(group,[]);
    groups.get(group).push(item);
  }
  modal('Interview digests', [...groups.values()].map(items=>{
    return `<section class="digest-group"><div class="meta">${dateLabel(items[0].day)}</div><h3>${esc(items[0].title)}</h3>
      ${digestCards(items)}</section>`;
  }).join('') || 'No interview digests recorded.', 'wide');
}

function showBoards(data) {
  modal('Job boards', data.boards.map(item=>
    `<article class="board"><div class="line"><strong>${esc(item.board)}</strong><span class="meta">Checked ${dateLabel(item.day)}</span></div>
      <p>${esc(item.observation)}</p></article>`).join('') || 'No board checks recorded.', 'wide');
}

function dailyEvidence(data,open) {
  const records=data.jobs.filter(job=>job.submitted===data.selectedDay);
  const groups=new Map(['Portal','Application email','Cold email','Failed','Check delivery'].map(k=>[k,[]]));
  for (const job of records) {
    const group=['Failed','Check delivery'].includes(job.delivery)?job.delivery:job.channel;
    groups.get(group).push(job);
  }
  const button=main.querySelector('#daily-evidence');
  button.hidden=!records.length;
  const excluded=groups.get('Failed').length+groups.get('Check delivery').length;
  button.innerHTML=`<span>${groups.get('Portal').length} via portal · ${groups.get('Application email').length} by email${excluded?' · '+excluded+' excluded':''}</span> ${icon('caret-right')}`;
  button.onclick=()=>{
    const panel=modal('Outreach · '+dateLabel(data.selectedDay),[...groups].map(([label,items])=>items.length?`
      <details class="daily-group" ${label==='Portal'||label==='Failed'?'open':''}>
        <summary>${esc(label)} · ${items.length}${['Failed','Check delivery'].includes(label)?' excluded':''}</summary>
        ${items.map(job=>`<button class="queue-row" data-history="${job.id}">
          <span class="grow"><strong>${esc(job.company)}</strong><span class="meta">${esc(job.title)}</span></span>
          ${icon('caret-right')}</button>`).join('')}
      </details>`:'').join(''),'job-dialog');
    for (const role of panel.querySelectorAll('[data-history]')) role.onclick=()=>open(role.dataset.history,'Activity');
  };
}

function resultsTable(label, rows) {
  return `<table><thead><tr><th>${label}</th><th>Sent</th><th>Responses</th><th>Interviews</th><th>Offers</th></tr></thead>
    <tbody>${rows.map(([name,row])=>`<tr><th>${esc(name)}</th><td>${row.sent}</td><td>${row.replies}</td>
      <td>${row.interviews} ${row.sent?'('+Number((100*row.interviews/row.sent).toFixed(1))+'%)':''}</td><td>${row.offers}</td></tr>`).join('')}</tbody></table>`;
}

function progress(data) {
  const c=data.campaign;
  const rows=Object.entries(c.channels);
  const total=key=>rows.reduce((sum,[,row])=>sum+row[key],0);
  const hired=c.accepted.map(id=>data.jobs.find(j=>j.id===id));
  return `<div class="milestones">
    <div><span class="meta">First invitations · by ${dateLabel(c.interviewBy)}</span>
      <div class="line"><h3>${c.invited.length} <span>of ${c.minimum}–${c.stretch}</span></h3>
        <span class="dots">${Array.from({length:c.stretch},(_,i)=>`<i class="${i<c.invited.length?'earned':''} ${i===c.minimum?'stretch':''}"></i>`).join('')}</span></div>
        <span class="meta">${Object.entries(c.formats).filter(([mode,n])=>n || mode==='Live interview').map(([mode,n])=>
          `${n} ${esc(mode==='AI interview'?mode:mode.toLowerCase())}${n!==1 && mode!=='Unspecified'?'s':''}`).join(' · ')}</span></div>
    <div><span class="meta">Senior role · by ${dateLabel(c.hireBy)}</span>
      <h3>${hired.length?esc(hired.map(j=>j.company).join(', '))+' · accepted':`${c.offers.length} ${c.offers.length===1?'offer':'offers'} <span>· aiming for ₹${c.targetPay} LPA+</span>`}</h3></div>
    <div><span class="meta">Last 30 days · all channels</span>
      <h3>${total('replies')} <span>${total('replies')===1?'response':'responses'} from ${total('sent')} contacts</span></h3></div>
    </div>
    <details class="conversions"><summary>${icon('chart-bar')} Results by channel and résumé ${icon('caret-down')}</summary>
      <p class="meta">First contacts since ${dateLabel(c.since)}. Each role counts once. A reply, interview or offer counts as a response. Receipts, bounces and delivery holds are excluded from responses.</p>
      ${resultsTable('Channel',rows)}
      ${Object.keys(c.resumes).length?resultsTable('Résumé',Object.entries(c.resumes)):''}
      ${[...new Set([...c.invited,...c.offers,...c.accepted])].map(id=>{
        const job=data.jobs.find(j=>j.id===id);
        return `<a href="#jobs/${id}" class="text-link">${esc(job.company)} · ${esc(job.title)} ${icon('arrow-right')}</a>`;
      }).join('')}
    </details>`;
}

export async function jobs(id, visible) {
  let [data,setup]=await Promise.all([api('jobs'),api('applications/setup')]);
  if (!visible()) return;
  let queueOpen=false;
  let offset=0;
  const currentDate=data.date;
  main.innerHTML=`<div class="page-head"><div><h1>Job search</h1>
    <p>Senior AI &amp; software engineering · Gurugram first · Available immediately</p></div>
    <div class="inline"><button id="boards">${icon('browsers')} Boards</button>
      <button id="digests">${icon('notebook')} Interview prep</button>
      <button id="add-job">${icon('plus')} Add opening</button>
      <button class="primary" id="find-jobs">${icon('magnifying-glass')} Find openings</button></div></div>
    <div class="jobs-summary"><section id="queue" class="panel"></section>
      <section class="panel"><div class="panel-header"><h2>Daily goals</h2>
      <input type="date" id="goal-date" aria-label="Daily totals date" max="${currentDate}" value="${currentDate}"></div>
      <div class="goal-block" id="targets"></div><button class="text-link" id="daily-evidence" aria-label="View daily outreach evidence" hidden></button></section></div>
    <section id="search-progress" class="panel" aria-label="Interview and hiring goals"></section>
    <div class="page-head pipeline-title"><h2>Pipeline <span id="job-total" class="counter"></span></h2>
      <form id="batch-form" class="inline"><label>Batch limit<input name="limit" type="number" min="1" max="50" value="${data.targets.applications}" required></label>
      <button id="batch-preview">Preview batch</button></form></div>
    <div class="toolbar">
      <label class="search">${icon('magnifying-glass')}<input id="job-search" type="search" placeholder="Search roles, companies or sent messages" aria-label="Search jobs"></label>
      <select id="job-filter" aria-label="Job status"><option value="">All stages</option>${data.stages.map(stage=>`<option>${stage}</option>`).join('')}</select>
      <select id="purpose-filter" aria-label="Outreach type"><option value="">All activity</option><option>Application</option><option>Cold email</option></select>
      <select id="area-filter" aria-label="Location"><option value="">All locations</option><option>Gurugram</option><option>Delhi NCR</option><option>Remote</option><option>Bengaluru</option></select>
    </div>
    <div class="panel" id="pipeline"></div><div class="pager" id="job-pages"></div>`;
  const search=main.querySelector('#job-search');
  const stage=main.querySelector('#job-filter');
  const purpose=main.querySelector('#purpose-filter');
  const area=main.querySelector('#area-filter');
  const date=main.querySelector('#goal-date');
  const batch=main.querySelector('#batch-form');
  const previewButton=batch.querySelector('#batch-preview');
  let ready=[];

  function updatePreview() {
    const count=batch.elements.limit.validity.valid ? Math.min(ready.length,batch.elements.limit.valueAsNumber) : 0;
    previewButton.textContent=`Preview batch (${count})`;
    previewButton.disabled=!count;
  }

  function renderRows() {
    const term=search.value.trim().toLowerCase();
    const inMessages=new Set(data.events.filter(item=>term && [item.subject,item.body,item.recipient,item.detail].join(' ').toLowerCase().includes(term)).map(item=>item.job));
    for (const item of data.writing) if (term && [item.heading,item.subject,item.body].join(' ').toLowerCase().includes(term)) inMessages.add(item.job);
    const locations=[null,/gurugram|gurgaon/i,/delhi|noida|ncr|faridabad|ghaziabad/i,/remote/i,/bengaluru|bangalore/i];
    const matches=data.jobs.filter(job=>(!stage.value || job.stage===stage.value) && (!purpose.value || job.purpose===purpose.value)
      && (!area.selectedIndex || locations[area.selectedIndex].test(job.location))
      && (inMessages.has(job.id) || [job.company,job.title,job.location,job.note,job.private_note,job.url,job.practice,job.body].join(' ').toLowerCase().includes(term)));
    const left={...data.available}, seen=new Set();
    ready=matches.filter(job=>{
      if (!job.ready) return false;
      const key=job.purpose==='Cold email'?'cold':'applications';
      const address=job.recipient.toLowerCase();
      if (!left[key] || seen.has(address) || seen.has(job.posting)) return false;
      left[key]--;
      seen.add(address);
      seen.add(job.posting);
      return true;
    });
    updatePreview();
    main.querySelector('#job-total').textContent=matches.length;
    if (offset >= matches.length) offset=0;
    main.querySelector('#pipeline').innerHTML=matches.slice(offset,offset+20).map(jobRow).join('') ||
      '<p class="empty">No roles match these filters.</p>';
    const pager=main.querySelector('#job-pages');
    pager.innerHTML=matches.length>20 ? `<button ${offset?'':'disabled'} id="prev-jobs">Previous</button>
      <span>${offset+1}–${Math.min(offset+20,matches.length)} of ${matches.length}</span>
      <button id="next-jobs" ${offset+20>=matches.length?'disabled':''}>Next</button>`:'';
    for (const button of pager.querySelectorAll('button')) button.onclick=()=>{
      offset+=button.id==='prev-jobs'?-20:20;
      renderRows();
      main.querySelector('.pipeline-title').scrollIntoView();
    };
  }

  function renderQueue() {
    const list=data.actions.filter(item=>item.priority<9);
    const visibleItems=list.length?list:data.actions;
    main.querySelector('#queue').innerHTML=`<div class="panel-header"><h2>Next actions</h2>
      ${visibleItems.length>3?`<button class="text-link" id="queue-toggle">${queueOpen?'Show fewer':'See all '+visibleItems.length}</button>`:''}</div>
      <div class="queue-list ${queueOpen?'expanded':''}">${visibleItems.slice(0,queueOpen?visibleItems.length:3).map(item=>{
        const job=data.jobs.find(row=>row.id===item.job);
        return `<a class="queue-row" href="#jobs/${job.id}">
          <span class="attention-icon">${icon(item.priority<3?'chat-circle':'clock-countdown')}</span>
          <span class="grow"><strong>${esc(job.company)}</strong><span class="meta">${esc(item.label)} · ${esc(job.title)}</span></span>
          ${icon('caret-right')}</a>`;
      }).join('') || '<p class="empty">No actions due.</p>'}</div>`;
    const toggle=main.querySelector('#queue-toggle');
    if (toggle) toggle.onclick=()=>{queueOpen=!queueOpen;renderQueue();};
  }

  function draw() {
    main.querySelector('#targets').innerHTML=targets(data.counts,data.targets);
    dailyEvidence(data,detail);
    main.querySelector('#search-progress').innerHTML=progress(data);
    renderQueue();
    renderRows();
  }

  async function refresh() {
    const selected=date.value||currentDate;
    const next=await api('jobs?day='+selected);
    if ((date.value||currentDate)!==selected) return;
    data=next;
    if (visible()) draw();
  }

  function preview(selected,limit,returnTo) {
    const drafts=selected.slice(0,limit).map(({id,version,url,recipient,subject,body})=>({id,version,url,recipient,subject,body,verified:true}));
    const panel=modal(drafts.length===1?'Review email':'Review batch',`<div class="stack">
      <p class="callout">${setup.gmail ? `Gmail · ${esc(setup.gmail.sender)}<br>Review the attachment and send in Orca, then record the Sent link. Drafts don’t count toward daily goals.` :
      setup.ready ? `From ${esc(setup.sender)} · ${esc(setup.resume)}` :
      'To send here, configure the mail account and résumé on this Mac. Your draft is saved.'}</p>
        ${selected.slice(0,limit).map((job,i)=>`<article class="event">
        <strong>${esc(job.company)} · ${esc(job.title)}</strong>
        <p>To ${esc(job.recipient)}</p><p>${esc(job.subject)}</p><p class="pre">${esc(job.body)}</p>
        ${setup.gmail?`<label class="resume-select">Gmail attachment<select name="resume">${(setup.gmail.choices||[setup.gmail.resume]).map(name=>
          `<option>${esc(name)}</option>`).join('')}</select></label><button class="primary" data-gmail="${i}">Prepare in Gmail</button>`:''}
        </article>`).join('')}
      <p role="alert" hidden></p><div class="inline"><button id="back-preview">Back</button>
      <button id="confirm-send" class="primary" ${setup.ready?'':'hidden disabled'}>Send ${drafts.length} ${drafts.length===1?'email':'emails'}${setup.gmail?' via '+esc(setup.sender)+' · '+esc(setup.resume):''}</button></div>
      </div>`,'wide');
    panel.querySelector('#back-preview').onclick=()=>returnTo?detail(returnTo):dialog.close();
    for (const button of panel.querySelectorAll('[data-gmail]')) button.onclick=async()=>{
      const draft=drafts[Number(button.dataset.gmail)];
      const resume=button.closest('article').querySelector('select').value;
      const controls=Array.from(panel.querySelectorAll('button:enabled,select:enabled'));
      for(const el of controls) el.disabled=true;
      button.textContent='Preparing in Orca…';
      dialog.oncancel=e=>e.preventDefault();
      try {
        await api('applications/gmail',{drafts:[draft],resume});
        await refresh();
        if (visible()) detail(draft.id);
        toast('Gmail draft ready in Orca.');
      } catch(e) {
        await refresh();
        if (visible()) detail(draft.id);
        toast(e.message);
      } finally { dialog.oncancel=null; }
    };
    panel.querySelector('#confirm-send').onclick=async event=>{
      const button=event.currentTarget;
      button.disabled=true;
      panel.querySelector('#back-preview').disabled=true;
      const close=panel.querySelector('[data-close]');
      close.disabled=true;
      dialog.oncancel=evt=>evt.preventDefault();
      try {
        const result=await api('applications/send',{drafts,limit});
        await refresh();
        const sent=result.results.filter(row=>row.status==='sent' && !row.previous).length;
        const held=result.results.filter(row=>row.status==='uncertain' || row.previous).length;
        dialog.close();
        toast(`${sent} accepted by mail server. ${held} to verify. ${drafts.length-sent-held} rejected.`);
      } catch(failure) {
        errorMessage(failure,panel.querySelector('[role=alert]'));
        button.disabled=false;
        panel.querySelector('#back-preview').disabled=false;
        close.disabled=false;
      } finally {dialog.oncancel=null;}
    };
  }

  function detail(jobId,section,selected) {
    const job=data.jobs.find(item=>item.id===jobId);
    if (!job) {toast('This role could not be found.');return;}
    section ||= job.stage==='Interview'?'Interview prep':'Overview';
    const events=data.events.filter(row=>row.job===jobId);
    const receipts=data.receipts.filter(r=>r.job===jobId);
    const tabs=['Overview','Activity','Interview prep'];
    if (!job.blocked && !job.composed && !['On hold','Closed'].includes(job.stage)) tabs.push('Draft');
    else if (job.body) tabs.push('Saved draft');
    const content=section==='Overview'?overview(job,data,receipts):section==='Activity'?historyMarkup(events,data.writing.filter(row=>row.job===jobId),receipts):
      section==='Interview prep'?practice(job,data,selected):section==='Draft'?draftForm(job):
      `<p>${esc(job.subject)}</p><p class="pre">${esc(job.body)}</p>`;
    const panel=modal(job.company,`<h3>${esc(job.title)}</h3>
      <p class="meta">${esc(job.purpose)} · ${esc(job.location || 'Location unlisted')}</p>
      <div class="tabs">${tabs.map(tab=>`<button data-section="${esc(tab)}" aria-pressed="${tab===section}">${tab}</button>`).join('')}</div>
      <div class="job-detail">${content}</div>`,'job-dialog');
    for (const button of panel.querySelectorAll('[data-section]')) button.onclick=()=>detail(jobId,button.dataset.section);
    const save=async (action,fields,message,next='Overview',question)=>{
      await api('jobs',{action,id:jobId,version:job.version,...fields});
      await refresh();
      if (visible()) detail(jobId,next,question);
      toast(message);
    };
    const edit=panel.querySelector('#edit-role');
    const release=panel.querySelector('#discarded');
    if (release) release.onclick=async()=>{
      if (!confirm('Have you checked Gmail Sent, confirmed nothing was sent and discarded any Gmail draft for this role?')) return;
      try {await save('release',{discarded:true},'Draft returned to Orbit.','Draft');}
      catch(e){toast(e.message);}
    };
    if (edit) {
      bindForm(edit,fields=>save('edit',{...fields,practice:job.practice},'Details saved.'));
      const outcome=panel.querySelector('#outcome-form');
      const select=outcome.elements.stage;
      select.onchange=()=>{
        outcome.querySelector('#interview-fields').hidden=select.value!=='Interview';
        outcome.elements.minutes.disabled=select.value!=='Interview';
        outcome.querySelector('#sent-copy').hidden=!['Emailed','Followed up'].includes(select.value);
        outcome.querySelector('#offer-pay').hidden=!['Offer','Accepted'].includes(select.value);
      };
      select.onchange();
      bindForm(outcome,fields=>save('stage',fields,'Outcome recorded.','Activity'));
    }
    const prep=panel.querySelector('#prep');
    if (prep?.elements.question) {
      const field=prep.elements.question;
      const initial=field.value;
      function change(next) {
        if (prep.elements.practice.value!==prep.elements.practice.defaultValue) {
          field.value=initial;
          toast('Save your answer before changing questions.');
          return;
        }
        detail(jobId,'Interview prep',next);
      }
      field.onchange=()=>change(field.value);
      const next=prep.querySelector('[data-next]');
      if (next) next.onclick=()=>change(next.dataset.next);
    }
    if (prep) panel.querySelector('#mock').onclick=()=>{
      const answer=prep.elements.practice.value.trim();
      const prompt=prep.elements.question?.value?prep.querySelector('.practice-prompt').textContent:'';
      const context=[job.company+' · '+job.title,job.note,prompt,answer?'My answer\n'+answer:''].filter(Boolean).join('\n');
      rehearse(context,answer?
        'Critique my answer as the interviewer. Check ownership, design decisions, failure modes and evidence. Flag unsupported claims. Ask one follow-up and wait.':
        prompt?'Run a practice interview for this role. Ask the selected question first and wait. Ask one follow-up about constraints or evidence, then give concrete feedback.':
        'Run a senior engineering mock interview for this role. Use the supplied details to ask one concrete design or debugging question. Wait for my answer, then assess the trade-offs and give one follow-up at a time.');
    };
    if (prep) bindForm(prep,fields=>save('practice',fields,'Interview answer saved.','Interview prep',fields.question||''));
    const draft=panel.querySelector('#draft-form');
    if (draft) bindForm(draft,fields=>save('draft',{...fields,verified:!!fields.verified},'Draft saved.'));
    const pay=panel.querySelector('#review-pay');
    if (pay) pay.onclick=()=>save('pay',{},'Salary reviewed.');
    const send=panel.querySelector('#single-preview');
    if (send) send.onclick=()=>preview([job],1,jobId);
  }

  main.querySelector('#add-job').onclick=()=>addJob(refresh);
  main.querySelector('#find-jobs').onclick=()=>findOpenings(async saved=>{await refresh();if (visible()) detail(saved.id);});
  main.querySelector('#digests').onclick=()=>showDigests(data);
  main.querySelector('#boards').onclick=()=>showBoards(data);
  batch.elements.limit.oninput=updatePreview;
  bindForm(batch,fields=>preview(ready,Number(fields.limit)));
  search.oninput=stage.onchange=area.onchange=purpose.onchange=()=>{offset=0;renderRows();};
  date.onchange=()=>{if(date.value)refresh();};
  main.onclick=event=>{
    const link=event.target.closest('a[href^="#jobs/"]');
    if (!link || !visible() || event.ctrlKey || event.metaKey) return;
    event.preventDefault();
    detail(link.hash.split('/')[1]);
  };
  draw();
  if (id) {
    detail(id);
    dialog.addEventListener('close',()=>{
      if(location.hash==='#jobs/'+id) history.replaceState(null,'','#jobs');
    },{once:true});
  }
}
