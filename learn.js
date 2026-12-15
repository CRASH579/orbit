import {
  main, dialog, api, study, toast, modal, errorMessage, bindForm, escapeText as esc, icon, fmt, range,
  meter, external, planets, planet, missionRow, missionIcon, dateLabel
} from './ui.js';
import {textLayer} from './selection.js';

const catalogTabs = ['Guide', 'Notebook', 'Resources'];
let active;
let runner;
let clock;
let searchTimer;

function pageLink(page, label = 'Open page') {
  return `<a class="text-link" href="#read/${page}">${esc(label)} ${icon('arrow-right')}</a>`;
}

function lookupForm(last, page = 1) {
  return `<form class="lookup">
    <label>Page <input aria-label="Page number" name="page" type="number" min="1" max="${last}" value="${page}" required></label>
    <span>of ${fmt(last)}</span><button class="icon-btn" aria-label="Go to page">${icon('arrow-right')}</button></form>`;
}

function addResource(reload) {
  const form = modal('Add resource', `<form class="stack">
    <label>Title<input required name="title" maxlength="200"></label>
    <label>Link<input required name="url" type="url" placeholder="https://" maxlength="2048"></label>
    <label>Track<select name="track"><option>Agent evals</option><option>Research engineering</option><option>Applied AI</option><option>Interview prep</option></select></label>
    <label>Study task<textarea name="task" rows="3" maxlength="2000"></textarea></label>
    <p role="alert" hidden></p><button class="primary">Save resource</button></form>`).querySelector('form');
  bindForm(form, async data => {
    await study('resource', data);
    dialog.close();
    await reload();
    toast('Resource saved.');
  });
}

function unitRow(unit) {
  return `<article class="unit">
    <span class="mission-mark type-${unit.kind}">${missionIcon(unit.kind)}</span>
    <div class="grow">
      <button class="title-btn" data-unit="${unit.first}">${esc(unit.title)}</button>
      <div class="meta">Phase ${unit.phase} · ${unit.kind} · ${range(unit.first, unit.last)}</div>
    </div>
    <div class="unit-progress"><span>${unit.cleared} / ${unit.total} cleared</span>
      ${meter(unit.cleared,unit.total,unit.title)}</div>
    <a class="button" href="#read/${unit.first}">Read ${icon('book-open')}</a>
  </article>`;
}

async function openUnit(unit, home, gaps) {
  const panel = modal(unit.title, `<p class="muted">${range(unit.first,unit.last)} · ${unit.read} pages marked read · ${unit.cleared} of ${unit.total} missions cleared</p>
    <div class="line"><a class="button" href="#phase/${unit.phase}">Phase ${unit.phase}</a>${pageLink(unit.first, 'Original pages')}</div>
    ${gaps.filter(gap=>gap.page>=unit.first && gap.page<=unit.last).map(gap=>
      `<p class="warning">The guide has only a title on ${pageLink(gap.page,'p. '+fmt(gap.page))}. ${pageLink(4739, 'Read the agent workflows lesson')}</p>`).join('')}
    <details class="page-coverage"><summary>Page coverage · ${fmt(unit.last-unit.first+1-unit.read)} unread</summary>
      <div class="page-grid"></div></details>
    <label class="search">${icon('magnifying-glass')}<input aria-label="Search sections" placeholder="Search sections" type="search"></label>
    <div id="sections" class="list-loading">Loading sections…</div>`,'wide');
  const container = panel.querySelector('#sections');
  const {lessons,readPages} = await api('lessons?unit=' + unit.first);
  if (!container.isConnected) return;
  const read = new Set(readPages);
  panel.querySelector('.page-grid').innerHTML = Array.from({length:unit.last-unit.first+1},(_,offset)=>{
    const p=unit.first+offset;
    return `<a class="${read.has(p)?'read':''}" href="#read/${p}" aria-label="Page ${p}, ${read.has(p)?'read':'unread'}">
      ${read.has(p)?icon('check'):''} ${fmt(p)}</a>`;
  }).join('');
  const input = panel.querySelector('input');
  function render() {
    const term = input.value.toLowerCase().trim();
    const matches = lessons.filter(row => [row.title,row.section_number,row.first].join(' ').toLowerCase().includes(term));
    container.innerHTML = matches.map(row =>
      `<div class="section-line">${missionRow(row, home.current, !!row.cleared)}
        <a href="#lesson/${row.id}" class="text-link">${row.cleared ? 'Replay' : row.id === home.current?.id ? 'Study' : 'Practice'}</a></div>`).join('') ||
      '<p class="empty">No matching section.</p>';
  }
  input.oninput = render;
  render();
}

export async function library(home, visible) {
  let data = await api('library');
  if (!visible()) return;
  const last = home.phases.at(-1).last;
  main.innerHTML = `<header class="page-head">
    <div><h1>Library</h1><p>${fmt(last)} pages across 12 books, 97 papers and 25 teaching modules</p></div>
    <div class="inline"><a class="button" href="/guide.pdf" target="_blank" rel="noopener">Original PDF ${icon('arrow-up-right')}</a>
    <button id="add-resource" class="primary">${icon('plus')} Add resource</button></div>
    </header>
    <section class="coverage panel">
      <div><strong>${fmt(home.progress.pages_read)} <small>/ ${fmt(last)}</small></strong>Pages marked read
        ${meter(home.progress.pages_read,last,'Pages read')}</div>
      <div><strong>${fmt(home.totals.cleared)} <small>/ ${fmt(home.phases.reduce((count,row)=>count+row.total,0))}</small></strong>Missions cleared
        ${meter(home.totals.cleared,home.phases.reduce((count,row)=>count+row.total,0),'Missions cleared')}</div>
      ${lookupForm(last,home.current?.focus || 1)}
    </section>
    <div class="tabs" aria-label="Library sections">${catalogTabs.map((tab,index)=>`<button data-tab="${index}">${tab}</button>`).join('')}</div>
    <div class="toolbar">
      <label class="search">${icon('magnifying-glass')}<input id="library-search" type="search" placeholder="Search titles or the full guide" aria-label="Search library"></label>
      <select id="unit-kind" aria-label="Source type"><option value="">All sources</option><option>Book</option><option>Paper</option><option>Module</option></select>
      <select id="unit-phase" aria-label="Filter by phase"><option value="">All phases</option>${planets.map(([name,title],index)=>`<option value="${index}">${index} · ${esc(title)}</option>`).join('')}</select>
      <select id="unit-progress" aria-label="Coverage"><option>All progress</option><option>Untouched</option><option>In progress</option><option>Cleared</option></select>
      <select id="resource-progress" aria-label="Resource status" hidden><option>All progress</option><option>To study</option><option>Complete</option></select>
    </div>
    <div id="library-results"></div>`;
  const results = main.querySelector('#library-results');
  const input = main.querySelector('#library-search');
  const kind = main.querySelector('#unit-kind');
  const phase = main.querySelector('#unit-phase');
  const progress = main.querySelector('#unit-progress');
  const resourceProgress = main.querySelector('#resource-progress');
  let tab = 0;
  let generation = 0;

  async function searchPages(query, offset, request, sources) {
    const holder = results.querySelector('#page-results');
    if (!holder) return;
    try {
      const scope = sources.length === data.units.length ? '' : '&units=' + sources.map(unit=>unit.first).join(',');
      const response = await api('search?q=' + encodeURIComponent(query) + '&offset=' + offset + scope);
      if (request !== generation || !holder.isConnected) return;
      const matches = response.results;
      holder.innerHTML = `<div class="list-title"><h2>In the guide</h2>
        <div class="inline"><button id="prev-hits" ${offset ? '' : 'disabled'}>Previous</button>
        <button id="next-hits" ${response.more ? '' : 'disabled'}>Next</button></div></div>
        <div class="panel">${matches.map(row => `<a class="search-hit" href="#read/${row.page}"><span class="meta">p. ${fmt(row.page)} · ${esc(row.title)}</span>
        <p>${esc(row.snippet)}</p></a>`).join('') || '<p class="empty">No matching pages in this group.</p>'}</div>`;
      holder.querySelector('#prev-hits').onclick = () => searchPages(query, offset-25, request, sources);
      holder.querySelector('#next-hits').onclick = () => searchPages(query, offset+25, request, sources);
    } catch (failure) {
      if (request === generation) holder.textContent = failure.message;
    }
  }

  function draw() {
    clearTimeout(searchTimer);
    const request = ++generation;
    const query = input.value.trim().toLowerCase();
    const matches = values => values.join(' ').toLowerCase().includes(query);
    for (const button of main.querySelectorAll('[data-tab]')) button.setAttribute('aria-pressed', Number(button.dataset.tab) === tab);
    for (const select of [kind,phase,progress]) select.hidden = tab !== 0;
    resourceProgress.hidden = tab !== 2;
    input.placeholder = ['Search titles or the full guide','Search notes, work and paper logs','Search saved links and courses'][tab];
    if (tab === 1) {
      const notes = data.notes.filter(note=>matches([note.page,note.title,note.note]));
      const logs = data.papers.filter(log=>matches([log.title,log.scan,log.analysis,log.reconstruction]));
      const work = data.work.filter(item=>matches([item.title,item.content,item.first,item.kind]));
      results.innerHTML = `<section class="panel">${notes.map(note =>
        `<a href="#read/${note.page}" class="search-hit"><span class="meta">${icon(note.bookmark?'bookmark-simple':'note-pencil')} p. ${fmt(note.page)} · ${esc(note.title)}</span>
        <p>${esc(note.note || 'Bookmarked page')}</p></a>`).join('')}
        ${logs.map(log=>`<article class="search-hit"><h3>${esc(log.title)}</h3>${['scan','analysis','reconstruction'].map(field=>log[field]?
          `<p><b>${field}</b>  ${esc(log[field])}</p>`:'').join('')}${pageLink(log.unit,'Read paper')}</article>`).join('')}
        ${work.map(item=>`<details class="search-hit saved-work">
          <summary>${esc(item.title)} · Question ${item.step+1}</summary>
          <p class="meta">${dateLabel(item.updated)} · p. ${fmt(item.first)}</p>
          <p class="pre">${esc(item.content)}</p>
          <a class="text-link" href="#lesson/${item.lesson}">Open mission ${icon('arrow-right')}</a>
          </details>`).join('')}
        ${notes.length+logs.length+work.length ? '' : `<p class="empty">${query?'No saved work or notes match.':'Bookmark a page or save your work to find it here.'}</p>`}</section>`;
      return;
    }
    if (tab === 2) {
      const resources = data.resources.filter(row=>matches([row.title,row.track,row.task,row.url]) &&
        (!resourceProgress.selectedIndex || Boolean(row.complete) === (resourceProgress.selectedIndex === 2)));
      const links = data.links.filter(row=>matches([row.label,row.url]));
      results.innerHTML = `<div class="panel">${resources.map(resource=>`<article class="unit">
        <div class="grow">${external(resource.url,resource.title)}
        <div class="meta">${esc(resource.track)}</div><p>${esc(resource.task)}</p></div>
        <button data-resource="${esc(resource.url)}" aria-pressed="${!!resource.complete}">${resource.complete ? 'Reopen task':'Mark complete'}</button></article>`).join('')
        || '<p class="empty">No saved links match.</p>'}</div>
        <h2 class="subhead">Companion links in the guide</h2><div class="panel">
        ${links.map(row=>`<div class="unit"><div class="grow">${external(row.url,row.label)}</div>${pageLink(row.page, 'p. '+fmt(row.page))}</div>`).join('')
        || '<p class="empty">No matching companion links.</p>'}</div>`;
      return;
    }
    const sources = data.units.filter(unit=>(!kind.value || unit.kind === kind.value)
      && (!phase.value || unit.phase === Number(phase.value))
      && [true,!unit.started && !unit.cleared && !unit.read,(unit.started || unit.cleared || unit.read) && unit.cleared < unit.total,unit.cleared===unit.total][progress.selectedIndex]);
    const units = sources.filter(unit=>matches([unit.title, unit.kind, unit.first]));
    results.innerHTML = `${query && sources.length ? '<section id="page-results" class="page-results">Searching the guide…</section>':''}
      <div class="list-title"><h2>${units.length} sources</h2><span class="meta">In guide order</span></div>
      <div class="panel">${units.map(unitRow).join('') || '<p class="empty">No matching titles.</p>'}</div>`;
    if (query && sources.length) searchTimer = setTimeout(()=>searchPages(query,0,request,sources),260);
  }

  async function reload() {
    data = await api('library');
    if (visible()) draw();
  }
  results.addEventListener('resources-changed', reload);
  for (const button of main.querySelectorAll('[data-tab]')) button.onclick = () => {
    tab = Number(button.dataset.tab);
    input.value = '';
    draw();
  };
  bindForm(main.querySelector('.lookup'), fields => {location.hash = '#read/' + fields.page;});
  main.querySelector('#add-resource').onclick = () => addResource(async () => {
    tab=2;
    input.value='';
    resourceProgress.selectedIndex=0;
    await reload();
  });
  results.onclick = async event => {
    const button = event.target.closest('button');
    if (!button) return;
    if (button.dataset.unit) await openUnit(data.units.find(unit => unit.first === Number(button.dataset.unit)), home, data.gaps);
    if (button.dataset.resource) {
      await study('resource-complete', {url:button.dataset.resource,value:button.getAttribute('aria-pressed') !== 'true'});
      await reload();
    }
  };
  input.oninput = kind.onchange = phase.onchange = progress.onchange = resourceProgress.onchange = draw;
  draw();
}

function timeLabel(seconds) {
  return `${String(Math.floor(seconds / 60)).padStart(2,'0')}:${String(seconds % 60).padStart(2,'0')}`;
}

function sendTime(state, keepalive=false) {
  const seconds = state.pending;
  if (!seconds) return Promise.resolve();
  state.pending = 0;
  return study('tick', {day:state.home.day.day, seconds}, {keepalive}).catch(error=>{
    state.pending += seconds;
    errorMessage(error);
  });
}

function syncInput(state, keepalive=false) {
  clearTimeout(state.writeTimer);
  if (!state.dirty) return state.writes;
  const task = state.dirty;
  state.dirty = null;
  state.writes = state.writes.then(()=>study(task.action,task.fields,{keepalive})).then(()=>{
    if (task.label?.isConnected && !state.dirty) task.label.textContent='Saved';
  }).catch(error=>{
    if (!state.dirty) state.dirty = task;
    if (task.label?.isConnected) task.label.textContent='Save failed';
    errorMessage(error);
  });
  return state.writes;
}

function autosave(state, action, fields, label) {
  if (state.dirty && state.dirty.action!==action) syncInput(state);
  state.dirty = {action,fields,label};
  if (label) label.textContent='Saving…';
  clearTimeout(state.writeTimer);
  state.writeTimer=setTimeout(()=>syncInput(state),400);
}

export async function closeStudy() {
  clearInterval(clock);
  clearTimeout(searchTimer);
  runner?.terminate();
  runner = null;
  const state = active;
  active = null;
  if (!state) return;
  await Promise.all([sendTime(state),syncInput(state)]);
}

window.addEventListener('pagehide', () => {
  if (active) {
    sendTime(active,true);
    syncInput(active,true);
  }
});

function startClock(state) {
  const timer = main.querySelector('#study-clock');
  if (!timer) return;
  const budget = state.home.day.minutes * 60;
  function showTime() {
    const remaining = Math.max(0,budget-state.seconds);
    timer.innerHTML=icon(state.paused?'play':'pause') + timeLabel(remaining);
    timer.setAttribute('aria-label', (state.paused?'Resume':'Pause')+' timer, '+timeLabel(remaining)+' remaining');
  }
  timer.onclick=async () => {
    state.paused=!state.paused;
    showTime();
    if (state.paused) await sendTime(state);
  };
  showTime();
  clock = setInterval(() => {
    if (state !== active || state.paused || document.hidden || dialog.open) return;
    state.seconds++;
    state.pending++;
    if (state.pending >= 10) sendTime(state);
    if (state.seconds === budget) {
      state.paused=true;
      toast('Session target reached. Finish the day from Voyage or keep studying.');
    }
    showTime();
  },1000);
}

function pageNotes(state) {
  const page = state.pageInfo;
  const form = modal('Notes · page '+fmt(page.page), `<form class="stack">
    <label>What do you want to remember?<textarea rows="8" maxlength="30000" name="note" autofocus>${esc(page.note)}</textarea></label>
    <p role="alert" hidden></p><div class="line"><span class="meta" id="note-status"></span><button class="primary">Save note</button></div>
  </form>`).querySelector('form');
  const save = () => {
    page.note = form.elements.note.value;
    autosave(state,'note',{page:page.page, value:page.note},form.querySelector('#note-status'));
  };
  form.elements.note.oninput=save;
  dialog.addEventListener('close',()=>{
    if (!state.info && active === state && page === state.pageInfo) lookupPanel(state);
  },{once:true});
  bindForm(form, async () => {
    save();
    await syncInput(state);
    if (!state.dirty) {
      dialog.close();
      toast('Note saved to your notebook.');
    }
  });
}

function paperNotes(state, unit) {
  const record = state.info?.journal || state.journal || {};
  const prompts = [
    ['scan','Scan','What question does this paper ask, and what is new?'],
    ['analysis','Analysis','Which result or figure supports the claim? What assumption matters?'],
    ['reconstruction','Reconstruction','How would you reproduce or challenge it?']
  ];
  const form = modal('Three-pass paper log', `<form class="stack">
    ${prompts.map(([key,label,prompt],number)=>`<label>${number+1}. ${label}<span class="meta">${prompt}</span>
      <textarea rows="3" name="${key}" maxlength="30000">${esc(record[key])}</textarea></label>`).join('')}
    <div class="line"><span class="meta" id="paper-status"></span><button class="primary">Save paper log</button></div></form>`).querySelector('form');
  const save = () => {
    const values = Object.fromEntries(new FormData(form));
    if (state.info) state.info.journal=values;
    else state.journal=values;
    autosave(state,'paper',{unit, ...values},form.querySelector('#paper-status'));
  };
  form.oninput=save;
  bindForm(form, async ()=>{
    save();
    await syncInput(state);
    if (!state.dirty) dialog.close();
  });
}

function readerControls(state) {
  const last = state.home.phases.at(-1).last;
  return `<div class="reader-tools">
    <button class="icon-btn" aria-label="Previous page" id="prev-page">${icon('caret-left')}</button>
    ${lookupForm(last,state.page)}
    <button class="icon-btn" aria-label="Next page" id="next-page">${icon('caret-right')}</button>
    <span class="grow"></span>
    <button class="icon-btn" id="zoom-out" aria-label="Zoom out">${icon('minus')}</button>
    <button id="fit" class="subtle" aria-label="Fit to width">100%</button>
    <button class="icon-btn" id="zoom-in" aria-label="Zoom in">${icon('plus')}</button>
    <button id="bookmark" class="icon-btn" aria-label="Bookmark page">${icon('bookmark-simple')}</button>
    <button id="notes" class="icon-btn" aria-label="Page notes">${icon('note-pencil')}</button>
    </div>
    <div class="paper-window" tabindex="0" aria-label="Guide page, scroll to read"><div id="page-image"></div></div>
    <div class="reader-bottom"><button id="read-page" class="subtle"></button>
    <button id="select-area" class="subtle" aria-pressed="false" title="Ask AI about an area" aria-label="Select area for Ask AI">${icon('selection')}<span>Select area</span></button>
    <a id="full-pdf" target="_blank" rel="noopener" class="text-link">Open PDF ${icon('arrow-up-right')}</a></div>`;
}

function updatePageStatus(state) {
  const page = state.pageInfo;
  const bookmark = main.querySelector('#bookmark');
  bookmark.setAttribute('aria-pressed',!!page.bookmark);
  bookmark.title = page.bookmark ? 'Remove bookmark':'Bookmark page';
  const read = main.querySelector('#read-page');
  read.setAttribute('aria-pressed',!!page.read_at);
  read.innerHTML = page.read_at ? icon('check-circle')+' Marked read' : icon('circle')+' Mark page read';
  main.querySelector('#full-pdf').href='/guide.pdf#page='+page.page;
}

function lookupPanel(state) {
  const page = state.pageInfo;
  const area = main.querySelector('#activity');
  area.innerHTML = `<div class="activity-body">
    <a class="back" href="#phase/${page.phase}">${planet(page.phase)} Phase ${page.phase} · ${planets[page.phase][0]}</a>
    <h2>${esc(page.title)}</h2><p class="muted">${page.kind} · ${range(page.unit,page.last)}</p>
    ${page.page===10028?'<p class="callout">This edition gives Chapter 12 only a title. The guide covers agent workflows on page 4,739. <a href="#read/4739">Read that section</a></p>':''}
    <h3>Practice on this page</h3>${page.lessons.map(lesson=>`<a class="review-link" href="#lesson/${lesson.id}"><span class="grow">${esc(lesson.title)}</span>${icon('arrow-right')}</a>`).join('')}
    ${page.kind==='Paper'?'<button id="paper-log">Three-pass paper log</button>':''}
    ${page.links.length?`<h3>Companion links</h3>${page.links.map(link=>`<div class="link-row">${external(link.url,link.label.split('http')[0].trim() || new URL(link.url).hostname)}</div>`).join('')}`:''}
    ${page.note?`<h3>Your note</h3><p class="pre">${esc(page.note)}</p>`:''}
    ${state.home.current?`<a class="button" href="#lesson/${state.home.current.id}">${icon('play-circle')} Resume voyage</a>`:''}
    </div>`;
  const log = area.querySelector('#paper-log');
  if (log) log.onclick=async ()=>{
    const saved = (await api('library')).papers.find(item=>item.unit===page.unit);
    state.journal=saved || {};
    paperNotes(state,page.unit);
  };
}

function renderImage(state) {
  const target = main.querySelector('#page-image');
  const info = state.pageInfo;
  const width = state.zoom > 1.6 ? 2800 : state.zoom > 1 ? 2000 : 1400;
  const url = `/api/render?page=${state.page}&width=${width}&edition=${state.home.edition.slice(0,10)}`;
  target.style.width=state.zoom*100+'%';
  target.style.aspectRatio=info.width+' / '+info.height;
  main.querySelector('#fit').textContent=Math.round(state.zoom*100)+'%';
  main.querySelector('#zoom-in').disabled=state.zoom >= 3;
  main.querySelector('#zoom-out').disabled=state.zoom <= .75;
  if (target.querySelector('img')?.getAttribute('src')===url) return;
  const image = new Image();
  image.alt = `${info.title}, original page ${info.page}`;
  image.onerror = () => {
    if (target.contains(image)) {
      target.innerHTML='<button>Retry loading page</button>';
      target.querySelector('button').onclick=()=>renderImage(state);
    }
  };
  image.src=url;
  target.replaceChildren(image);
  textLayer(target,info);
}

async function loadPage(state, page) {
  const version = ++state.pageVersion;
  const info = await api('page?page=' + page);
  if (active !== state || version !== state.pageVersion) return;
  state.page=page;
  state.pageInfo=info;
  main.querySelector('.lookup').elements.page.value=page;
  main.querySelector('#prev-page').disabled=page===1;
  main.querySelector('#next-page').disabled=page===state.home.phases.at(-1).last;
  renderImage(state);
  main.querySelector('.paper-window').scrollTo(0,0);
  updatePageStatus(state);
  window.dispatchEvent(new Event('orbit-page'));
  if (!state.info) {
    history.replaceState(null,'','#read/'+page);
    lookupPanel(state);
  } else if (state.mode==='voyage') {
    await study('resume',{lesson:state.info.lesson.id,page});
  }
}

function bindReader(state) {
  bindForm(main.querySelector('.lookup'),fields=>loadPage(state,Number(fields.page)));
  main.querySelector('#prev-page').onclick=()=>loadPage(state,state.page-1);
  main.querySelector('#next-page').onclick=()=>loadPage(state,state.page+1);
  for (const [id,delta] of [['zoom-out',-.25],['zoom-in',.25],['fit',0]]) {
    main.querySelector('#'+id).onclick=()=>{
      state.zoom = delta ? Math.max(.75, Math.min(3,state.zoom+delta)) : 1;
      renderImage(state);
    };
  }
  main.querySelector('#notes').onclick=()=>pageNotes(state);
  for (const [id,action,key] of [['bookmark','bookmark','bookmark'],['read-page','read','read_at']]) {
    const button=main.querySelector('#'+id);
    button.onclick=async ()=>{
      const page=state.page;
      button.disabled=true;
      try {
        await syncInput(state);
        const info = await study(action,{page,value:!state.pageInfo[key]});
        if (state===active && page===state.page) {
          state.pageInfo=info;
          updatePageStatus(state);
          if (action==='bookmark') toast(info.bookmark?'Page bookmarked.':'Bookmark removed.');
        }
      } finally {button.disabled=false;}
    };
  }
}

function switchPane(pane) {
  main.querySelector('.study-layout').dataset.pane=pane;
  for (const tab of main.querySelectorAll('[data-view]')) tab.setAttribute('aria-pressed',tab.dataset.view === pane);
}

function optionFields(step, draft) {
  if (step.type==='choice') return `<fieldset class="choices"><legend class="sr-only">Choose an answer</legend>
    ${step.options.map((option,index)=>`<label><input name="answer" required type="radio" value="${esc(option)}">
      <span>${String.fromCharCode(65+index)}</span>${esc(option)}</label>`).join('')}</fieldset>`;
  if (step.type==='order') return `<div id="ordered"></div><div class="inline"><button type="button" class="subtle" id="reset-order">${icon('arrow-counter-clockwise')} Reset order</button></div>`;
  if (step.type==='number') return '<label>Your answer<input name="answer" type="text" inputmode="decimal" required autocomplete="off"></label>';
  if (step.type==='python') return `<label class="editor-label"><span class="line">Python <small class="save-state"></small></span>
    <textarea name="answer" class="code-editor" spellcheck="false" autocomplete="off" autocapitalize="off" maxlength="60000" rows="9" required>${esc(draft ?? step.starter)}</textarea></label>
    <div class="test-cases">${step.tests.map(test=>`<div>${icon('circle')}<code>${esc(test)}</code></div>`).join('')}</div>
    <pre class="test-output" hidden></pre>
    <button type="button" class="subtle" id="starter">${icon('arrow-counter-clockwise')} Restore starter</button>`;
  return `<label><span class="line">Your work <small class="save-state"></small></span>
    <textarea name="answer" rows="6" minlength="20" maxlength="60000" required placeholder="Write your explanation or paste code, a link and observed results.">${esc(draft)}</textarea></label>
    <fieldset class="rubric"><legend>Check your work</legend>
      ${step.rubric.map(item=>`<label><input type="checkbox" required>${esc(item)}</label>`).join('')}</fieldset>`;
}

function bindOrder(form, step, selected) {
  const list=form.querySelector('#ordered');
  function draw() {
    const choices=step.options.filter(item=>!selected.includes(item));
    list.innerHTML=`<p class="meta">Choose in sequence · ${selected.length} / ${step.options.length}</p>`+
      [...selected,...choices].map(item=>{
        const position=selected.indexOf(item);
        return `<button type="button" data-order="${step.options.indexOf(item)}" class="order-choice ${position>=0?'picked':''}">
          <span>${position<0?icon('plus'):position+1}</span>${esc(item)}${position<0?'':icon('x')}</button>`;
      }).join('');
  }
  list.onclick=event=>{
    const button=event.target.closest('[data-order]');
    if (!button) return;
    const item=step.options[Number(button.dataset.order)];
    if (selected.includes(item)) selected.splice(selected.indexOf(item),1);
    else selected.push(item);
    draw();
  };
  form.querySelector('#reset-order').onclick=()=>{selected.length=0; draw();};
  draw();
}

function runPython(step, source, form) {
  const messages=form.querySelector('.test-output');
  messages.hidden=false;
  messages.textContent='Running Python locally…';
  const worker = new Worker('/python-worker.js');
  runner = worker;
  return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>finish(null,'Time limit reached. Check the loop bounds and try again.'),30000);
    function finish(result,error) {
      clearTimeout(timer);
      worker.terminate();
      if (runner===worker) runner=null;
      if (error) {
        messages.textContent=error;
        reject(new Error('Check the code and run it again.'));
        return;
      }
      const lines=form.querySelectorAll('.test-cases div');
      result.passed.forEach((passed,index)=>{
        lines[index].className=passed?'passed':'failed';
        lines[index].querySelector('i').className='ph ph-'+(passed?'check-circle':'x-circle');
      });
      messages.textContent=[result.output,...result.errors.filter(Boolean)].join('\n');
      messages.hidden=!messages.textContent;
      resolve(result.passed);
    }
    worker.onerror=()=>finish(null,'The local Python runtime could not start. Reload and try again.');
    worker.onmessage=event=>finish(event.data,event.data.error);
    worker.postMessage({source,tests:step.tests});
  });
}

function bindWork(form, state, step) {
  const field=form.elements.answer;
  const label=form.querySelector('.save-state');
  field.oninput=()=>autosave(state,'draft',{lesson:state.info.lesson.id,step:state.index,value:field.value},label);
  if (step.type==='python') {
    field.onkeydown=event=>{
      if(event.key==='Tab' && !event.shiftKey) {
        event.preventDefault();
        field.setRangeText('    ',field.selectionStart,field.selectionEnd,'end');
        field.oninput();
      }
    };
    form.querySelector('#starter').onclick=()=>{field.value=step.starter; field.oninput();};
  }
}

function drawActivity(state) {
  const {lesson, steps, drafts, explanation, attempts} = state.info;
  const step=steps[state.index];
  const area=main.querySelector('#activity');
  const source=step.page || lesson.focus;
  const modeText={practice:'Practice · no XP',review:'Spaced review',voyage:'+'+lesson.xp+' XP'}[state.mode];
  const paper=lesson.source_kind==='Paper' && lesson.kind!=='Boss';
  area.innerHTML=`<div class="activity-body">
    <div class="line"><span class="category">${missionIcon(lesson.kind)} ${lesson.kind}</span><span class="xp">${modeText}</span></div>
    <h2>${esc(lesson.title)}</h2>
    <p class="explanation">${esc(explanation)}</p>
    <div class="inline">
      <button class="source-button" data-source="${source}">${icon('book-open')} ${range(lesson.first,lesson.last)}</button>
      ${paper?`<button class="source-button" id="paper-log">${icon('notebook')} Paper log</button>`:''}
    </div>
    <div class="step-label">${state.mode==='review'?'Review':`Question ${state.index+1} of ${steps.length}`} ${meter(state.index+1,steps.length,'Question progress')}</div>
    <form id="challenge" class="stack">
      <h3 class="pre">${esc(step.question)}</h3>
      ${optionFields(step,drafts[state.index])}
      <details class="hint"><summary>${icon('lightbulb')} Hint</summary><p>${esc(step.hint)}</p></details>
      <p role="alert" hidden></p>
      <div id="result" aria-live="polite"></div>
      <button id="check-answer" class="primary">
        ${step.type==='python'?icon('play')+' Run tests':step.type==='work'?'Save self-assessment':'Check answer'}</button>
    </form>
    ${attempts.length?`<details class="hint history"><summary>${icon('clock-counter-clockwise')} Earlier attempts</summary>
      ${attempts.map(attempt=>`<p class="pre">${attempt.correct?'Passed':'Retry'} · ${esc(attempt.answered.slice(0,10))}<br>${esc(attempt.value)}</p>`).join('')}</details>`:''}
    </div>`;
  area.scrollTop=0;
  const form=area.querySelector('form');
  const selected=[];
  if (step.type==='order') bindOrder(form,step,selected);
  if (['python','work'].includes(step.type)) bindWork(form,state,step);
  if (paper) area.querySelector('#paper-log').onclick=()=>paperNotes(state,lesson.unit);
  area.onclick=event=>{
    const sourceButton=event.target.closest('[data-source]');
    if (sourceButton) {
      loadPage(state,Number(sourceButton.dataset.source));
      switchPane('source');
    }
  };
  bindForm(form,async data=>{
    const submit=form.querySelector('#check-answer');
    if (step.type==='order' && selected.length!==step.options.length) throw new Error('Select all the steps in order.');
    const value=step.type==='order' ? selected : data.answer;
    const payload={lesson:lesson.id,step:state.index,mode:state.mode,answer:value};
    if (step.type==='work') payload.checks=[...form.querySelectorAll('.rubric input')].map(checkbox=>checkbox.checked);
    if (step.type==='python') {
      form.elements.answer.readOnly=true;
      const reset=form.querySelector('#starter');
      reset.disabled=true;
      try {payload.tests=await runPython(step,value,form);}
      finally {form.elements.answer.readOnly=false;reset.disabled=false;}
    }
    if (active!==state) return;
    await syncInput(state);
    const result=await study('answer',payload);
    if (active!==state) return;
    const resultBox=form.querySelector('#result');
    resultBox.className=result.correct?'correct':'incorrect';
    resultBox.innerHTML=`<strong>${icon(result.correct?'check-circle':'arrow-counter-clockwise')} ${result.correct ?
      (step.type==='work'?'Self-assessment saved':'Correct') : 'Try again'}</strong>
      <p>${esc(result.feedback)}</p>
      ${result.reviewDue?`<p class="meta">Next review · ${dateLabel(result.reviewDue)}</p>`:''}
      <button type="button" class="subtle" data-source="${result.page}">Source · p. ${fmt(result.page)}</button>`;
    if (!result.correct) {
      submit.scrollIntoView({block:'nearest'});
      return;
    }
    form.querySelectorAll('input,textarea,button:not([data-source])').forEach(field=>{field.disabled=true;});
    submit.hidden=true;
    const next=document.createElement('button');
    next.type='button';
    next.className='primary';
    next.innerHTML=(result.finished ? result.xp?'Collect '+result.xp+' XP':state.mode==='review'?'Finish review':'Finish practice':'Next question') + ' ' + icon('arrow-right');
    form.append(next);
    next.onclick=async ()=>{
      if (result.finished) {
        await finishLesson(state,result);
      } else {
        state.index++;
        drawActivity(state);
        const target=steps[state.index].page;
        if (target && target!==state.page) await loadPage(state,target);
      }
    };
    next.focus({preventScroll:true});
    next.scrollIntoView({block:'nearest'});
  });
}

async function finishLesson(state,result) {
  state.paused=true;
  await sendTime(state);
  const home=await api('home');
  if (active!==state) return;
  window.dispatchEvent(new CustomEvent('orbit-progress',{detail:home}));
  const reward=home.parts.find(part=>result.xp && part.required===home.totals.cleared);
  const boss=state.info.lesson.kind==='Boss';
  const finishedDay=home.dayComplete;
  const next=home.current;
  const nextLabel=finishedDay?'Finish day '+home.day.day:'Next mission';
  const panel=main.querySelector('#activity');
  panel.innerHTML=`<div class="reward">
    <div class="reward-icon">${icon(boss?'trophy':'check-circle')}</div>
    <h2>${result.xp?boss?'Planet cleared':'Mission cleared':state.mode==='review'?'Review complete':'Practice complete'}</h2>
    ${result.xp?`<strong class="earned-xp">+${result.xp} XP</strong><p>${fmt(home.totals.xp)} XP total</p>`:'<p>Practice leaves your voyage in place.</p>'}
    ${reward?`<a href="#hangar" class="part-earned">${icon('rocket-launch')} ${reward.name} unlocked ${icon('arrow-up-right')}</a>`:''}
    ${boss && result.xp && next?`<p>${planets[next.phase][0]} unlocked</p>`:''}
    ${result.xp && next ? `<button id="continue" class="primary">${nextLabel} ${icon('arrow-right')}</button>`:''}
    <a class="text-link" href="#voyage">Back to voyage</a>
    </div>`;
  panel.scrollTop=0;
  const button=panel.querySelector('#continue');
  if (button) button.onclick=async ()=>{
    if (finishedDay) await study('end-day',{day:home.day.day});
    location.hash=finishedDay?'#voyage':'#lesson/'+next.id;
  };
}

export async function openStudy(route, id, reviewStep, home, visible) {
  const info=route==='read'?null:await api('lesson?id='+encodeURIComponent(id));
  if (!visible()) return;
  const mode=route==='review'?'review':info?.canEarn?'voyage':'practice';
  const index=mode==='review'?Number(reviewStep):info?.step || 0;
  if (info && !info.steps[index]) throw new Error('Open this activity from the voyage.');
  const page=info?(mode==='review' ? info.steps[index].page || info.lesson.focus : info.page):Number(id);
  const state={
    info, home, page, index, mode, zoom:1, pageVersion:0, writes:Promise.resolve(),
    seconds:home.day.seconds, paused:false, pending:0
  };
  active=state;
  const back=info && mode!=='practice'?'voyage':'library';
  main.innerHTML=`<div class="study-head">
      <a href="#${back}" class="back">${icon('arrow-left')} ${back==='voyage'?'Voyage':'Library'}</a>
      <div class="grow">${info ? `Phase ${info.lesson.phase} · ${esc(info.lesson.source)}`:'Source reader'}</div>
      ${info && mode!=='practice'?`<button class="timer" id="study-clock">${icon('pause')} ${timeLabel(home.day.minutes*60)}</button>`:''}
    </div>
    <div class="mobile-switch">
      <button data-view="source">${icon('book-open')} Source</button>
      <button data-view="activity">${icon('lightning')} ${info?'Challenge':'Details'}</button>
    </div>
    <div class="study-layout">
      <section class="reader panel" aria-label="Source">${readerControls(state)}</section>
      <section class="panel activity" id="activity" aria-label="Practice"></section>
    </div>`;
  for (const button of main.querySelectorAll('[data-view]')) button.onclick=()=>switchPane(button.dataset.view);
  switchPane('source');
  await loadPage(state,page);
  if (active!==state) return;
  bindReader(state);
  if (info) drawActivity(state);
  startClock(state);
}
