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
  const date=row.posted?'Posted '+dateLabel(row.posted):row.submitted?(row.channel==='Portal'?'Applied ':'Sent ')+dateLabel(row.submitted):'';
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
  return (row.below?'<span class="stage attention">Below target</span>':'')+
    (row.contacted?`<span class="stage attention">Contacted ${dateLabel(row.contacted)}</span>`:'')+
    (!row.requirement && !row.summary?'<span class="stage attention">Check requirements</span>':'')+
    (row.stretch?'<span class="stage">Stretch</span>':'');
}

function actions(row) {
  return `<button class="primary" data-save-role="${esc(row.posting)}">Shortlist</button>
    ${external(row.url,row.below?'Open posting':'View & apply','button')}`;
}

function description(row) {
  return `${row.summary?`<section><h3>About the role</h3><p>${esc(row.summary)}</p></section>`:''}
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
      <p class="meta">Checked ${dateLabel(row.checked)} on ${esc(new URL(row.url).hostname)}</p>
    </div>`;
}

export function feedStatus(feeds) {
  const live=feeds.filter(s=>s.available);
  const latest=live.map(s=>s.checked).sort().at(-1);
  return `<p>${live.length} of ${feeds.length} boards reached${latest?' · '+dateLabel(latest):''}</p>
    <p class="meta">Stretch roles mention over four years of experience or a staff, principal, director or architect title.</p>
    <div class="sources">${feeds.map(f=>`<span>${esc(f.board)} · ${f.available?f.found:'unavailable'}</span>`).join('')}</div>`;
}
