import {api,bindForm,dateLabel,dialog,errorMessage,escapeText as esc,external,modal,toast} from './ui.js';
import {rehearse} from './assist.js';

const options=items=>items.map(value=>`<option>${esc(value)}</option>`).join('');
const sourceSearch=(company,role,place)=>external('https://www.google.com/search?q='+
  encodeURIComponent(`"${company}" "hiring" ${role} ${place} (site:linkedin.com/posts OR site:linkedin.com/in)`),'Find hiring posts');

function leadForm(data,p,back) {
  const root=modal(p.id?'Update source':'Add hiring source',`<form class="stack" id="lead-form">
    <div class="pair"><label>Person or team<input name="name" maxlength="200" required autofocus></label>
    <label>Company<input name="company" maxlength="200" required></label></div>
    <label>Role or team focus<input name="title" maxlength="200" required></label>
    <div class="pair"><label>Location<input name="location" maxlength="200" required></label>
      <label>Employer type<select name="segment">${options(data.segments)}</select></label></div>
    <label>Public hiring post or profile<input name="source" type="url" required></label>
    <label>Job link, if known<input name="opening" type="url"></label>
    <div class="pair"><label>Invited route<select name="route">${options(data.routes)}</select></label>
      <label>Hiring last verified<input name="confirmed" type="date" max="${data.date}"></label></div>
    <label>Minimum years, if listed<input name="years" type="number" min="0" max="70" step="any"></label>
    <label>Public hiring evidence<textarea name="evidence" rows="3" maxlength="800" required></textarea></label>
    <p class="meta" id="invite-hint" hidden>Include the exact recruiting address and the invitation to write.</p>
    <label>What needs checking<textarea name="question" rows="2" maxlength="500"></textarea></label>
    <label class="check"><input type="checkbox" name="existing">Existing conversation with this employer</label>
    <p role="alert" hidden></p><div class="inline"><button class="primary">Save locally</button>
      <button type="button" id="back-leads">Cancel</button></div></form>`,'job-dialog');
  const form=root.querySelector('form');
  for (const el of form.elements) if (el.name) {
    if (el.type==='checkbox') el.checked=Boolean(p[el.name]);
    else el.value=p[el.name]??'';
  }
  const {route,segment}=form.elements;
  route.value=p.route||'Research only';
  segment.value=p.segment||'Other';
  route.onchange=()=>{form.querySelector('#invite-hint').hidden=!route.value.toLowerCase().includes('email');};
  route.onchange();
  root.querySelector('#back-leads').onclick=()=>back();
  bindForm(form,async fields=>{
    const result=await api('people',{action:'save',id:p.id,version:p.version,...fields,
      existing:!!fields.existing,years:fields.years===''?null:Number(fields.years)});
    if (form.isConnected && root.open) await back(result.id);
  });
}

function person(p,canDraft) {
  const signal=p.confirmed?'Hiring verified '+dateLabel(p.confirmed):'Hiring date unverified';
  return `<article class="lead">
    <div class="line"><h3>${esc(p.name)} · ${esc(p.company)}</h3>
      <span class="stage ${p.hold?'attention':''}">${esc(p.status)}</span></div>
    <p>${esc(p.title)} · ${esc(p.location)}${p.years===0?' · Any experience':p.years?' · '+p.years+'+ years':''}</p>
    <p class="meta">${p.preferred?'Priority employer · ':''}${esc(p.route)} · ${signal}${p.checked===p.confirmed?'':' · Updated '+dateLabel(p.checked)}</p>
    <p>${esc(p.evidence)}</p>
    ${p.hold?`<p class="attention">${esc(p.hold)}</p>`:''}
    ${p.question?`<p class="attention">${esc(p.question)}</p>`:''}
    ${p.hold?'':`<p class="meta">Evidence ${p.score}/5${p.factors.length?' · '+p.factors.map(esc).join(' · '):''}</p>`}
    <div class="inline">${external(p.source,'Source')}${p.opening?external(p.opening,'Job listing'):''}
    <button class="text-link" data-edit="${p.id}">Update</button>
    ${p.draft && canDraft?`<button data-write="${p.id}">Start cold email</button>`:''}
    ${p.status==='Contact invited' && p.route==='DM invited'?`<button data-intro="${p.id}">Draft introduction</button>`:''}</div>
  </article>`;
}

function team(t,i) {
  return `<article class="lead"><h3>${esc(t.company)} · ${esc(t.title)}</h3>
    <p class="meta">${t.preferred?'Priority employer · ':''}${esc(t.location)} · ${t.saved?'Last seen':'Checked'} ${dateLabel(t.checked)}
      ${t.minimum?' · '+t.minimum+'+ years':''}${t.checkTenure?' · Verify specialty experience':''}</p>
    ${t.skills.length?`<p>${t.skills.map(esc).join(' · ')}</p>`:''}
    ${t.invitation?`<p>${esc(t.invitation)}</p>`:''}
    <div class="inline">${external(t.url,'Job listing')}${sourceSearch(t.company,t.title,t.location)}
    <button class="text-link" data-team="${i}">Add person</button></div></article>`;
}

export async function findPeople(openDraft,refresh,from=null,selected='') {
  const root=modal('Find people','<p role="status">Checking hiring sources and contact history…</p>','wide hiring');
  const loading=root.querySelector('.modal-body > p');
  let data;
  try {data=await api('people');} catch(e) {return errorMessage(e,loading);}
  if (!loading.isConnected || !root.open) return;
  const lookup=id=>data.people.find(p=>p.id===id);
  const lead=lookup(selected);
  const contacts=data.people.filter(p=>!p.hold);
  const invited=contacts.filter(p=>p.status==='Contact invited').length;
  const held=data.people.length-contacts.length;
  loading.outerHTML=`<div class="lead-tools"><input id="people-search" type="search" aria-label="Search people or teams" placeholder="Name, company or skill">
    <select aria-label="Hiring leads" id="people-view"><option value="contacts">People (${contacts.length})</option>
      <option value="invited">Contact invited (${invited})</option>
      <option value="teams">Teams (${data.teams.length})</option><option value="held">On hold (${held})</option></select>
    <select aria-label="Employer type" id="people-type"><option value="">All employers</option>${options(data.segments)}</select>
    <button id="new-person">Add source</button></div>
    <p class="meta" id="people-note">${esc(data.warning||(!data.slots?'No cold email slots left today.':''))}</p>
    <div id="people-results"></div>`;
  const search=root.querySelector('#people-search'), view=root.querySelector('#people-view');
  const segment=root.querySelector('#people-type'), results=root.querySelector('#people-results');
  search.value=lead?.company||from?.company||'';
  const listed=from && data.people.find(p=>p.company.toLowerCase()===from.company.toLowerCase());
  view.value=lead?.hold || listed?.hold ? 'held':lead || listed || !from && contacts.length?'contacts':'teams';
  function draw() {
    const teams=view.value==='teams';
    segment.hidden=teams;
    const words=search.value.toLowerCase().trim().split(/\s+/);
    let html='';
    (teams?data.teams:data.people).forEach((p,i)=>{
      if (view.value==='invited' && p.status!=='Contact invited') return;
      if (!teams && (Boolean(p.hold)!==(view.value==='held') || segment.value && p.segment!==segment.value)) return;
      const text=[p.name,p.company,p.title,p.location,p.route,p.evidence,p.question,p.skills,p.status,p.hold].join(' ').toLowerCase();
      if (words.every(term=>text.includes(term))) html+=teams?team(p,i):person(p,!data.warning);
    });
    if (!html && teams && from && search.value===from.company)
      html=`<p class="empty">${esc(from.title)} · ${sourceSearch(from.company,from.title,from.location)}</p>`;
    results.innerHTML=html||`<p class="empty">No matching ${teams?'teams':'people'}.</p>`;
  }
  search.oninput=view.onchange=segment.onchange=draw;
  draw();
  const back=async id=>{
    if (id) await refresh();
    if (root.open) await findPeople(openDraft,refresh,from,id);
  };
  const add=t=>leadForm(data,t?{...t,opening:t.url,years:t.minimum||null,
    question:t.checkTenure?'Check the required years in this specialty.':'',
    source:t.invitation?t.url:'',evidence:t.invitation||''}:{company:search.value},back);
  root.querySelector('#new-person').onclick=()=>add(from);
  results.onclick=async event=>{
    const button=event.target.closest('button');
    if (!button) return;
    const {team,edit,intro,write}=button.dataset;
    if (team!==undefined) return add(data.teams[Number(team)]);
    if (edit) return leadForm(data,lookup(edit),back);
    const p=lookup(intro||write);
    if (intro) return rehearse([p.company,p.title,p.location,p.evidence].join(' · '),
      'Draft a short private message about the specific hiring invitation. Ask one relevant question. Leave a blank for a verified example of my work. Do not invent experience, a connection, a referral or an attachment.');
    if (!write) return;
    button.disabled=true;
    try {
      const saved=await api('people',{action:'draft',id:p.id,version:p.version});
      dialog.close();
      await openDraft(saved.id);
    } catch(e) {toast(e.message);}
    finally {button.disabled=false;}
  };
}
