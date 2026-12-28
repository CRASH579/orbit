import {api, main, dialog, escapeText as esc, fmt, icon, external, dateLabel, study} from './ui.js';
import {installSelections} from './selection.js';

const $=selector=>document.querySelector(selector);
const drawer=$('#assistant');
const toggle=$('#ask-toggle');
const provider=$('#provider');
const composer=$('#composer');
const question=$('#assist-question');
const video=$('#ask-video');
const log=$('#assist-log');
const history=$('#assist-history');
const error=$('#assist-error');
const scroll=$('.assist-scroll');
const narrow=matchMedia('(max-width: 919px)');
let providers=[],threads=[],turns=[],attachment=null,request=null,loading=false;
let videoMode=null;
let preferred='', draftTarget=null;
const active=()=>providers.find(p=>p.id===provider.value);
const defaultProvider=()=>preferred || providers.find(p=>p.status==='ready')?.id || providers[0]?.id;
const needsVideos=()=>videoMode ?? /\b(?:youtube|yt)\b|\b(?:find|share|show|suggest|recommend|send|get)\b.*\bvideos?\b/i.test(question.value);
const tool=(id,label,name)=>`<button type="button" class="icon-btn" data-${id} aria-label="${label}" title="${label}">${icon(name)}</button>`;
const clipUrl=data=>'/api/clip?page='+data.page+'&box='+data.box.join(',');

function fail(reason) {
  error.textContent=reason.message || 'Try again.';
  error.hidden=false;
}

function updateControls() {
  const current=active();
  const busy=!!request || loading;
  const videos=needsVideos();
  const page=main.querySelector('#page-image')?.dataset.page;
  const attach=$('#attach-page');
  attach.hidden=!page || !!attachment || dialog.open;
  if (page) attach.innerHTML=icon('paperclip')+' Page '+fmt(page);
  video.setAttribute('aria-pressed',videos);
  provider.disabled=busy || !current;
  $('#assist-new').disabled=$('#assist-past').disabled=$('#assist-refresh').disabled=busy;
  $('#assist-send').disabled=busy || !current || ['missing','login'].includes(current.status) || !question.value.trim();
  $('#assist-send').hidden=!!request;
  $('#assist-stop').hidden=!request;
  $('#assist-privacy').textContent=current ?
    `${current.name} gets your question, attachment and up to 6 prior turns.`+
    (videos?' YouTube gets the topic.':'') : '';
  question.placeholder=attachment?'Ask about this selection…':turns.length?'Ask a follow-up…':'Ask a question…';
}

function connection() {
  const current=active();
  if (!current) return;
  const state=$('#provider-state');
  state.dataset.status=current.status;
  state.textContent={ready:'Connected',login:'Sign in',missing:'Unavailable',unknown:'Unverified'}[current.status];
  const login=$('#assist-login');
  login.hidden=!['missing','login'].includes(current.status);
  login.innerHTML=`<strong>Connect ${esc(current.name)}</strong><p>${current.status==='missing'?'Install '+esc(current.name)+' on this computer. ':''}Run <code>${esc(current.login)}</code> in Terminal, then check sign-in above.</p>`;
}

function intro() {
  const start=$('#assist-intro');
  start.hidden=!!turns.length || !!request;
  if (start.hidden) return;
  const selected=!!attachment;
  const page=main.querySelector('#page-image')?.dataset.page;
  const prompts=[
    ['lightbulb', 'Explain in plain English', 'Explain this in plain English. What is the main idea?'],
    ['math-operations', 'Work through an example', 'Walk me through a small worked example, one step at a time.'],
    ['chat-circle-text', 'Quiz me', 'Ask one question about this. Wait for my answer before giving feedback.'],
    ['youtube-logo','Find YouTube videos','Find YouTube videos that teach this topic. What should I watch for?']
  ];
  start.innerHTML=`<div class="intro-mark">${icon(selected?'quotes':'chat-circle-dots')}</div>
    <h3>${selected?'Explore your selection':'What are you working on?'}</h3>
    <p>${selected?'Choose a prompt or write your own.':page?'Highlight text or use Select area for diagrams and equations.':'Highlight text in Orbit and choose Ask AI, or start with a question.'}</p>
    ${selected?`<div class="assist-suggestions">${prompts.map(([glyph,label],i)=>
      `<button type="button" data-prompt="${i}">${icon(glyph)}<span>${label}</span>${icon('arrow-up-right')}</button>`).join('')}</div>`:''}`;
  for (const button of start.querySelectorAll('button')) button.onclick=()=>{
    const index=Number(button.dataset.prompt);
    videoMode=index===3;
    question.value=prompts[index][2];
    edited();
    question.focus();
  };
}

function pin(data) {
  attachment=data;
  const holder=$('#assist-context');
  holder.hidden=!data;
  if (data) {
    const source=data.page?'Page '+fmt(data.page):'Selected text';
    const preview=data.box?`<img src="${clipUrl(data)}" alt="Selected page area">`:
      `<textarea aria-label="Selected text" maxlength="6000" rows="3">${esc(data.excerpt.slice(0,6000))}</textarea>`;
    holder.innerHTML=`<div class="line">${icon(data.box?'selection':'quotes')}<strong>${source}</strong>
      ${tool('unpin','Remove attachment','x')}</div>${preview}`;
    holder.querySelector('[data-unpin]').onclick=()=>pin(null);
    if (data.excerpt) {
      if (data.excerpt.length>6000) {
        holder.querySelector('strong').textContent+=' · first 6,000 characters';
        data.excerpt=data.excerpt.slice(0,6000);
      }
      holder.querySelector('textarea').oninput=event=>{data.excerpt=event.target.value;};
    }
  } else holder.replaceChildren();
  intro();
  updateControls();
}

function formatAnswer(value) {
  return value.split('```').map((part,i)=>{
    if (i%2) return `<pre><code>${esc(part.replace(/^[\w+-]*\n/,'').trimEnd())}</code></pre>`;
    return `<p>${esc(part.trim()).replace(/^#{1,4} (.*)$/gm,'<strong>$1</strong>')
      .replace(/\*\*([^*\n]+)\*\*/g,'<strong>$1</strong>')
      .replace(/`([^`\n]+)`/g,'<code>$1</code>').replace(/^[-*] /gm,'• ')}</p>`;
  }).join('');
}

function quoted(turn) {
  const page=turn.page?'Page '+fmt(turn.page):'Selection';
  if (turn.box) return `<img class="attached-clip" src="${clipUrl(turn)}" alt="${page}, selected area" loading="lazy">`;
  if (!turn.excerpt) return '';
  return `<details class="chat-quote"><summary>${icon('quotes')} ${page} ${icon('caret-down')}</summary><p>${esc(turn.excerpt)}</p></details>`;
}

function videoCard(item) {
  const time=item.seconds?Math.floor(item.seconds/60)+':'+String(item.seconds%60).padStart(2,'0'):'';
  return `<article class="chat-video">
    ${external(item.url,item.title,'video-title')}
    <span class="meta">${esc([item.channel,time].filter(Boolean).join(' · '))}</span>
    ${document.querySelector('nav').hidden?'':`<button type="button" class="text-link" data-save="${esc(item.url)}" ${item.saved?'disabled':''}>
    ${item.saved?icon('check')+' Saved':icon('plus')+' Save to Library'}</button>`}</article>`;
}

function userMessage(turn) {
  return `<div class="asked">${quoted(turn)}<p>${esc(turn.question)}</p></div>`;
}

function entry(turn) {
  return `<article class="turn">${userMessage(turn)}
    <div class="answered"><div class="author">${icon('sparkle')} ${esc(active().name)}</div>
      ${turn.search?`<div class="video-list">${turn.videos.map(videoCard).join('')}
        ${external(turn.search,'Search YouTube for “'+turn.query+'”','video-search')}</div>`:''}
      ${formatAnswer(turn.answer)}
      ${draftTarget?.isConnected?`<button data-use-answer="${esc(turn.id)}">Use as message</button>`:''}
    </div></article>`;
}

function renderLog() {
  log.innerHTML=turns.map(entry).join('');
  intro();
  updateControls();
  scroll.scrollTop=scroll.scrollHeight;
}

function edited() {
  question.style.height='auto';
  question.style.height=Math.min(question.scrollHeight+2,140)+'px';
  updateControls();
}

function showHistory(open) {
  $('#assist-chat').hidden=open;
  history.hidden=!open;
  $('#assist-past').setAttribute('aria-pressed',open);
  if (open) {
    history.innerHTML=`<h3>Chat history</h3>${threads.map((item,i)=>{
      const name=providers.find(p=>p.id===item.provider)?.name;
      const meta=[name,item.page?'p. '+fmt(item.page):'',dateLabel(item.asked)].filter(Boolean).join(' · ');
      return `<div class="history-item"><button type="button" data-load="${i}">
        <strong>${esc(item.excerpt || item.question)}</strong><span class="meta">${esc(meta)}</span></button>
        ${tool('delete','Delete conversation','trash')}</div>`;
    }).join('') || '<p>No saved conversations yet.</p>'}`;
  }
}

function fresh(keepDraft=false) {
  showHistory(false);
  turns=[];
  error.hidden=true;
  if (!keepDraft) {
    draftTarget=null;
    question.value='';
    videoMode=null;
    pin(null);
  }
  renderLog();
  edited();
}

async function refresh() {
  loading=true;
  error.hidden=true;
  updateControls();
  try {
    const state=await api('assist');
    threads=state.threads;
    const prior=provider.value;
    providers=state.providers;
    preferred=state.preferred;
    provider.innerHTML=providers.map(p=>`<option value="${p.id}">${esc(p.name)}</option>`).join('');
    provider.value=providers.some(p=>p.id===prior)?prior:defaultProvider();
    connection();
  } catch (e) {fail(e);}
  finally {loading=false;updateControls();}
}

async function openChat(data) {
  if (data?.pane) main.querySelector(`[data-view="${data.pane}"]`)?.click();
  const modal=narrow.matches || dialog.open;
  if (drawer.open && drawer.matches(':modal')!==modal) drawer.close();
  if (!drawer.open) modal ? drawer.showModal() : drawer.show();
  toggle.setAttribute('aria-expanded','true');
  toggle.classList.remove('has-answer');
  showHistory(false);
  if (data?.excerpt || data?.box) {
    document.getSelection()?.removeAllRanges();
    pin(data);
  } else intro();
  if (!providers.length && !loading) await refresh();
  edited();
  if (!narrow.matches) question.focus({preventScroll:true});
}

const getSelection=installSelections(openChat);
function newChat() {
  fresh();
  if (providers.length) {
    provider.value=defaultProvider();
    connection();
    updateControls();
  }
}
window.addEventListener('orbit-settings',event=>{
  preferred=event.detail.provider;
  if (!turns.length && !request && !loading) {
    provider.replaceChildren();
    providers=[];
    if (drawer.open) refresh();
  }
});
export function rehearse(context, prompt, target=null) {
  if (request || loading) return openChat().then(()=>fail(new Error('Finish the current request first.')));
  if ((question.value.trim() || attachment) && !confirm('Replace the unsent chat draft with this question?')) return;
  newChat();
  draftTarget=target;
  question.value=prompt;
  videoMode=false;
  openChat({excerpt:context});
}
toggle.onmousedown=event=>event.preventDefault();
toggle.onclick=()=>drawer.open?drawer.close():openChat(getSelection());
$('#assist-close').onclick=()=>drawer.close();
drawer.onclose=()=>{if (!drawer.open) toggle.setAttribute('aria-expanded','false');};
drawer.oncancel=event=>{if (request) {event.preventDefault();drawer.close();}};
narrow.onchange=()=>{if(drawer.open) openChat();};
$('#assist-refresh').onclick=refresh;
$('#assist-new').onclick=()=>{newChat();question.focus();};
$('#assist-past').onclick=()=>showHistory(history.hidden);
provider.onchange=()=>{
  connection();
  fresh(true);
};
history.onclick=async event=>{
  const button=event.target.closest('button');
  if (!button || loading) return;
  const row=button.closest('.history-item');
  const thread=threads[Number(row.querySelector('[data-load]').dataset.load)];
  if (button.hasAttribute('data-delete')) {
    if (!confirm('Delete this chat and its attached selections from Orbit? Saved library links will stay.')) return;
    await api('assist',{action:'delete',thread:thread.thread});
    threads=threads.filter(t=>t.thread!==thread.thread);
    if (turns[0]?.thread===thread.thread) fresh();
    showHistory(true);
    return;
  }
  loading=true;
  updateControls();
  try {
    const result=await api('assist?thread='+thread.thread);
    provider.value=thread.provider;
    connection();
    fresh();
    turns=result.turns;
    renderLog();
  } catch (e) {showHistory(false);fail(e);}
  finally {loading=false;updateControls();}
};

log.onclick=async event=>{
  const use=event.target.closest('[data-use-answer]');
  if (use) {
    if (!draftTarget?.isConnected || !dialog.open) return fail(new Error('Reopen the email editor to use this message.'));
    const answer=turns.find(t=>t.id===use.dataset.useAnswer).answer;
    if (answer.length>draftTarget.maxLength) return fail(new Error('Ask for a shorter message first.'));
    if (draftTarget.value.trim() && !confirm('Replace the current email message?')) return;
    draftTarget.value=answer;
    draftTarget.dispatchEvent(new Event('input',{bubbles:true}));
    drawer.close();
    draftTarget.focus();
    return;
  }
  const button=event.target.closest('[data-save]');
  if (!button) return;
  button.disabled=true;
  const url=button.dataset.save;
  const turn=turns.find(t=>t.videos.some(v=>v.url===url));
  const item=turn.videos.find(v=>v.url===url);
  try {
    await study('resource',{url,title:item.title,track:'AI assist',
      task:[item.channel,turn.query,turn.page?'Guide p. '+fmt(turn.page):''].filter(Boolean).join(' · ')});
    for (const t of turns) for (const v of t.videos) if(v.url===url) v.saved=true;
    for (const saved of log.querySelectorAll('[data-save]')) if (saved.dataset.save===url) {
      saved.innerHTML=icon('check')+' Saved';
      saved.disabled=true;
    }
    main.querySelector('#library-results')?.dispatchEvent(new Event('resources-changed'));
  } catch (e) {button.disabled=false;fail(e);}
};

$('#attach-page').onclick=()=>{
  const page=Number(main.querySelector('#page-image')?.dataset.page);
  if (page) pin({page,box:[0,0,1,1]});
};
window.addEventListener('orbit-page',()=>{if(drawer.open) {intro();updateControls();}});
dialog.addEventListener('close',()=>{if(drawer.open) updateControls();});
question.oninput=()=>{if(!question.value) videoMode=null;edited();};
video.onclick=()=>{
  videoMode=!needsVideos();
  if (!question.value && videoMode && (attachment || turns.length)) question.value='Find YouTube videos that explain this.';
  edited();
  question.focus();
};
question.onkeydown=event=>{
  if (event.key==='Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!$('#assist-send').disabled) composer.requestSubmit();
  }
};
$('#assist-stop').onclick=async()=>{
  if (request) await api('assist',{action:'stop',id:request.id});
};
composer.onsubmit=async event=>{
  event.preventDefault();
  if (request || $('#assist-send').disabled) return;
  error.hidden=true;
  const last=turns.at(-1);
  const draft=attachment;
  const current=active();
  request={id:crypto.randomUUID(),action:'ask',provider:current.id,thread:last?.thread,last:last?.id,
    question:question.value.trim(),videos:needsVideos(),excerpt:draft?.excerpt||'',page:draft?.page,box:draft?.box};
  const pending=$('#assist-pending');
  pending.hidden=false;
  pending.innerHTML=userMessage(request)+`<div class="working">${icon('sparkle')} ${esc(current.name)} is working…</div>`;
  question.value='';
  videoMode=null;
  pin(null);
  edited();
  scroll.scrollTop=scroll.scrollHeight;
  try {
    const {turn}=await api('assist',request);
    turns.push(turn);
    if (!last) threads.unshift(turn);
    else threads=[threads.find(t=>t.thread===turn.thread) || turn,...threads.filter(t=>t.thread!==turn.thread)];
    log.insertAdjacentHTML('beforeend',entry(turn));
    if (!drawer.open) toggle.classList.add('has-answer');
  } catch (e) {
    if (!question.value) {question.value=request.question;videoMode=request.videos;}
    if (!attachment) pin(draft);
    fail(e);
  } finally {
    const success=turns.at(-1)?.id===request.id;
    request=null;
    pending.hidden=true;
    pending.replaceChildren();
    intro();
    edited();
    if (success) scroll.scrollTop=log.lastElementChild.offsetTop-12;
  }
};
