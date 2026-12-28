import {escapeText as esc, dateLabel, external} from './ui.js';

function salary(job) {
  if (job.max_pay && job.max_pay===job.min_pay) return `₹${job.max_pay} LPA`;
  if (job.min_pay && job.max_pay) return `₹${job.min_pay}–${job.max_pay} LPA`;
  if (job.max_pay) return `Up to ₹${job.max_pay} LPA`;
  if (job.min_pay) return `From ₹${job.min_pay} LPA`;
  return '';
}

export function roleHeader(row,badges,actions) {
  const pay=salary(row);
  const date=row.posted?(row.board==='Himalayas'?'Updated ':'Posted ')+dateLabel(row.posted):row.submitted?(row.channel==='Portal'?'Applied ':'Sent ')+dateLabel(row.submitted):'';
  return `<header class="role-head">
    <div class="employer"><strong>${esc(row.company)}</strong>${badges}</div>
    <h2>${esc(row.title)}</h2>
    <div class="role-facts">
      <span>${esc(row.location||'Location unlisted')}</span>
      ${pay?`<span>${pay}</span>`:''}
      ${date?`<span>${date}</span>`:''}
    </div>
    <div class="inline role-actions">${actions}</div>
    </header>`;
}

export function matchingOpenings(data,include,filters,order) {
  const days=Number(filters.age.value);
  const earliest=days?new Date(Date.parse(data.date)-(days-1)*86400000).toISOString().slice(0,10):'';
  const focus=filters.focus.value;
  const matches=[];
  for (const group of data.openings) {
    const listings=[group,...group.alternatives].filter(row=>
      (filters.stretch.checked || !row.stretch) &&
      (!filters.fresh.checked || !row.contacted) &&
      (!days || (row.posted>=earliest && row.posted<=data.date)) &&
      (!focus || (focus==='both'?row.senior && row.ai:row[focus])) && include(row));
    if (order==='new') listings.sort((a,b)=>b.posted.localeCompare(a.posted));
    const [first,...alternatives]=listings;
    if (first) matches.push({...first,alternatives});
  }
  if (order==='new') matches.sort((a,b)=>b.posted.localeCompare(a.posted));
  return matches;
}

function flags(row) {
  return (row.saved?`<span class="stage">Last seen ${dateLabel(row.checked)}</span>`:'')+
    (row.priority?'<span class="stage">Top pick</span>':'')+
    (row.preferred?'<span class="stage">Priority employer</span>':'')+
    (row.sourcePaused?'<span class="stage attention">Cached · board paused</span>':'')+
    (row.discovery?'<span class="stage">Verify employer link</span>':'')+
    (row.below?'<span class="stage attention">Below target</span>':'')+
    (!row.india?'<span class="stage attention">Check location eligibility</span>':'')+
    (row.contacted?`<span class="stage attention">Contacted ${dateLabel(row.contacted)}</span>`:'')+
    (row.checkTenure?'<span class="stage attention">Verify specific experience</span>':
      !row.minimum?'<span class="stage attention">Check experience</span>':'')+
    (row.stretch?'<span class="stage">Stretch</span>':'');
}

function actions(row) {
  return `<button class="primary" data-save-role="${esc(row.posting)}">Shortlist</button>
    <button data-fit="${esc(row.posting)}">Review fit</button>
    <button data-people="${esc(row.posting)}">Find people</button>
    ${row.form?`<button data-form-check="${esc(row.posting)}">Check form</button>`:''}
    ${row.needsDetails && !row.sourcePaused && !row.pause?`<button data-requirements="${esc(row.posting)}">Check requirements</button>`:''}
    ${external(row.url,row.discovery?'View on '+row.board:row.saved||row.below||row.pause||row.sourcePaused?'Open posting':'View & apply','button')}`;
}

export function formQuestions(check) {
  if (check.issue) return `<p class="pay-warning">${esc(check.issue)}</p>`;
  const required=check.fields.filter(f=>f.required);
  const optional=check.fields.filter(f=>!f.required);
  const contacts=required.filter(f=>f.kind==='Contact');
  const review=required.filter(f=>f.kind!=='Contact');
  const fields=list=>list.map(f=>`<li>${esc(f.label)}${f.kind!=='Answer'?` <span class="meta">· ${esc(f.kind)}</span>`:''}</li>`).join('');
  return `<div class="stack">
    <h3>Required · ${required.length}</h3>
    ${contacts.length?`<p class="meta">Contact matches · ${contacts.map(f=>esc(f.label)).join(' · ')}</p>
      ${review.length?`<h3>Review · ${review.length}</h3>`:''}`:''}
    ${review.length?`<ol class="form-fields">${fields(review)}</ol>`:''}
    ${optional.length?`<details><summary>Optional · ${optional.length}</summary><ol class="form-fields">${fields(optional)}</ol></details>`:''}
    <p class="meta">Greenhouse · ${dateLabel(check.checked)} · The live form can ask follow-up questions.</p></div>`;
}

function description(row) {
  return `${row.pause?`<p class="pay-warning">Paused · ${esc(row.pause)}</p>`:''}
    ${row.skills?.length?`<section><h3>Matching skills</h3><p>${row.skills.map(esc).join(' · ')}</p></section>`:''}
    ${row.summary?`<section><h3>About the role</h3><p>${esc(row.summary)}</p></section>`:''}
    ${row.requirement?`<section><h3>Experience</h3><p>${esc(row.requirement)}</p></section>`:''}
    ${!row.summary && !row.requirement?'<p>Open the employer’s posting for the full description.</p>':''}`;
}

export function openingDetail(row) {
  return `${roleHeader(row,flags(row),actions(row))}
    <div class="job-detail stack">
      ${description(row)}
      ${row.alternatives.length?`<section><h3>Other listings (${row.alternatives.length})</h3>
      ${row.alternatives.map(item=>`<details class="alternative">
        <summary>${esc(item.location)}${item.posted?' · '+dateLabel(item.posted):''}</summary>
        <div class="stack"><div class="inline">${salary(item)} ${flags(item)}</div>${description(item)}
        <div class="inline">${actions(item)}</div></div></details>`).join('')}</section>`:''}
      <p class="meta">${row.saved?'Saved listing · Verify availability on ':`Checked ${dateLabel(row.checked)} on `}${esc(new URL(row.url).hostname)}</p>
    </div>`;
}

export function feedStatus(feeds) {
  const live=feeds.filter(s=>s.available && !s.reason);
  const latest=live.map(s=>s.checked).sort().at(-1);
  return `<p>${live.length} of ${feeds.length} boards reached${latest?' · '+dateLabel(latest):''}</p>
    <p class="meta">Top picks are recent India roles within your experience and pay settings. Check specialty requirements separately.</p>
    ${feeds.filter(f=>f.reason).map(f=>`<p class="meta">${esc(f.board)} · ${esc(f.reason)} · retry after ${dateLabel(f.retry_at)} ${esc(f.retry_at.slice(11,16))} IST</p>`).join('')}
    <div class="sources">${feeds.map(f=>`<span>${esc(f.board)} · ${f.reason?'paused':f.available?f.found:f.checked?'unavailable':'next refresh'}</span>`).join('')}</div>`;
}
