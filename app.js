import {
  api, study, main, dialog, modal, toast, icon, planet, planets, fmt, range, meter, dateLabel,
  missionRow, targets, escapeText as esc
} from './ui.js';
import { openStudy, library, closeStudy } from './learn.js';
import { jobs } from './jobs.js';
import { settings } from './settings.js';

let home;
let routeVersion = 0;
let migrationWarning = '';

function currentPhase() {
  return home.current?.phase ?? planets.length - 1;
}

function ship() {
  const parts = home.parts.filter(part => part.equipped).map(part => 'part-' + part.id).join(' ');
  return `<span class="craft ${parts}"><span class="shield"></span>
    <span class="exhaust"></span><img src="/assets/ship.png" alt="Your survey ship"></span>`;
}

function player() {
  const level = Math.floor(home.totals.xp / 250) + 1;
  document.querySelector('#player').innerHTML = `<a class="level" href="#hangar">
    <span class="level-gem">${icon('lightning')}</span>
    <span><span class="level-info"><strong>Level ${level}</strong> ${fmt(home.totals.xp)} XP</span>
    ${meter(home.totals.xp % 250, 250, 'XP toward next level')}</span>
  </a><a class="avatar" href="#hangar" title="Ship and rewards" aria-label="Ship and rewards">${icon('rocket')}</a>`;
}

function planetRoute() {
  const active = currentPhase();
  const path = home.phases.map(phase => {
    const number = phase.phase;
    const title = planets[number][0] + ' · ' + planets[number][1];
    const status = number === active ? 'selected' : number < active ? 'done' : 'future';
    return `<a href="#phase/${number}" class="stop ${status}" title="${esc(title)}" aria-label="Phase ${number}, ${esc(title)}">
      ${planet(number)}${number < active ? icon('check-circle') : ''}</a>`;
  }).join('');
  return `<div class="route-strip"><div class="route" aria-label="Planet route">${path}</div>
    <button class="map-btn" id="open-map">${icon('map-trifold')}<span>Phase map</span></button></div>`;
}

function phaseMap() {
  const items = home.phases.map(phase => {
    const [name, title] = planets[phase.phase];
    const active = phase.phase === currentPhase();
    return `<a class="map-row ${active ? 'active' : ''}" href="#phase/${phase.phase}">
      ${planet(phase.phase)}<span class="grow"><strong>${title}</strong>
      <span class="meta">Phase ${phase.phase} · ${name} · ${range(phase.first, phase.last)}</span></span>
      <span class="meta">${phase.cleared}/${fmt(phase.total)}</span>
      ${icon(active ? 'navigation-arrow' : phase.cleared === phase.total ? 'check-circle' : 'lock-simple')}</a>`;
  }).join('');
  modal('Phase map', `<div class="map-list">${items}</div>`, 'wide');
}

function briefing() {
  const next = home.jobs.next;
  const campaign = home.jobs.campaign;
  return `<aside class="panel jobs-brief">
    <div class="panel-header"><h2>Job search</h2>
      <a class="text-link" href="#jobs">Open jobs ${icon('arrow-up-right')}</a></div>
    <div class="goal-block">${targets(home.jobs.counts,home.jobs.targets)}
      <a class="line invite-link" href="#jobs"><span>Interviews by ${dateLabel(campaign.interviewBy).slice(0,6)}</span>
        <strong>${campaign.invited.length} / ${campaign.minimum}–${campaign.stretch}</strong></a>
    </div>
    ${next ? `<a class="next-job" href="#jobs/${next.id}">
      <span class="meta">Next action</span>
      <span class="line"><strong>${esc(next.company)}</strong>${icon('caret-right')}</span>
      <span class="muted">${esc(next.label)}</span></a>` : '<a class="next-job" href="#jobs">Review pipeline</a>'}
    </aside>`;
}

function dayPicker() {
  return `<div class="duration" role="group" aria-label="Study session length">${[15,45].map(value =>
    `<button data-minutes="${value}" aria-pressed="${home.day.minutes === value}">${value} min</button>`).join('')}</div>`;
}

function reviewQueue() {
  if (!home.due.length) return '';
  return `<section class="panel review-panel">
    <div class="panel-header"><h2>Ready for review</h2><span class="counter">${home.due.length}</span></div>
    ${home.due.map(item => `<a class="review-link" href="#review/${item.lesson}/${item.step}">${icon('arrows-clockwise')}
      <span class="grow">${esc(item.title)} · Question ${item.step + 1}</span> ${icon('caret-right')}</a>`).join('')}
  </section>`;
}

function voyage() {
  const active = currentPhase();
  const [name, title, description] = planets[active];
  const phase = home.phases[active];
  const total = home.daily.length + home.upcoming.length;
  const current = home.current;
  const reached = home.dayComplete && current;
  const startText = current?.started || home.daily.length || home.day.seconds ? 'Resume day ' : 'Start day ';
  const action = reached ? `<button id="new-day" class="primary large">${icon('rocket-launch')} Start day ${home.day.day + 1}</button>` :
    current ? `<a href="#lesson/${current.id}" class="primary large">${icon('play')} ${startText}${home.day.day}</a>` :
      `<a href="#hangar" class="primary large">${icon('trophy')} View rewards</a>`;
  main.innerHTML = `<section class="hero">
    <div class="sky phase-${active}"></div>
    <div class="hero-content">
      <div class="location-line">${icon('navigation-arrow')} Phase ${active} <span>/</span> ${name}</div>
      <h1>${current ? title : 'Voyage complete'}</h1>
      <p>${current ? description : 'All 11 planets cleared. Revisit any lesson or continue with interview practice.'}</p>
      <div class="hero-actions">${action}${current ? dayPicker() : ''}</div>
    </div>
    <a class="ship-link" href="#hangar" aria-label="Customize your ship">${ship()}</a>
    <a class="ship-tag" href="#hangar">${icon('rocket')} My ship ${icon('caret-right')}</a>
    ${planetRoute()}
  </section>
  <div class="home-grid">
    <div class="home-left">
      ${reviewQueue()}
      <section class="panel missions">
        <div class="panel-header">
          <h2>Today’s missions</h2>
          <span class="progress-text">${home.daily.length} of ${total} complete</span>
        </div>
        ${home.daily.map(row => missionRow(row, current, true)).join('')}
        ${home.upcoming.map(row => missionRow(row, current)).join('')}
        <div class="mission-foot">
          <a href="#phase/${active}" class="text-link">All phase missions ${icon('arrow-right')}</a>
          ${home.day.seconds || home.daily.length ? '<button id="end-day" class="subtle">Finish day</button>' :
            `<span class="meta">${range(phase.first,phase.last)}</span>`}
        </div>
      </section>
    </div>
    ${briefing()}
  </div>`;
  main.querySelector('#open-map').onclick = phaseMap;
  for (const button of main.querySelectorAll('[data-minutes]')) {
    button.onclick = async () => {
      await study('minutes', {day: home.day.day, minutes: Number(button.dataset.minutes)});
      await render(false);
    };
  }
  const end = async () => {
    await study('end-day', {day:home.day.day});
    dialog.close();
    await render(false);
  };
  const next = main.querySelector('#new-day');
  if (next) next.onclick = async () => {
    await study('end-day', {day:home.day.day});
    location.hash = '#lesson/' + current.id;
  };
  const finish = main.querySelector('#end-day');
  if (finish) finish.onclick = () => {
    modal(`Finish day ${home.day.day}?`, `<p>${home.daily.length} missions cleared. Your next session picks up at the current lesson.</p>
      <button class="primary" id="finish-day">Finish day</button>`).querySelector('#finish-day').onclick = end;
  };
}

async function phaseView(number, version) {
  const phase = home.phases[number];
  if (!phase) throw new Error('Choose a planet from the map.');
  const {lessons} = await api('lessons?phase=' + number);
  if (version !== routeVersion) return;
  const [name, title, description] = planets[number];
  main.innerHTML = `<a class="back" href="#voyage">${icon('arrow-left')} Voyage</a>
    <div class="phase-title">${planet(number)}<div class="grow"><div class="meta">Phase ${number} · ${name}</div>
      <h1>${title}</h1><p>${description}</p></div><button id="phase-map">${icon('map-trifold')} Phase map</button></div>
    <div class="phase-progress">${meter(phase.cleared, phase.total, 'Cleared lessons')} <span>${phase.cleared} / ${fmt(phase.total)} cleared</span></div>
    <div class="toolbar"><label class="search">${icon('magnifying-glass')}<input type="search" id="lesson-search" placeholder="Find a mission" aria-label="Search phase missions"></label>
      <select id="mission-filter" aria-label="Mission status"><option>All missions</option><option>To clear</option><option>Cleared</option></select>
      <a href="#read/${phase.first}" class="button">${icon('book-open')} Original pages</a></div>
    <div class="panel" id="phase-lessons"></div><div class="pager"></div>`;
  let offset = Math.max(0, Math.floor(lessons.findIndex(row => row.id === home.current?.id) / 25) * 25);
  const search = main.querySelector('#lesson-search');
  const status = main.querySelector('#mission-filter');
  const draw = () => {
    const query = search.value.toLocaleLowerCase().trim();
    const filtered = lessons.filter(row => (row.title.toLowerCase().includes(query) || String(row.first) === query)
      && (!status.selectedIndex || Boolean(row.cleared) === (status.selectedIndex === 2)));
    main.querySelector('#phase-lessons').innerHTML = filtered.slice(offset,offset+25).map(row =>
      missionRow(row, home.current, !!row.cleared)).join('') || '<p class="empty">No matching missions.</p>';
    main.querySelector('.pager').innerHTML = filtered.length > 25 ?
      `<button id="prior" ${offset ? '' : 'disabled'}>Previous</button>
      <span>${offset + 1}–${Math.min(offset + 25, filtered.length)} of ${fmt(filtered.length)}</span>
      <button id="more" ${offset + 25 >= filtered.length ? 'disabled' : ''}>Next</button>` : '';
    for (const button of main.querySelectorAll('.pager button')) button.onclick = () => {
      offset += button.id === 'prior' ? -25 : 25;
      draw();
      main.querySelector('.toolbar').scrollIntoView();
    };
  };
  search.oninput = status.onchange = () => {offset=0; draw();};
  main.querySelector('#phase-map').onclick = phaseMap;
  draw();
}

function hangar() {
  const cleared = home.totals.cleared;
  main.innerHTML = `<a href="#voyage" class="back">${icon('arrow-left')} Voyage</a>
    <div class="page-head"><div><h1>Ship hangar</h1><p>Level ${Math.floor(home.totals.xp / 250) + 1} · ${fmt(home.totals.xp)} XP · ${cleared} missions cleared</p></div></div>
    <div class="hangar">
      <div class="ship-bay"><div class="sky"></div>${ship()}
        <div class="ship-caption"><h2>Pathfinder</h2><p>${home.parts.filter(row => row.equipped).map(row=>row.name).join(' / ')}</p></div>
      </div>
      <div class="panel loadout">
        ${['drive','hull','shield'].map(slot => `<section><h3>${slot === 'drive' ? 'Engine' : slot === 'hull' ? 'Hull finish' : 'Shield'}</h3>
          ${home.parts.filter(part=>part.slot===slot).map(part => `<button data-part="${part.id}" aria-pressed="${part.equipped}"
            ${part.required>cleared || (part.equipped && slot!=='shield') ? 'disabled' : ''}>
            <span>${part.name}</span>${part.required>cleared ? `<span>${icon('lock-simple')} ${part.required} clears</span>` :
              part.equipped ? (slot==='shield'?'Remove':icon('check')) : 'Equip'}</button>`).join('')}</section>`).join('')}
      </div>
    </div>
    <h2 class="subhead">Planet trophies</h2>
    <div class="trophies">${home.phases.map(phase => `<a href="${phase.cleared===phase.total?'#lesson/boss-'+phase.phase:'#phase/'+phase.phase}" class="trophy ${phase.cleared===phase.total?'earned':''}">
      ${planet(phase.phase)} <span><strong>${esc(phase.boss)}</strong><span class="meta">${phase.cleared===phase.total ? 'Earned' : 'Phase '+phase.phase}</span></span>
      ${icon(phase.cleared===phase.total?'trophy':'lock-simple')}</a>`).join('')}</div>
    ${home.sessions.length ? `<h2 class="subhead">Study history</h2>
      <div class="panel sessions">${home.sessions.map(day=>`<div class="unit">
        <span class="grow"><strong>Day ${day.day}</strong><span class="meta">${dateLabel(day.ended)} · ${Math.floor(day.seconds/60)} of ${day.minutes} min</span></span>
        <span class="muted">${day.cleared} cleared</span><span class="xp">+${day.xp} XP</span></div>`).join('')}</div>` : ''}`;
  for (const button of main.querySelectorAll('[data-part]')) button.onclick = async () => {
    const part = await study('equip', {part: Number(button.dataset.part), remove: button.getAttribute('aria-pressed') === 'true'});
    await render(false);
    toast(part.part + ' updated.');
  };
}

async function render(scroll = true) {
  const hash = location.hash.slice(1);
  if (hash === 'main') return main.focus();
  const version = ++routeVersion;
  if (dialog.open) dialog.close();
  await closeStudy();
  home = await api('home');
  if (version !== routeVersion) return;
  const guide=!!home.edition;
  const [route, id, step] = (!guide && !/^(jobs|applications)(\/|$)/.test(hash)?'jobs/openings':hash).split('/');
  document.querySelector('.brand').href=guide?'#voyage':'#jobs/openings';
  document.querySelector('nav').hidden=!guide;
  document.querySelector('#player').hidden=!guide;
  if (guide) player();
  const warning = document.querySelector('#warning');
  warning.textContent = migrationWarning || home.warning;
  warning.hidden = !warning.textContent;
  if (home.warning && !migrationWarning) {
    const setup=document.createElement('button');
    setup.className='text-link';
    setup.textContent='Settings';
    setup.onclick=settings;
    warning.append(' ',setup);
  }
  const selected = ['jobs','applications'].includes(route) ? 'jobs' : ['library','read'].includes(route) ? 'library' : 'voyage';
  for (const link of document.querySelectorAll('nav a')) {
    if (link.hash === '#' + selected) link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  }
  document.body.classList.toggle('studying', ['read','review','lesson'].includes(route));
  document.title = 'Orbit · ' + ({jobs:'Jobs', library:'Library', voyage:'Voyage'})[selected];
  const visible = () => version === routeVersion;
  if (selected === 'jobs') await jobs(id, visible);
  else if (route === 'library') await library(home, visible);
  else if (['read','review','lesson'].includes(route)) await openStudy(route,id,step,home,visible);
  else if (route === 'phase') await phaseView(Number(id), version);
  else if (route === 'hangar') hangar();
  else voyage();
  if (visible() && !document.body.classList.contains('studying')) window.dispatchEvent(new Event('orbit-page'));
  if (scroll && visible()) {
    window.scrollTo(0,0);
    main.focus({preventScroll:true});
  }
}

async function start() {
  try {
    const saved = localStorage.getItem('career-dashboard-v1');
    if (saved && localStorage.getItem('orbit-imported-v1') !== 'yes') {
      await api('migrate', JSON.parse(saved));
      localStorage.setItem('orbit-imported-v1', 'yes');
    }
  } catch {
    migrationWarning = 'Your earlier browser data needs attention. The original copy is still in this browser.';
  }
  await render();
}

function showFailure(error) {
  main.innerHTML = `<section class="panel empty"><h2>Couldn’t open this view</h2><p>${esc(error.message)}</p>
    <button id="reload-view">Try again</button> <a href="#voyage">Back to voyage</a></section>`;
  main.querySelector('#reload-view').onclick = () => render().catch(showFailure);
}

window.addEventListener('unhandledrejection', event => { toast(event.reason?.message || 'Reopen the view to continue.'); });
document.querySelector('#settings').onclick=settings;
window.addEventListener('orbit-settings', () => {
  if (!document.body.classList.contains('studying')) render(false).catch(showFailure);
});
window.addEventListener('hashchange', () => render().catch(showFailure));
window.addEventListener('orbit-progress', event => {home = event.detail; player();});
start().catch(showFailure);
