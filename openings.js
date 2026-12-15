import {api, dialog, modal, escapeText as esc, dateLabel, icon, external, errorMessage} from './ui.js';

function flags(row) {
  return (row.below?'<span class="stage attention">Below target</span>':'')+
    (row.contacted?`<span class="stage">Contacted ${dateLabel(row.contacted).slice(0,6)}</span>`:'')+
    (!row.requirement && !row.summary?'<span class="stage attention">Check requirements</span>':'')+
    (row.stretch?'<span class="stage">Stretch</span>':'');
}

function details(row) {
  const pay=row.min_pay===row.max_pay?'₹'+row.max_pay:row.min_pay?'₹'+row.min_pay+'–'+row.max_pay:'Up to ₹'+row.max_pay;
  return `<span class="meta">${esc(row.location)}${row.max_pay?' · '+pay+' LPA':''}${row.posted?' · Posted '+dateLabel(row.posted):''}</span>
    ${row.requirement?`<p>${esc(row.requirement)}</p>`:''}${row.summary?`<p>${esc(row.summary)}</p>`:''}
    <div class="inline">${external(row.url,'Open posting')}<button data-save-role="${esc(row.posting)}">${icon('plus')} Shortlist</button></div>`;
}

export async function findOpenings(onSave) {
  const panel=modal('Find openings',`<div class="stack" id="finder">
    <form class="inline" id="feed-controls">
      <label class="search">${icon('magnifying-glass')}<input type="search" aria-label="Search employer listings" placeholder="Company, role, location or skill"></label>
      <select name="filter" aria-label="Role focus"><option value="">All engineering</option>
        <option value="ai">AI &amp; ML</option><option value="senior">Senior roles</option>
        <option value="both">Senior AI</option></select>
      <button type="button" id="refresh-feed">${icon('arrows-clockwise')} Refresh</button></form>
    <div class="inline"><label class="check"><input type="checkbox" id="stretch-roles"> Include stretch roles</label>
      <label class="check"><input type="checkbox" id="hide-contacted"> Hide contacts from the past 30 days</label>
      <select id="recent-only" aria-label="Posting age"><option value="">Any date</option>
        <option value="7">Past week</option><option value="30">Past month</option><option value="90">Past 90 days</option></select>
      <span class="meta" id="match-total"></span></div>
    <details id="source-count"></details>
    <p role="alert" hidden></p><div id="leads"></div><div class="pager" id="more-leads"></div></div>`,'wide');
  const holder=panel.querySelector('#finder');
  const form=holder.querySelector('form');
  const refresh=holder.querySelector('#refresh-feed');
  const note=holder.querySelector('#source-count');
  const total=holder.querySelector('#match-total');
  const list=holder.querySelector('#leads');
  const pages=holder.querySelector('#more-leads');
  const showAll=holder.querySelector('#stretch-roles');
  const error=holder.querySelector('[role=alert]');
  let data, offset=0;
  form.onsubmit=e=>e.preventDefault();
  function draw() {
    if (!data) return;
    const term=form.querySelector('input').value.toLowerCase().trim();
    const focus=form.elements.filter.value;
    const hideContacted=holder.querySelector('#hide-contacted').checked;
    const days=Number(holder.querySelector('#recent-only').value);
    const earliest=days?new Date(Date.parse(data.date)-(days-1)*86400000).toISOString().slice(0,10):'';
    const include=row=>(showAll.checked || !row.stretch) &&
      (!hideContacted || !row.contacted) && (!days || (row.posted>=earliest && row.posted<=data.date)) &&
      (!focus || (focus==='both'?row.senior && row.ai:row[focus])) &&
      (!term || [row.company,row.title,row.location,row.summary,row.requirement].join(' ').toLowerCase().includes(term));
    const matches=[];
    for (const group of data.openings) {
      const [first,...alternatives]=[group,...group.alternatives].filter(include);
      if (first) matches.push({...first,alternatives});
    }
    const shown=matches.slice(offset,offset+12);
    total.textContent=matches.length+' matches';
    list.innerHTML=shown.map(row=>`<article class="lead">
      <div class="line"><strong>${esc(row.company)} · ${esc(row.title)}</strong>${flags(row)}</div>
      ${details(row)}
      ${row.alternatives.length?`<details><summary>${row.alternatives.length} other listing${row.alternatives.length===1?'':'s'}</summary>
        ${row.alternatives.map(item=>`<section class="alternative">${flags(item)}${details(item)}</section>`).join('')}</details>`:''}
      </article>`).join('') || '<p class="empty">No matching openings. Try another search or refresh the boards.</p>';
    pages.innerHTML=matches.length>12?`<button type="button" id="earlier" ${offset===0?'disabled':''}>Previous</button>
      <span>${offset+1}–${offset+shown.length} of ${matches.length}</span>
      <button type="button" id="later" ${offset+12>=matches.length?'disabled':''}>Next</button>`:'';
  }
  async function load(scan) {
    refresh.disabled=true;
    error.hidden=true;
    refresh.textContent=scan?'Checking boards…':'Loading…';
    try {
      data=await api('openings',scan?{action:'refresh'}:undefined);
      if (!holder.isConnected) return;
      const live=data.feeds.filter(s=>s.available);
      const latest=live.map(s=>s.checked).sort().at(-1);
      note.innerHTML=`<summary>${live.length} of ${data.feeds.length} boards reached${latest?' · '+dateLabel(latest):''}</summary>
        <p class="meta">Public employer feeds in India. Check requirements and pay on the posting. Stretch roles mention over four years or a staff, principal or architect title.</p>
        <div class="sources">${data.feeds.map(f=>`<span>${esc(f.board)} · ${f.available?f.found:'unavailable'}</span>`).join('')}</div>`;
      offset=0;
      draw();
    } catch(e) {errorMessage(e,error);}
    finally {refresh.disabled=false;refresh.innerHTML=icon('arrows-clockwise')+' Refresh';}
  }
  refresh.onclick=()=>load(true);
  holder.oninput=()=>{offset=0;draw();};
  list.onclick=async e=>{
    const button=e.target.closest('[data-save-role]');
    if (!button) return;
    button.disabled=true;
    try {
      const saved=await api('openings',{action:'shortlist',posting:button.dataset.saveRole});
      if (holder.isConnected && dialog.open) await onSave(saved);
    } catch(err) {button.disabled=false;errorMessage(err,error);}
  };
  pages.onclick=e=>{
    const button=e.target.closest('button');
    if (button){offset+=button.id==='earlier'?-12:12;draw();panel.scrollTop=0;}
  };
  await load(false);
  if (data && holder.isConnected && dialog.open && !data.feeds.length) await load(true);
}
