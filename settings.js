import {api, bindForm, dialog, errorMessage, escapeText as esc, external, modal, toast} from './ui.js';

export const regions = '<option value="india">India</option><option value="remote">Remote worldwide</option><option value="world">All countries</option>';
export const ages = '<option value="">Any date</option><option value="1">Today</option><option value="3">Past 3 days</option><option value="7">Past week</option><option value="30">Past month</option><option value="90">Past 90 days</option>';

const install={codex:'https://developers.openai.com/codex/cli/',claude:'https://code.claude.com/docs/en/quickstart'};
const status={missing:'Not installed',login:'Sign in',ready:'Connected',unknown:'Couldn’t verify'};

function connections(providers) {
  return providers.map(p=>`<div class="connection-row">
    <strong>${esc(p.name)}</strong>
    <span class="meta">${status[p.status]}</span>
    ${p.status==='missing'?external(install[p.id],'Install'):p.status==='login'?`<code>${esc(p.login)}</code>`:''}
  </div>`).join('');
}

export async function settings() {
  const root=modal('Settings','<p role="status">Checking local connections…</p>','settings');
  const loading=root.querySelector('.modal-body > p');
  try {
    const state=await api('settings');
    if (!loading.isConnected || !root.open) return;
    const prefs=state.settings;
    const form=document.createElement('form');
    form.className='stack';
    form.innerHTML=`<div class="stack settings-fields"><section class="stack">
      <div class="line"><h3>Assistant</h3><button type="button" class="text-link" id="recheck">Check sign-in</button></div>
      <div id="connections" role="status">${connections(state.providers)}</div>
      <label>Default for new chats<select name="provider"><option value="">First connected</option>
        ${state.providers.map(p=>`<option value="${p.id}">${esc(p.name)}</option>`).join('')}</select></label>
    </section>
    <section class="stack">
      <h3>Job search</h3>
      <div class="pair">
        <label>Default region<select name="scope">${regions}</select></label>
        <label>Posting age<select name="age">${ages}</select></label>
        <label>Experience in years<input name="years" type="number" min="0" max="70"></label>
        <label>Minimum pay (₹ LPA)<input name="floor" type="number" step="any" min="0" max="10000" required></label>
      </div>
      <label>Skills to match, separated by commas<input name="skills" autocomplete="off" maxlength="3100"></label>
      <label>Priority employers, separated by commas<input name="companies" autocomplete="off" maxlength="12100"></label>
      <label class="check"><input name="stretch" type="checkbox"> Include stretch roles</label>
      <label class="check"><input name="fresh" type="checkbox"> Hide employers contacted in the last 30 days</label>
    </section>
    <details class="campaign-settings"><summary>Daily limits and goals</summary>
      <div class="pair">
        <label>Applications per day<input name="applications" type="number" min="0" max="30" required></label>
        <label>Cold emails per day<input name="cold" type="number" min="0" max="15" required></label>
        <label>Start date<input name="start" type="date" required></label>
        <label>Interview goal by<input name="interviewBy" type="date" required></label>
        <label>Hire by<input name="hireBy" type="date" required></label>
        <label>Target pay (₹ LPA)<input name="targetPay" type="number" step="any" min="0.01" max="10000" required></label>
        <label>Current pay (optional, ₹ LPA)<input name="currentPay" type="number" step="any" min="0.01" max="10000"></label>
      </div>
    </details>
    <section class="stack"><h3>On this computer</h3>
      ${state.tracker==='new'?'<label class="check"><input type="checkbox" name="startTracker"> Start a new tracker. I have no applications to restore.</label>':
        state.tracker==='missing'?'<p role="status">Restore frontier-applications.md to resume outreach.</p>':'<p>Private tracker connected</p>'}
      <p class="meta">Gmail drafts · ${state.gmail?'Configured':'Off'} &nbsp; / &nbsp; Mail delivery · ${state.mail?'Configured':'Off'} &nbsp; / &nbsp; Study guide · ${state.study?'Installed':'Optional'}</p>
      <details><summary>Résumé and Gmail setup</summary>
        <p class="meta">Run <code>./setup.sh --profile</code> in the Orbit folder to review your sender and local PDFs. Restart Orbit after saving.</p>
      </details>
    </section></div>
    <div class="settings-actions"><p role="alert" hidden></p><button class="primary">Save settings</button></div>`;
    loading.replaceWith(form);
    for (const [name,value] of Object.entries(prefs)) {
      const field=form.elements.namedItem(name);
      if (field.type==='checkbox') field.checked=value;
      else field.value=Array.isArray(value)?value.join(', '):name==='age'&&!value?'':value??'';
    }
    const recheck=form.querySelector('#recheck');
    recheck.onclick=async()=>{
      recheck.disabled=true;
      try {
        const result=await api('settings');
        form.querySelector('#connections').innerHTML=connections(result.providers);
      } catch (e) {errorMessage(e,form.querySelector('[role=alert]'));}
      finally {recheck.disabled=false;}
    };
    bindForm(form,async fields=>{
      const saved=await api('settings',{...fields,years:fields.years?Number(fields.years):null,floor:Number(fields.floor),
        applications:Number(fields.applications),cold:Number(fields.cold),targetPay:Number(fields.targetPay),
        currentPay:fields.currentPay?Number(fields.currentPay):null,
        age:Number(fields.age),fresh:!!fields.fresh,stretch:!!fields.stretch,startTracker:!!fields.startTracker,
        skills:fields.skills.split(',').map(s=>s.trim()).filter(Boolean),
        companies:fields.companies.split(',').map(s=>s.trim()).filter(Boolean)});
      dialog.close();
      window.dispatchEvent(new CustomEvent('orbit-settings',{detail:saved}));
      toast('Settings saved on this computer.');
    });
  } catch(e) {errorMessage(e,loading);}
}
