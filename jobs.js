import {
  api, main, dialog, modal, toast, icon, bindForm, dateLabel, escapeText as esc, external, errorMessage
} from './ui.js';
import {rehearse} from './assist.js';
import {findPeople} from './people.js';
import {regions, ages} from './settings.js';
import {roleHeader, matchingOpenings, openingDetail, feedStatus, formQuestions} from './openings.js';

function payFields(job = {}) {
  return `<div class="pair">
    <label>Minimum (₹ LPA)<input name="min_pay" type="number" min="0.00001" step="0.00001" value="${job.min_pay ?? ''}"></label>
    <label>Maximum (₹ LPA)<input name="max_pay" type="number" min="0.00001" step="0.00001" value="${job.max_pay ?? ''}"></label>
    </div>`;
}

function tag(stage) {
  return `<span class="stage${['Failed','Check delivery'].includes(stage)?' attention':''}">${esc(stage)}</span>`;
}

function payTag(job) {
  return job.payHold ? `<span class="stage attention">${job.blocked?'Below target':'Pay review'}</span>` : '';
}

function copyLabel(item) {
  if (item.stage==='Applied' || item.stage==='Check delivery' && !item.recipient) return 'Application answers';
  return ['Check delivery','Failed'].includes(item.stage)?'Attempted message':'Sent message';
}

function jobRow(row, action, message, today) {
  const cold=row.purpose==='Cold email';
  const subject=message?.subject || row.subject;
  const address=message?.recipient || row.recipient || row.contact;
  const detail=action?.label || row.holdReason || (row.owner && (row.pending?'Check submission':'Reserved')) || (cold && address) || row.location || 'Location unlisted';
  const date=row.posted || row.submitted;
  const extra=row.alternatives?.length;
  return `<button type="button" class="job-row" aria-pressed="false">
      <span class="line"><strong>${esc(row.company)}</strong>
        ${date?`<time datetime="${esc(date)}">${dateLabel(date).replace(' '+today.slice(0,4),'')}</time>`:''}</span>
      <span class="row-title">${esc(cold && subject || row.title)}</span>
      <span class="row-foot">${row.stage?tag(row.stage):''}
        <span class="row-place">${esc(detail)}</span>${extra?`<small>+${extra}</small>`:''}</span>
    </button>`;
}

function emailContent(job, message) {
  const copy=message||job;
  const label=message?['Failed','Check delivery'].includes(job.delivery)?'Attempted message':'Sent message':'Saved draft';
  return `<article class="mail-copy">
    <div class="line"><span class="meta">${label}</span>
      ${message?.link?external(message.link,'Open thread'):''}</div>
    <h3>${esc(copy.subject)}</h3>
    <p class="meta">To ${esc(copy.recipient||job.contact||'—')}${message?.day && message.day!==job.submitted?' · '+dateLabel(message.day):''}</p>
    <p class="pre">${esc(copy.body)}</p>
    ${copy.resume?`<p class="meta">${icon('paperclip')} ${esc(copy.resume)}</p>`:''}
  </article>`;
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
    ${item.body?`<details class="copy"><summary>${copyLabel(item)}</summary>
      <p><strong>${esc(item.subject)}</strong></p><p class="pre">${esc(item.body)}</p></details>`:''}
    </article>`).join('');
  const archive = writing.map(item=>`<article class="event">
    <div class="meta">${esc(item.heading)}</div>
    <details class="copy"><summary>Unsent draft</summary>
      <p><strong>${esc(item.subject)}</strong></p><p class="pre">${esc(item.body)}</p></details>
    ${item.link?external(item.link,'Contact source'):''}
    </article>`).join('');
  return proofMarkup(receipts)+timeline+archive;
}

function addJob(cold,afterSave) {
  const form = modal(cold?'New cold email':'Add opening', `<form class="stack">
    <div class="pair"><label>Company<input name="company" maxlength="160" required autofocus></label>
      <label>Purpose<select name="purpose"><option>Application</option><option ${cold?'selected':''}>Cold email</option></select></label></div>
    <label>Role or inquiry<input name="title" maxlength="200" required></label>
    <label>Posting or recruiting source<input name="url" type="url" maxlength="2048" placeholder="https://" required></label>
    <label>Location<input name="location" list="cities" value="Gurugram" maxlength="200" required></label>
    <datalist id="cities"><option>Gurugram</option><option>Delhi NCR</option><option>Remote, India</option><option>Bengaluru</option><option>Elsewhere in India</option></datalist>
    <details><summary>Pay and notes</summary><div class="stack">
      ${payFields()}
      <label>Why it fits<textarea rows="3" name="note" maxlength="4000"></textarea></label>
    </div></details>
    <p role="alert" hidden></p><button class="primary">Save opening</button></form>`).querySelector('form');
  const update=()=>{
    const email=form.elements.purpose.value==='Cold email';
    dialog.querySelector('h2').textContent=email?'New cold email':'Add opening';
    form.querySelector('button').textContent=email?'Save & write email':'Save opening';
  };
  form.elements.purpose.onchange=update;
  update();
  bindForm(form,async fields=>{
    const saved = await api('jobs',{action:'add',...fields});
    dialog.close();
    await afterSave(saved);
  });
}

function outcomeForm(job,data) {
  const initial=job.pending?'Check delivery':job.stage==='Gmail draft'?'Emailed':['Ready to apply','Shortlisted','Form started','Drafting'].includes(job.stage)?
    job.purpose==='Cold email'?'Emailed':'Applied':job.stage;
  const options=data.stages.filter(stage=>!['Ready to apply','Gmail draft'].includes(stage)).map(stage=>
    `<option ${initial===stage?'selected':''}>${stage}</option>`).join('');
  return `<form id="outcome-form" class="stack">
    <div class="pair"><label>Stage<select name="stage">${options}</select></label>
    <label>Date<input type="date" name="day" value="${data.date}" max="${data.date}" required></label></div>
    <label id="hold-reason" hidden>Blocker<select name="reason"><option value="">Other</option>
      ${(data.formStops||[]).map(reason=>`<option ${reason===job.stop?'selected':''}>${esc(reason)}</option>`).join('')}</select></label>
    <label>Outcome or reason<textarea name="detail" rows="3" placeholder="What happened, and what needs a response?" maxlength="3000"></textarea></label>
    <label>Receipt or thread link<input name="link" type="url" placeholder="https://"></label>
    <div class="pair" id="interview-fields" hidden>
      <label>Interview type<select name="format"><option value="">Unspecified</option>
        ${data.interviewFormats.map(name=>`<option>${esc(name)}</option>`).join('')}</select></label>
      <label>Duration in minutes<input name="minutes" type="number" min="1" max="1440"></label>
    </div>
    <label id="offer-pay" hidden>Annual offer (₹ LPA)<input name="ctc" type="number" min="0.00001" step="0.00001" value="${job.ctc ?? ''}"></label>
    <div id="sent-copy" class="stack" hidden>
      <label>Recipient<input name="recipient" maxlength="254" value="${!job.blocked?esc(job.recipient):''}"></label>
      <label>Subject<input name="subject" maxlength="240" value="${!job.blocked?esc(job.subject):''}"></label>
      <label>Exact message sent<textarea name="body" rows="5" maxlength="10000">${!job.blocked?esc(job.body):''}</textarea></label>
    </div>
    <p role="alert" hidden></p><button class="primary">Record update</button>
    </form>`;
}

function overview(job, data, receipts, events) {
  const latest=events.find(e=>e.stage===job.stage);
  const application=events.find(e=>e.stage==='Applied' || e.stage==='Emailed');
  const round=job.stage==='Interview' && latest;
  return `<div class="stack">
    ${job.last_detail?`<section class="latest">
      <div class="line"><h3>${round?interviewLabel(round):'Latest update'}</h3>${latest?.day?`<span class="meta">${dateLabel(latest.day)}</span>`:''}</div>
      <p>${esc(round?.instruction || job.last_detail)}</p>
      ${latest?.link && latest.link!==job.url && !receipts.some(r=>r.reference===latest.link)?external(latest.link,round?'Open invitation':'View evidence'):''}
    </section>`:''}
    ${job.composed&&!job.blocked?`<div class="inline">
      ${external('https://mail.google.com/mail/#search/'+encodeURIComponent('in:drafts to:'+job.recipient),'Find draft')}
      ${external('https://mail.google.com/mail/#search/'+encodeURIComponent('in:sent to:'+job.recipient),'Check Sent')}
      <button id="discarded" type="button">Return unsent draft to editing</button></div>`:''}
    ${job.ctc?`<p>₹${job.ctc} LPA${data.campaign.currentPay?` · ${Math.round(100*(job.ctc/data.campaign.currentPay-1))}% change from ₹${data.campaign.currentPay} LPA`:''}</p>`:''}
    ${job.note?`<section><h3>${job.purpose==='Cold email'?'Outreach notes':'Role notes'}</h3><p class="pre">${esc(job.note)}</p></section>`:''}
    ${job.channel||receipts.length||job.contact?`<section><h3>${esc(job.channel||'Contact')}</h3>
      ${job.contact?`<p>${esc(job.contact)}</p>`:''}
      ${application?.resume?`<p class="meta">${icon('paperclip')} ${esc(application.resume)}</p>`:''}
      ${proofMarkup(receipts)}</section>`:''}
    <section class="notes">
      <div class="line"><h3>Notes &amp; follow-up</h3>
      <button id="edit-notes" class="text-link">Edit details</button></div>
      ${job.follow_date?`<p>Follow up on ${dateLabel(job.follow_date)}</p>`:''}
      ${job.private_note?`<p class="pre">${esc(job.private_note)}</p>`:''}
    </section></div>`;
}

function editForm(job) {
  return `<form id="edit-role" class="stack">
    <label>Follow up on<input type="date" name="follow_date" value="${esc(job.follow_date)}"></label>
    <label>Private notes<textarea name="private_note" rows="4" maxlength="10000">${esc(job.private_note)}</textarea></label>
    ${payFields(job)}
    <p role="alert" hidden></p><button class="primary">Save details</button>
  </form>`;
}

function draftForm(job) {
  return `<form id="draft-form" class="stack">
    ${job.lead?`<p class="meta">${esc(job.note)}</p>`:''}
    <label>Recipient<input type="email" name="recipient" maxlength="254" ${job.lead?'readonly':''} value="${esc(job.recipient || job.contact)}"></label>
    <label>Subject<input name="subject" maxlength="240" value="${esc(job.subject ?? (job.purpose==='Application'?'Application for '+job.title:''))}"></label>
    <div class="line"><label for="mail-body">Message</label><button type="button" class="text-link" id="suggest-email">Draft with assistant</button></div>
    <textarea id="mail-body" name="body" rows="10" maxlength="10000">${esc(job.body)}</textarea>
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
  modal('Interview guides', [...groups.values()].map(items=>{
    return `<section class="digest-group"><div class="meta">${dateLabel(items[0].day)}</div><h3>${esc(items[0].title)}</h3>
      ${digestCards(items)}</section>`;
  }).join('') || 'No interview digests recorded.', 'wide');
}

function showBoards(data,directory,changed) {
  const pauses=data.pauses||[];
  const panel=modal('Job boards',`<section class="stack" id="directory">
    <div class="line"><h3>Employer directory</h3>
      <button class="text-link" id="update-directory">${directory.version?'Update directory':'Load directory'}</button></div>
    <label class="search">${icon('magnifying-glass')}<input type="search" maxlength="120" id="directory-search" placeholder="Search employers" aria-label="Search employers"></label>
    <p class="meta" id="directory-count"></p>
    <div id="directory-results" aria-live="polite"></div>
    </section>
    <h3 class="subhead">Paused employers</h3>
    ${pauses.map((item,i)=>`<article class="board">
      <div class="line"><strong>${esc(item.company)}</strong>
      <button class="text-link" data-resume-employer="${i}">Resume</button></div>
      <p>${esc(item.reason)}</p>${item.review_on?`<p class="meta">Review on ${dateLabel(item.review_on)}</p>`:''}
    </article>`).join('')}
    <details class="board"><summary>Pause an employer</summary>
    <form class="stack" id="pause-employer">
      <div class="pair"><label>Employer<input name="company" maxlength="200" required></label>
      <label>Review on (optional)<input type="date" name="review_on" min="${data.date}"></label></div>
      <label>Reason<input name="detail" maxlength="500" required></label>
      <p class="meta">Stops new reservations and email batches until you resume this employer.</p>
      <p role="alert" hidden></p><button>Pause employer</button>
    </form></details><h3 class="subhead">Sources</h3><div id="scan-sources">${feedStatus(directory.feeds)}</div><h3 class="subhead">Board notes</h3>`+data.boards.map(item=>
    `<article class="board"><div class="line"><strong>${esc(item.board)}</strong><span class="meta">Checked ${dateLabel(item.day)}</span></div>
      <p>${esc(item.observation)}</p></article>`).join(''), 'wide');
  const query=panel.querySelector('#directory-search');
  const update=panel.querySelector('#update-directory');
  const results=panel.querySelector('#directory-results');
  let timer;
  function render(next) {
    directory=next;
    const version=next.version;
    query.disabled=!version;
    update.textContent=version?'Update directory':'Load directory';
    panel.querySelector('#directory-count').innerHTML=version?
      `${next.total.toLocaleString()} boards · ${next.scannable.toLocaleString()} supported for scans · ${external('https://github.com/career-ops-hq/career-ops/tree/'+version.revision+'/employers','career-ops')} · ${external('https://creativecommons.org/licenses/by/4.0/','CC BY 4.0')} · ${dateLabel(version.updated)}`:
      'Load public employer links from GitHub to search on this Mac.';
    results.innerHTML=next.boards.map((b,i)=>`<article class="board line">
      <span class="grow"><strong>${esc(b.company)}</strong><br>${external(b.url,new URL(b.url).hostname)}</span>
      ${b.followed || b.canFollow?`<button data-follow="${i}">${b.followed?'Remove from scans':'Add to scans'}</button>`:
        `<span class="meta">${b.tracked?'In scans':'Open manually'}</span>`}</article>`).join('') ||
      (query.value.trim()?'<p class="meta">No matching employers.</p>':'');
  }
  render(directory);
  async function lookup() {
    const text=query.value.trim();
    try {
      const next=await api('employers?q='+encodeURIComponent(text));
      if (query.isConnected && query.value.trim()===text) render(next);
    } catch(e) {toast(e.message);}
  }
  query.oninput=()=>{
    clearTimeout(timer);
    results.replaceChildren();
    timer=setTimeout(lookup,180);
  };
  update.onclick=results.onclick=async event=>{
    const button=event.target.closest('button');
    if (!button) return;
    const board=directory.boards[button.dataset.follow];
    clearTimeout(timer);
    update.disabled=results.inert=query.readOnly=true;
    try {
      const action=button===update?'sync':board.followed?'unfollow':'follow';
      const state=await api('employers',{action,url:board?.url});
      await changed(true);
      if (!query.isConnected) return;
      const latest=await api('employers');
      if (query.value.trim()) await lookup();
      else render(latest);
      panel.querySelector('#scan-sources').innerHTML=feedStatus(latest.feeds);
      toast(action==='sync'?state.updated?'Directory updated.':'Directory already up to date.':
            action==='follow'?'Added to the next refresh.':'Removed from scans.');
    } catch(e) {toast(e.message);}
    finally {update.disabled=results.inert=query.readOnly=false;}
  };
  bindForm(panel.querySelector('#pause-employer'),async fields=>{
    await api('jobs',{action:'pause_employer',...fields});
    await changed();
  });
  for (const button of panel.querySelectorAll('[data-resume-employer]')) button.onclick=async()=>{
    const item=pauses[Number(button.dataset.resumeEmployer)];
    if (!confirm('Have you checked that the restriction for '+item.company+' is resolved?')) return;
    try {
      await api('jobs',{action:'resume_employer',company:item.company,changed:item.changed});
      await changed();
    } catch(e) {toast(e.message);}
  };
}

function dailyEvidence(data,open) {
  const groups=new Map(['Portal','Application email','Cold email','Failed','Check delivery'].map(k=>[k,[]]));
  const attempts=new Map();
  for (const event of data.events) {
    if (['Failed','Check delivery'].includes(event.stage) && !attempts.has(event.job)) attempts.set(event.job,event.day);
  }
  for (const job of data.jobs) {
    const excluded=['Failed','Check delivery'].includes(job.delivery);
    const day=job.submitted || (excluded && attempts.get(job.id));
    if (day===data.selectedDay) groups.get(excluded?job.delivery:job.channel).push(job);
  }
  const button=main.querySelector('#daily-evidence');
  const excluded=groups.get('Failed').length+groups.get('Check delivery').length;
  const goals=[['applications','Applications'],['cold','Cold emails']];
  main.querySelector('#targets').innerHTML=goals.map(([key,label])=>
    `<div class="goal-count">${label}<b>${data.counts[key]} / ${data.targets[key]}</b></div>`).join('');
  button.innerHTML=`<span>Activity${excluded?'<small>'+excluded+' excluded</small>':''}</span>${icon('caret-right')}`;
  button.setAttribute('aria-label',`Activity for ${dateLabel(data.selectedDay)}, ${excluded} excluded`);
  button.onclick=()=>{
    const panel=modal('Outreach · '+dateLabel(data.selectedDay),[...groups].map(([label,items])=>items.length?`
      <details class="daily-group" ${['Portal','Failed','Check delivery'].includes(label)?'open':''}>
        <summary>${esc(label)} · ${items.length}${['Failed','Check delivery'].includes(label)?' excluded':''}</summary>
        ${items.map(job=>`<button class="queue-row" data-history="${job.id}">
          <span class="grow"><strong>${esc(job.company)}</strong><span class="meta">${esc(job.title)}</span>
          ${job.stage==='Failed' && job.last_detail?`<span class="meta">${esc(job.last_detail)}</span>`:''}</span>
          ${icon('caret-right')}</button>`).join('')}
      </details>`:'').join('') || '<p>No outreach recorded for this date.</p>','job-dialog');
    for (const role of panel.querySelectorAll('[data-history]')) role.onclick=()=>open(role.dataset.history,'Activity');
  };
}

function resultsTable(label, rows) {
  return `<table><thead><tr><th>${label}</th><th>Counted</th><th>Failed</th><th>Responses</th><th>Interviews</th><th>Offers</th></tr></thead>
    <tbody>${rows.map(([name,row])=>`<tr><th>${esc(name)}</th><td>${row.sent}</td><td>${row.failed??0}</td><td>${row.replies}</td>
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
      </div>
        <span class="meta">${Object.entries(c.formats).filter(([mode,n])=>n || mode==='Live interview').map(([mode,n])=>
          `${n} ${esc(mode==='AI interview'?mode:mode.toLowerCase())}${n!==1 && mode!=='Unspecified'?'s':''}`).join(' · ')}</span></div>
    <div><span class="meta">Senior role · by ${dateLabel(c.hireBy)}</span>
      <h3>${hired.length?esc(hired.map(j=>j.company).join(', '))+' · accepted':`${c.offers.length} ${c.offers.length===1?'offer':'offers'} <span>· aiming for ₹${c.targetPay} LPA+</span>`}</h3></div>
    <div><span class="meta">Last 30 days · all channels</span>
      <h3>${total('replies')} <span>${total('replies')===1?'response':'responses'} from ${total('sent')} contacts</span></h3></div>
    </div>
    <details class="conversions"><summary>Results by channel and résumé ${icon('caret-down')}</summary>
      <p class="meta">First contacts since ${dateLabel(c.since)}. Each role counts once. A reply, interview or offer counts as a response. Receipts, bounces and delivery holds are excluded from responses.</p>
      ${resultsTable('Channel',rows)}
      ${Object.keys(c.resumes).length?resultsTable('Résumé',Object.entries(c.resumes)):''}
      ${[...new Set([...c.invited,...c.offers,...c.accepted])].map(id=>{
        const job=data.jobs.find(j=>j.id===id);
        return `<a href="#jobs/${id}" class="text-link">${esc(job.company)} · ${esc(job.title)} ${icon('arrow-right')}</a>`;
      }).join('')}
    </details>`;
}

const views=[
  ['openings','Find openings','Find'],
  ['tracker','All tracked','All'],
  ['applications','Applications','Applications'],
  ['cold','Cold emails','Emails'],
  ['actions','Next actions','Actions']
];

function workspace(data) {
  return `<div class="job-hub">
    <aside class="job-rail">
      <h1>Job search</h1>
      <div class="job-views" role="group" aria-label="Job views">
        ${views.map(([key,label,short])=>`<button data-view="${key}" aria-label="${label}" ${key==='openings'?'id="find-jobs"':''}>
          <span>${label}</span><span class="short-label">${short}</span><small></small></button>`).join('')}
      </div>
      <div class="job-tools">
        <button id="people" aria-label="Find people"><span>Find people</span><span class="short-label">People</span></button>
        <button id="digests" aria-label="Interview guides"><span>Interview guides</span><span class="short-label">Prep</span></button>
        <button id="boards" title="Job boards" aria-label="Job boards"><span>Job boards</span><span class="short-label">Boards</span></button>
        <button id="results" title="Results" aria-label="Results">Results</button>
      </div>
      <section class="job-goals" aria-label="Daily goals">
        <div class="line"><h2>Daily goals</h2>
          <input type="date" id="goal-date" aria-label="Daily totals date" max="${data.date}" value="${data.date}"></div>
        <div id="targets"></div>
        <button class="text-link" id="daily-evidence"></button>
      </section>
    </aside>
    <section class="job-desk" aria-label="Jobs">
      <div class="job-toolbar">
        <form id="job-controls">
          <label class="search">${icon('magnifying-glass')}<input id="job-search" type="search" placeholder="Search roles, companies or messages" aria-label="Search jobs"></label>
          <select id="job-filter" aria-label="Job status"><option value="">All stages</option>${data.stages.map(stage=>`<option>${esc(stage)}</option>`).join('')}<optgroup label="On hold by blocker"></optgroup></select>
          <select name="focus" aria-label="Role focus" hidden><option value="">All roles</option>
            <option value="priority">Top picks</option><option value="level">SDE / MTS II–III</option>
            <option value="ai">AI &amp; ML</option><option value="senior">Senior roles</option><option value="both">Senior AI</option></select>
          <select id="area-filter" aria-label="Location"><option value="">All locations</option><option>Gurugram</option><option>Delhi NCR</option><option>Remote</option><option>Bengaluru</option></select>
          <button type="button" id="more-filters" aria-label="More filters" aria-expanded="false" aria-controls="feed-filters" hidden>${icon('funnel-simple')}<span>Filters</span></button>
        </form>
        <button id="sync-jobs" aria-label="Refresh tracker" title="Refresh tracker">${icon('arrows-clockwise')}</button>
        <button id="add-job"></button>
      </div>
      <div id="feed-filters" hidden>
        <select name="source" form="job-controls" aria-label="Listing source">
          <option value="live">Latest scan</option><option value="saved">Saved listings</option></select>
        <select name="scope" form="job-controls" aria-label="Search region">${regions}</select>
        <select name="age" form="job-controls" aria-label="Posting age">${ages}</select>
        <label class="check"><input name="stretch" form="job-controls" type="checkbox"> Include stretch roles</label>
        <label class="check"><input name="fresh" form="job-controls" type="checkbox"> Hide employers contacted in the last 30 days</label>
      </div>
      <form id="batch-form" class="inline" hidden><label>Batch limit<input name="limit" type="number" min="1" max="50" value="${data.available.applications||data.available.cold||1}" required></label>
        <button id="batch-preview">Preview batch</button></form>
      <p role="alert" id="job-error" hidden></p>
      <div class="job-split">
        <section class="results-list" aria-label="Matching roles">
          <div class="result-head line"><span id="job-total" role="status"></span>
            <label><select id="job-sort" aria-label="Sort results"></select></label></div>
          <div id="pipeline"></div>
          <div id="job-pages"></div>
        </section>
        <article class="reader-pane" aria-label="Selected role" tabindex="-1">
          <button id="back-list" class="text-link">${icon('arrow-left')} Back to results</button>
          <div id="job-reader"></div>
        </article>
      </div>
    </section>
  </div>`;
}

export async function jobs(id, visible) {
  let [data,setup]=await Promise.all([api('jobs'),api('applications/setup')]);
  if (!visible()) return;
  main.innerHTML=workspace(data);
  const hub=main.querySelector('.job-hub');
  const $=selector=>hub.querySelector(selector);
  const controls=$('#job-controls');
  const filters=controls.elements;
  filters.scope.value=data.preferences.scope;
  filters.age.value=data.preferences.age || '';
  filters.stretch.checked=data.preferences.stretch;
  filters.fresh.checked=data.preferences.fresh;
  const search=$('#job-search');
  const stage=$('#job-filter');
  const area=$('#area-filter');
  const sort=$('#job-sort');
  const date=$('#goal-date');
  const batch=$('#batch-form');
  const previewButton=$('#batch-preview');
  const reader=$('#job-reader');
  const pane=$('.reader-pane');
  const list=$('#pipeline');
  const pager=$('#job-pages');
  const sync=$('#sync-jobs');
  const error=$('#job-error');
  const size=20;
  let view, feed, loadingFeed=false, matches=[], ready=[], offset=0, active, section;
  let actions, messages;
  const browsing=()=>view==='openings';
  const key=row=>row.id || row.posting;
  const filterState=new Map();

  function useGmailAccount(container) {
    if (!setup.gmail?.sender) return;
    // Account numbers vary across browsers. Keep the saved evidence unchanged.
    for (const link of container.querySelectorAll('a[href^="https://mail.google.com/mail/"]')) {
      if (!link.hash || link.search || !/^\/mail\/(?:u\/\d+\/)?$/.test(link.pathname)) continue;
      link.pathname='/mail/';
      link.search=new URLSearchParams({authuser:setup.gmail.sender});
    }
  }

  function indexJobs() {
    const counts={tracker:data.jobs.length,applications:0,cold:0,actions:0};
    const due=data.actions.filter(action=>action.priority<9);
    actions=new Map((due.length?due:data.actions).map(item=>[item.job,item]));
    counts.actions=actions.size;
    messages=new Map();
    for (const item of data.events) {
      if (item.body && item.recipient && !messages.has(item.job)) messages.set(item.job,item);
    }
    for (const row of data.jobs) counts[row.purpose==='Cold email'?'cold':'applications']++;
    const reasons=new Set(data.jobs.map(job=>job.holdReason).filter(Boolean));
    const previous=stage.value;
    const holds=stage.querySelector('optgroup');
    holds.replaceChildren(...[...reasons].sort().map(key=>new Option(key,'hold/'+key)));
    holds.hidden=!reasons.size;
    stage.value=previous;
    if (stage.selectedIndex<0) stage.value='';
    for (const button of hub.querySelectorAll('[data-view]')) {
      button.querySelector('small').textContent=counts[button.dataset.view]??'';
    }
    dailyEvidence(data,openTracked);
  }

  function updatePreview() {
    const count=batch.elements.limit.validity.valid ? Math.min(ready.length,batch.elements.limit.valueAsNumber) : 0;
    previewButton.textContent=`Preview batch (${count})`;
    previewButton.disabled=!count;
    batch.hidden=!ready.length;
  }

  function filterJobs() {
    const words=search.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
    const locations=[null,/gurugram|gurgaon/i,/delhi|noida|ncr|faridabad|ghaziabad/i,/remote/i,/bengaluru|bangalore/i];
    const areaMatch=row=>!area.selectedIndex || locations[area.selectedIndex].test(row.location);
    if (browsing()) {
      matches=feed?matchingOpenings(feed,row=>{
        if (!areaMatch(row)) return false;
        const text=[row.company,row.title,row.location,row.summary,row.requirement,...(row.skills||[])].join(' ').toLowerCase();
        return words.every(word=>text.includes(word));
      },filters,sort.value):[];
    } else {
      const history=new Map();
      if (words.length) for (const item of [...data.events,...data.writing]) {
        history.set(item.job,[history.get(item.job),item.heading,item.subject,item.body,item.recipient,item.detail,item.resume].join(' '));
      }
      const reason=stage.value.startsWith('hold/')?stage.value.slice(5):'';
      matches=data.jobs.filter(row=>{
        if (view==='actions' && !actions.has(row.id) || view==='cold' && row.purpose!=='Cold email' ||
            view==='applications' && row.purpose!=='Application' || !areaMatch(row)) return false;
        if (reason?row.holdReason!==reason:stage.value && row.stage!==stage.value) return false;
        if (!words.length) return true;
        const text=[row.company,row.title,row.location,row.note,row.private_note,row.url,row.practice,row.recipient,
          row.subject,row.body,row.contact,row.stage,row.holdReason,row.channel,actions.get(row.id)?.label,history.get(row.id)].join(' ').toLowerCase();
        return words.every(word=>text.includes(word));
      });
      if (sort.value==='priority') {
        const rank=row=>Math.min(actions.get(row.id)?.priority??10,view==='actions'?10:2);
        matches.sort((a,b)=>rank(a)-rank(b));
      }
      if (sort.value==='recent') matches.sort((a,b)=>b.updated.localeCompare(a.updated));
      if (sort.value==='submitted') matches.sort((a,b)=>b.submitted.localeCompare(a.submitted)||b.updated.localeCompare(a.updated));
      if (sort.value==='follow') matches.sort((a,b)=>(a.follow_date||'9999-12-31').localeCompare(b.follow_date||'9999-12-31'));
    }
    if (sort.value==='company') matches.sort((a,b)=>a.company.localeCompare(b.company));
    const left={...data.available}, seen=new Set();
    ready=matches.filter(job=>{
      if (!job.ready) return false;
      const channel=job.purpose==='Cold email'?'cold':'applications';
      const address=job.recipient.toLowerCase();
      if (!left[channel] || seen.has(address) || seen.has(job.posting)) return false;
      left[channel]--;
      seen.add(address);
      seen.add(job.posting);
      return true;
    });
    updatePreview();
  }

  function listHash() {
    return view==='tracker'?'#jobs':'#jobs/'+view;
  }

  function backToList() {
    hub.classList.remove('reading-role');
    history.replaceState(null,'',listHash());
    const row=list.querySelector('[aria-pressed=true]');
    row?.focus({preventScroll:true});
    row?.scrollIntoView({block:'nearest'});
  }

  function select(row,tab,explicit=false) {
    active=key(row);
    for (const [i,button] of list.querySelectorAll('.job-row').entries()) {
      button.setAttribute('aria-pressed',String(key(matches[offset+i])===active));
    }
    if (browsing()) reader.innerHTML=openingDetail(row);
    else detail(row,tab);
    pane.scrollTop=0;
    if (explicit) {
      hub.classList.add('reading-role');
      if (row.id) history.replaceState(null,'','#jobs/'+row.id);
      if ($('#back-list').offsetWidth) pane.focus({preventScroll:true});
    }
  }

  function renderRows(pick,tab) {
    if (browsing() && !feed) {
      active=pick;
      $('#job-total').textContent='Loading openings…';
      pager.hidden=true;
      list.replaceChildren();
      reader.replaceChildren();
      return;
    }
    const total=matches.length;
    const unit=browsing()?(feed.source==='saved'?'saved listing':'opening'):view==='cold'?'email':view==='actions'?'action':'role';
    $('#job-total').textContent=`${total} ${unit}${total===1?'':'s'}`;
    const found=pick?matches.findIndex(row=>key(row)===pick):-1;
    if (found>=0) offset=Math.floor(found/size)*size;
    if (offset>=total) offset=0;
    const shown=matches.slice(offset,offset+size);
    list.innerHTML=shown.map(row=>jobRow(row,view==='actions' && actions.get(row.id),messages.get(row.id),data.date)).join('');
    if (found<0) {
      list.scrollTop=0;
      hub.classList.remove('reading-role');
      history.replaceState(null,'',listHash());
    }
    pager.innerHTML=`<button class="icon-btn" aria-label="Previous page" id="prev-jobs" ${offset?'':'disabled'}>${icon('caret-left')}</button>
      <span>${offset+1}–${offset+shown.length} of ${total}</span>
      <button class="icon-btn" aria-label="Next page" id="next-jobs" ${offset+size>=total?'disabled':''}>${icon('caret-right')}</button>`;
    pager.hidden=total<=size;
    if (!shown.length) {
      active=null;
      list.innerHTML=`<div class="empty">No matching ${unit}s.<br><button id="clear-jobs" class="text-link">Clear filters</button></div>`;
      reader.innerHTML='';
      return;
    }
    const row=found>=0?matches[found]:shown[0];
    select(row,found>=0?tab:undefined);
    if (found>=0) list.querySelector('[aria-pressed=true]').scrollIntoView({block:'nearest'});
  }

  function redraw(pick,tab) {
    filterJobs();
    renderRows(pick,tab);
  }

  function openTracked(jobId,tab) {
    if (dialog.open) dialog.close();
    const job=data.jobs.find(job=>job.id===jobId);
    if (!job) return toast('This role could not be found.');
    if (!browsing() && matches.some(job=>job.id===jobId)) {
      renderRows(jobId,tab);
    } else {
      changeView(job.purpose==='Cold email'?'cold':'applications',jobId,tab);
    }
    hub.classList.add('reading-role');
    history.replaceState(null,'','#jobs/'+jobId);
  }

  function changeView(next,pick,tab) {
    if (view) filterState.set(view,{term:search.value,area:area.value,stage:stage.value,sort:sort.value,offset,active,section});
    view=next;
    const saved=pick?null:filterState.get(next);
    const find=browsing();
    const cold=view==='cold';
    for (const button of hub.querySelectorAll('[data-view]')) button.setAttribute('aria-pressed',String(button.dataset.view===view));
    search.placeholder=find?'Search jobs or skills':cold?'Search emails':'Search jobs or emails';
    search.value=saved?.term||'';
    area.value=saved?.area||'';
    stage.value=saved?.stage||'';
    stage.hidden=find;
    filters.focus.hidden=!find;
    $('#more-filters').hidden=!find;
    $('#feed-filters').hidden=!find || $('#more-filters').getAttribute('aria-expanded')!=='true';
    const label=cold?'New cold email':'Add opening';
    $('#add-job').setAttribute('aria-label',label);
    $('#add-job').innerHTML=icon('plus')+'<span>'+label+'</span><span class="short-label">'+(cold?'New email':'Add')+'</span>';
    sync.title=find?'Refresh openings':'Refresh tracker';
    sync.setAttribute('aria-label',sync.title);
    sync.disabled=find && loadingFeed;
    const order=find?{rank:'Best match',new:'Newest first'}:
      {priority:'Priority',recent:'Last updated',submitted:'Last submitted',follow:'Follow-up date',location:'Location'};
    sort.innerHTML=Object.entries({...order,company:'Company'}).map(([value,label])=>`<option value="${value}">${label}</option>`).join('');
    if (saved) sort.value=saved.sort;
    else if (cold) sort.value='submitted';
    offset=saved?.offset||0;
    error.hidden=true;
    hub.classList.remove('reading-role');
    history.replaceState(null,'',listHash());
    redraw(pick||saved?.active,tab||saved?.section);
    if (find && !loadingFeed && !feed) loadFeed(false,saved?filters.source.value:undefined);
  }

  async function loadFeed(scan,source=feed?.source) {
    if (loadingFeed) return;
    loadingFeed=sync.disabled=true;
    error.hidden=true;
    try {
      filters.scope.disabled=filters.source.disabled=true;
      const scope=filters.scope.value;
      const next=scan?await api('openings',{action:'refresh',scope}):
        await api('openings?scope='+scope+(source?'&source='+source:''));
      if (!visible()) return;
      feed=next;
      filters.source.value=feed.source;
      const picks=filters.focus.querySelector('[value=priority]');
      picks.disabled=feed.source==='saved' || feed.scope!=='india' || data.preferences.years===null;
      if (picks.disabled && filters.focus.value==='priority') filters.focus.value='';
      if (browsing()) redraw(active);
      if (feed.source==='saved') return;
      const live=feed.feeds.filter(f=>f.available && !f.reason).length;
      const status=`${live} of ${feed.feeds.length} boards reached.`;
      if (browsing() && live<feed.feeds.length) {
        error.textContent=status+(feed.feeds.some(f=>!f.checked && !f.reason)?' Refresh to check new boards.':' See Job boards for paused sources and retry times.');
        error.hidden=false;
      } else if (scan) toast(status);
    } catch(e) {
      if (!visible() || !browsing()) return;
      if (feed) {
        filters.scope.value=feed.scope;
        filters.source.value=feed.source;
        filterLabel();
      }
      errorMessage(e,error);
      if (!feed) $('#job-total').textContent='Refresh to retry.';
    } finally {
      loadingFeed=false;
      filters.scope.disabled=filters.source.disabled=false;
      if (browsing()) sync.disabled=false;
    }
  }

  async function refresh(jobId,tab) {
    const selected=date.value||data.date;
    const next=await api(selected===data.date?'jobs':'jobs?day='+selected);
    if (!visible() || (date.value||data.date)!==selected) return;
    data=next;
    date.max=data.date;
    date.value=data.selectedDay;
    indexJobs();
    if (jobId || !browsing()) feed=null;
    if (jobId) {
      if (!browsing()) filterJobs();
      return openTracked(jobId,tab);
    }
    redraw(active,section);
  }

  function record(job,save) {
    const panel=modal('Record outcome',`<p>${esc(job.company)} · ${esc(job.title)}</p>${outcomeForm(job,data)}`,'job-dialog');
    const outcome=panel.querySelector('#outcome-form');
    const select=outcome.elements.stage;
    select.onchange=()=>{
      outcome.querySelector('#hold-reason').hidden=outcome.elements.reason.disabled=select.value!=='On hold';
      outcome.querySelector('#interview-fields').hidden=select.value!=='Interview';
      outcome.elements.minutes.disabled=select.value!=='Interview';
      outcome.querySelector('#sent-copy').hidden=!['Emailed','Followed up'].includes(select.value);
      outcome.querySelector('#offer-pay').hidden=!['Offer','Accepted'].includes(select.value);
    };
    select.onchange();
    bindForm(outcome,fields=>{
      if (fields.stage==='Emailed' && job.body && !fields.detail.trim() && !fields.link.trim()) {
        throw new Error('Add the Sent link or describe how you confirmed the send.');
      }
      return save('stage',fields,'Outcome recorded.','Activity');
    });
  }

  function preview(selected,limit) {
    const chosen=selected.slice(0,limit);
    const drafts=chosen.map(({id,version,url,recipient,subject,body})=>({id,version,url,recipient,subject,body,verified:true}));
    const panel=modal(drafts.length===1?'Review email':'Review batch',`<div class="stack">
      <p class="callout">${setup.gmail ? `Gmail · ${esc(setup.gmail.sender)}<br>Review the attachment and send in Orca, then record the Sent link. Drafts don’t count toward daily goals.` :
      setup.ready ? `From ${esc(setup.sender)} · ${esc(setup.resume)}` :
      'To send here, configure the mail account and résumé on this Mac. Your draft is saved.'}</p>
        ${chosen.map((job,i)=>`<article class="event">
        <strong>${esc(job.company)} · ${esc(job.title)}</strong>
        <p>To ${esc(job.recipient)}</p><p>${esc(job.subject)}</p><p class="pre">${esc(job.body)}</p>
        ${setup.gmail?`<label class="resume-select">Gmail attachment<select name="resume">${(setup.gmail.choices||[setup.gmail.resume]).map(name=>
          `<option>${esc(name)}</option>`).join('')}</select></label><button class="primary" data-gmail="${i}">Prepare in Gmail</button>`:''}
        </article>`).join('')}
      <p role="alert" hidden></p><div class="inline"><button id="back-preview">Back</button>
      <button id="confirm-send" class="primary" ${setup.ready?'':'hidden disabled'}>Send ${drafts.length} ${drafts.length===1?'email':'emails'}${setup.gmail?' via '+esc(setup.sender)+' · '+esc(setup.resume):''}</button></div>
      </div>`,'wide');
    panel.querySelector('#back-preview').onclick=()=>dialog.close();
    const lock=()=>{
      for (const el of panel.querySelectorAll('button,select')) el.disabled=true;
      dialog.oncancel=e=>e.preventDefault();
    };
    for (const button of panel.querySelectorAll('[data-gmail]')) button.onclick=async()=>{
      const draft=drafts[Number(button.dataset.gmail)];
      const resume=button.closest('article').querySelector('select').value;
      lock();
      button.textContent='Preparing in Orca…';
      let message='Gmail draft ready in Orca.';
      try {
        await api('applications/gmail',{drafts:[draft],resume});
      } catch(e) {message=e.message;}
      dialog.oncancel=null;
      dialog.close();
      try {await refresh(draft.id);}
      catch {message+=' Refresh the tracker and check Gmail before retrying.';}
      toast(message);
    };
    panel.querySelector('#confirm-send').onclick=async()=>{
      lock();
      try {
        const result=await api('applications/send',{drafts,limit});
        const sent=result.results.filter(row=>row.status==='sent' && !row.previous).length;
        const held=result.results.filter(row=>row.status==='uncertain' || row.previous).length;
        dialog.close();
        toast(`${sent} accepted by mail server. ${held} to verify. ${drafts.length-sent-held} rejected.`);
        await refresh().catch(e=>errorMessage(e,error));
      } catch(failure) {
        errorMessage(failure,panel.querySelector('[role=alert]'));
        panel.querySelector('#back-preview').disabled=false;
        panel.querySelector('[data-close]').disabled=false;
      } finally {dialog.oncancel=null;}
    };
  }

  function detail(job,tab) {
    const jobId=job.id;
    const cold=job.purpose==='Cold email';
    const interview=job.stage==='Interview';
    const events=data.events.filter(row=>row.job===jobId);
    const receipts=data.receipts.filter(r=>r.job===jobId);
    const message=messages.get(jobId);
    const canDraft=!job.blocked && !job.composed && !job.owner && !job.pause && !job.discovery && !['On hold','Closed'].includes(job.stage);
    const personal=job.owner==='Personal review';
    const canApply=!cold && (canDraft || personal) && !job.payHold && !job.pending && !job.pause;
    const reserve=canApply && !job.owner && ['Form started','Shortlisted'].includes(job.stage);
    const atLimit=(job.ready || reserve) && !data.available[cold?'cold':'applications'];
    const tabs=['Overview'];
    if (message || job.subject || job.body) tabs.push(message?'Message':'Draft');
    tabs.push('Activity');
    section=tabs.includes(tab)?tab:cold && tabs.length>2?tabs[1]:'Overview';
    const content=section==='Overview'?overview(job,data,receipts,events):
      section==='Activity'?historyMarkup(events,data.writing.filter(row=>row.job===jobId),receipts):emailContent(job,message);
    const primary=interview?`<button class="primary" data-prep>Interview prep</button>`:
      job.ready?`<button class="primary" id="single-preview" ${atLimit?'disabled':''}>Review &amp; send</button>`:
      canApply?external(job.url,job.stage==='Form started'?'Continue application':'Apply on site','primary'):'';
    const draft=canDraft?`<button id="draft-email" class="${cold&&!primary?'primary':''}">${job.subject||job.body?'Edit draft':'Write email'}</button>`:'';
    const buttons=`${primary}${job.form && canApply?`<button data-form-check="${esc(job.posting)}">Check form</button>`:''}
      ${reserve?`<button id="reserve-form" ${atLimit?'disabled':''}>Reserve</button>`:''}${draft}
      <button id="record" class="${!primary&&!draft?'primary':''}">Record outcome</button>
      ${!canApply || job.ready?external(job.url,cold?'Source':'Open posting'):''}`;
    reader.innerHTML=`${roleHeader(job,tag(job.stage)+payTag(job),buttons)}
      <div class="tabs" role="group" aria-label="Role details">
        ${tabs.map(name=>`<button data-section="${name}" aria-pressed="${name===section}">${name}</button>`).join('')}
        ${!interview?'<button data-prep>Interview prep</button>':''}
      </div>
      <div class="job-detail">
        ${job.discovery?`<p class="pay-warning">Found on ${esc(job.discovery)}. Save the employer’s direct posting before applying.</p>`:''}
        ${atLimit?'<p class="pay-warning">Today’s slots are used or reserved.</p>':''}
        ${job.owner?`<div class="pay-warning">
          ${job.pending?'Submission unconfirmed. Check for a receipt before doing anything else.':
          `${personal?'Reserved for personal review':'Reserved by another run'} · ${dateLabel(job.claimed)} <button id="release-form">Release</button>`}</div>`:''}
        ${job.holdReason && job.holdReason!=='Review details'?`<p class="pay-warning">${job.stop?'':'From notes · '}${esc(job.holdReason)}</p>`:''}
        ${job.pause?`<p class="pay-warning">Paused · ${esc(job.pause)}</p>`:''}
        ${job.priorContact && !job.blocked?'<p class="pay-warning">This inbox has prior outreach. Review the earlier thread before contacting the team.</p>':''}
        ${job.payHold && !job.blocked?`<div class="pay-warning"><p>The published ceiling of ₹${job.max_pay} LPA falls below your ₹${job.payFloor} LPA target. This role is held out of batches.</p>
          <button id="review-pay">Include despite lower pay</button></div>`:''}
        ${section==='Message' && ['Check delivery','Failed'].includes(job.delivery)?`<p class="pay-warning">${esc(events.find(e=>e.stage===job.delivery)?.detail || job.delivery)}</p>`:''}
        ${content}
      </div>`;
    useGmailAccount(reader);
    const save=async (action,fields,message,next='Overview')=>{
      await api('jobs',{action,id:jobId,version:job.version,...fields});
      await refresh(jobId,next);
      toast(message);
    };
    for (const button of reader.querySelectorAll('[data-section]')) button.onclick=()=>{
      detail(job,button.dataset.section);
      reader.querySelector('[aria-pressed=true]').focus({preventScroll:true});
    };
    $('[data-prep]').onclick=()=>prepare(job);
    $('#record').onclick=()=>record(job,save);
    if (reserve) $('#reserve-form').onclick=()=>save('reserve',{owner:'Personal review'},'Reserved for personal review.').catch(e=>errorMessage(e,error));
    const releaseForm=$('#release-form');
    if (releaseForm) releaseForm.onclick=()=>{
      if (confirm('Have you checked with the reviewer and verified that nothing was submitted?')) {
        save('release_form',{owner:job.owner,unsent:true},'Reservation released.').catch(e=>errorMessage(e,error));
      }
    };
    const edit=$('#edit-notes');
    if (edit) edit.onclick=()=>{
      const form=modal('Edit details · '+job.company,editForm(job)).querySelector('form');
      bindForm(form,fields=>save('edit',{...fields,practice:job.practice},'Details saved.'));
    };
    const release=$('#discarded');
    if (release) release.onclick=async()=>{
      if (!confirm('Have you checked Gmail Sent, confirmed nothing was sent and discarded any Gmail draft for this role?')) return;
      try {await save('release',{discarded:true},'Draft returned to Orbit.','Draft');}
      catch(e){toast(e.message);}
    };
    const pay=$('#review-pay');
    if (pay) pay.onclick=()=>save('pay',{},'Salary reviewed.').catch(e=>errorMessage(e,error));
    if (job.ready) $('#single-preview').onclick=()=>preview([job],1);
    if (canDraft) $('#draft-email').onclick=()=>{
      const form=modal((cold?'Cold email':'Application email')+' · '+job.company,
        `<div class="line draft-source"><strong>${esc(job.title)}</strong>${external(job.url,'Source')}</div>${draftForm(job)}`,'job-dialog').querySelector('form');
      const verified=form.elements.verified;
      form.querySelector('#suggest-email').onclick=()=>rehearse(
        [job.company,job.title,job.location].filter(Boolean).join(' · '),
        `Write a brief ${cold?'cold introduction':'application email'} for this role. Give only the plain-text message body. Leave placeholders for missing candidate facts, links and signature. Do not claim an attachment.`,
        form.elements.body);
      form.oninput=e=>{if(e.target!==verified) verified.checked=false;};
      bindForm(form,fields=>save('draft',{...fields,verified:!!fields.verified},'Draft saved.','Draft'));
    };
  }

  function prepare(job,selected) {
    const panel=modal('Interview prep · '+job.company,`<h3>${esc(job.title)}</h3>${practice(job,data,selected)}`,'job-dialog');
    useGmailAccount(panel);

    const prep=panel.querySelector('#prep');
    if (prep.elements.question) {
      const field=prep.elements.question;
      const initial=field.value;
      function change(next) {
        if (prep.elements.practice.value!==prep.elements.practice.defaultValue) {
          field.value=initial;
          toast('Save your answer before changing questions.');
          return;
        }
        prepare(job,next);
      }
      field.onchange=()=>change(field.value);
      const next=prep.querySelector('[data-next]');
      if (next) next.onclick=()=>change(next.dataset.next);
    }
    panel.querySelector('#mock').onclick=()=>{
      const answer=prep.elements.practice.value.trim();
      const prompt=prep.elements.question?.value?prep.querySelector('.practice-prompt').textContent:'';
      const context=[job.company+' · '+job.title,job.note,prompt,answer?'My answer\n'+answer:''].filter(Boolean).join('\n');
      rehearse(context,answer?
        'Critique my answer as the interviewer. Check ownership, design decisions, failure modes and evidence. Flag unsupported claims. Ask one follow-up and wait.':
        prompt?'Run a practice interview for this role. Ask the selected question first and wait. Ask one follow-up about constraints or evidence, then give concrete feedback.':
        'Run a senior engineering mock interview for this role. Use the supplied details to ask one concrete design or debugging question. Wait for my answer, then assess the trade-offs and give one follow-up at a time.');
    };
    bindForm(prep,async fields=>{
      await api('jobs',{action:'practice',id:job.id,version:job.version,...fields});
      await refresh();
      if (!visible() || !prep.isConnected) return;
      prepare(data.jobs.find(row=>row.id===job.id),fields.question||'');
      toast('Interview answer saved.');
    });
  }

  for (const button of hub.querySelectorAll('[data-view]')) button.onclick=()=>changeView(button.dataset.view);
  async function openColdDraft(id) {
    await refresh(id);
    if (visible()) $('#draft-email')?.click();
  }
  $('#people').onclick=()=>findPeople(openColdDraft,refresh);
  $('#add-job').onclick=()=>addJob(view==='cold',async saved=>{
    if (saved.purpose==='Cold email') return openColdDraft(saved.id);
    await refresh(saved.id);
  });
  $('#digests').onclick=()=>showDigests(data);
  $('#boards').onclick=async()=>{
    try {
      const boards=await api('employers');
      if (visible()) showBoards(data,boards,async directoryOnly=>{
        if (directoryOnly) {
          if (browsing()) await loadFeed(false);
          else feed=null;
          return;
        }
        dialog.close();
        await refresh();
        if (browsing()) await loadFeed(false);
        if (visible()) $('#boards').click();
      });
    } catch(e) {errorMessage(e,error);}
  };
  $('#results').onclick=()=>{
    const panel=modal('Results',progress(data),'wide');
    panel.querySelector('.conversions').open=true;
    for (const link of panel.querySelectorAll('a[href^="#jobs/"]')) link.onclick=e=>{
      e.preventDefault();
      openTracked(link.hash.split('/')[1]);
    };
  };
  $('#back-list').onclick=backToList;
  $('#more-filters').onclick=e=>{
    const options=$('#feed-filters');
    options.hidden=!options.hidden;
    e.currentTarget.setAttribute('aria-expanded',String(!options.hidden));
  };
  sync.onclick=async()=>{
    if (browsing()) return loadFeed(true);
    sync.disabled=true;
    error.hidden=true;
    try {
      await refresh();
      toast('Tracker refreshed.');
    } catch(e) {errorMessage(e,error);}
    finally {if (!browsing()) sync.disabled=false;}
  };
  function filterLabel() {
    const count=Number(!!filters.age.value)+Number(filters.stretch.checked)+Number(filters.fresh.checked)+Number(filters.scope.value!=='india');
    $('#more-filters').innerHTML=icon('funnel-simple')+'<span>Filters</span>'+(count?' ('+count+')':'');
  }
  function applyFilters() {
    offset=0;
    filterLabel();
    if (browsing() && feed && (feed.scope!==filters.scope.value || feed.source!==filters.source.value) && !loadingFeed) {
      return loadFeed(false,filters.source.value);
    }
    redraw();
  }
  filterLabel();
  controls.onsubmit=e=>e.preventDefault();
  search.oninput=filters.focus.onchange=area.onchange=stage.onchange=applyFilters;
  $('#feed-filters').onchange=sort.onchange=applyFilters;
  date.onchange=()=>{
    if (!date.value || !date.validity.valid) date.value=data.date;
    refresh().catch(e=>{date.value=data.selectedDay;errorMessage(e,error);});
  };
  list.onclick=e=>{
    if (e.target.closest('#clear-jobs')) {
      if (browsing()) {
        controls.reset();
        filters.source.value=feed?.source||'live';
      }
      else search.value=stage.value=area.value='';
      applyFilters();
      search.focus();
      return;
    }
    const row=e.target.closest('.job-row');
    if (row) select(matches[offset+[...list.children].indexOf(row)],null,true);
  };
  pager.onclick=e=>{
    const button=e.target.closest('button');
    if (!button) return;
    offset+=button.id==='prev-jobs'?-size:size;
    renderRows();
    list.firstElementChild.focus({preventScroll:true});
  };
  reader.onclick=async event=>{
    const fit=event.target.closest('[data-fit],[data-people]');
    if (fit) {
      const group=matches.find(row=>row.posting===active);
      const row=[group,...group.alternatives].find(r=>r.posting===(fit.dataset.fit||fit.dataset.people));
      if (fit.dataset.people) return findPeople(openColdDraft,refresh,row);
      return rehearse([[row.company,row.title,row.location].join(' · '),row.summary,row.requirement,
        row.skills.length?'Matching keywords only: '+row.skills.join(', '):''].filter(Boolean).join('\n'),
        'Compare the posting with the evidence supplied. List likely matches, missing qualifications and the most important question to verify before applying. Do not assume that keyword matches establish experience.');
    }
    const check=event.target.closest('[data-form-check],[data-requirements]');
    if (check) {
      const label=check.textContent;
      const posting=check.dataset.requirements;
      check.disabled=true;
      check.textContent='Checking…';
      try {
        const result=await api('openings',{action:posting?'requirements':'questions',posting:posting||check.dataset.formCheck});
        if (!check.isConnected || !visible()) return;
        if (posting) {
          modal('Requirements',`<div class="stack"><strong>${esc(result.company)} · ${esc(result.title)}</strong>
            <p>${esc(result.requirement||'Check the experience requirement on the employer’s site.')}</p>
            ${result.summary?`<p>${esc(result.summary)}</p>`:''}</div>`,'job-dialog');
        } else modal('Application form',formQuestions(result),'job-dialog');
        if (browsing() && (posting || result.issue)) await loadFeed(false);
      } catch(e) {
        if (visible() && browsing()) await loadFeed(false);
        if (visible()) errorMessage(e,error);
      }
      finally {check.disabled=false;check.textContent=label;}
      return;
    }
    const button=event.target.closest('[data-save-role]');
    if (!button) return;
    button.disabled=true;
    try {
      const saved=await api('openings',{action:'shortlist',posting:button.dataset.saveRole,source:feed.source});
      await refresh(saved.id);
      toast('Saved to applications.');
    } catch(e) {button.disabled=false;errorMessage(e,error);}
  };
  batch.elements.limit.oninput=updatePreview;
  bindForm(batch,fields=>preview(ready,Number(fields.limit)));
  indexJobs();
  if (id==='people') {
    changeView('cold');
    $('#people').click();
  } else if (views.some(([name])=>name===id)) changeView(id);
  else {
    changeView('tracker',id);
    if (id) {
      openTracked(id);
      const job=data.jobs.find(row=>row.id===id);
      if (job?.stage==='Interview') prepare(job);
    }
  }
}
