export const main = document.querySelector('#main');
export const dialog = document.querySelector('#dialog');

export const planets = [
  ['Earth', 'Launch sequence', 'Map your AI curriculum, set up a lab and learn to read a research paper.'],
  ['Ares', 'Mathematical foundations', 'Derive gradients, build a classifier and test for leakage.'],
  ['Lyra', 'Deep learning', 'Train a network and follow a signal through its layers.'],
  ['Nix', 'Language models', 'Build a transformer and explore data, attention and scaling.'],
  ['Vulcan', 'GPU systems', 'Measure memory, parallelism and the cost of inference.'],
  ['Juno', 'Reinforcement learning', 'Train an agent and compare ways to learn from preferences.'],
  ['Tethys', 'AI engineering', 'Build retrieval, tool use and production monitoring into a working service.'],
  ['Umbra', 'Evaluation and safety', 'Measure uncertainty, test model judges and interpret activations.'],
  ['Gaia', 'Multimodal models', 'Connect images, language, speech and generative flows.'],
  ['Selene', 'Mathematical references', 'Explore information theory, optimization, probability and language.'],
  ['Zenith', 'Interview challenges', 'Work through coding rounds, system designs and portfolio projects.']
];

export function escapeText(value) {
  return String(value ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#39;');
}

export function external(url, label, className = 'text-link') {
  if (!/^https?:\/\//i.test(url)) return escapeText(label);
  return `<a class="${className}" target="_blank" rel="noopener noreferrer" href="${escapeText(url)}">${escapeText(label)} ${icon('arrow-up-right')}</a>`;
}

export function icon(name) {
  return `<i aria-hidden="true" class="ph ph-${name}"></i>`;
}

export function planet(index) {
  const horizontal = (index % 4) * 100 / 3;
  const vertical = Math.floor(index / 4) * 50;
  return `<span class="planet" aria-hidden="true" style="background-position:${horizontal}% ${vertical}%"></span>`;
}

export function fmt(value) {
  return Number(value).toLocaleString('en-US');
}

export function range(first, last) {
  return first === last ? `p. ${fmt(first)}` : `pp. ${fmt(first)}–${fmt(last)}`;
}

export function dateLabel(day) {
  if (!day) return 'Date unavailable';
  return new Date(day.slice(0, 10) + 'T12:00:00Z').toLocaleDateString('en-GB', {
    day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Asia/Kolkata'
  });
}

export function meter(value, max, label) {
  return `<progress aria-label="${escapeText(label)}" value="${Math.min(value, max)}" max="${max}"></progress>`;
}

export async function api(path, data, options = {}) {
  const config = data === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data)
  };
  const response = await fetch('/api/' + path, { ...config, ...options });
  const result = await response.json().catch(() => null);
  if (!response.ok || !result) throw new Error(result?.error || 'The local app could not load this request. Try again.');
  return result;
}

export function study(action, data = {}, options) {
  return api('study', { action, ...data }, options);
}

let toastTimer;
export function toast(message) {
  document.querySelector('#toast').hidden = true;
  const output = dialog.open ? dialog.querySelector('.modal-status') : document.querySelector('#toast');
  output.textContent = message;
  output.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { output.hidden = true; }, 3800);
}

export function errorMessage(error, element) {
  if (element) {
    element.textContent = error.message;
    element.hidden = false;
    element.scrollIntoView({ block: 'nearest' });
  } else {
    toast(error.message);
  }
}

export function modal(title, body, className = '') {
  dialog.className = className;
  dialog.innerHTML = `<div class="modal-header">
    <h2 id="dialog-title">${escapeText(title)}</h2>
    <button type="button" class="icon-btn" aria-label="Close" data-close>${icon('x')}</button>
    </div><div role="status" class="modal-status" hidden></div><div class="modal-body">${body}</div>`;
  dialog.querySelector('[data-close]').onclick = () => dialog.close();
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
  return dialog;
}

export function missionIcon(kind) {
  const style = {
    Orientation: 'compass', Python: 'terminal-window', Lab: 'flask',
    Paper: 'file-text', Book: 'book-open', Boss: 'trophy', Interview: 'microphone',
    Capstone: 'rocket-launch', Design: 'flow-arrow'
  };
  return icon(style[kind] || 'brain');
}

export function missionRow(lesson, current, cleared = false) {
  const active = current?.id === lesson.id && !cleared;
  const href = active || cleared ? '#lesson/' + lesson.id : '#read/' + lesson.first;
  const action = cleared ? 'check-circle' : active ? 'play-circle' : 'lock-simple';
  const status = cleared ? 'Cleared' : active ? 'Current mission' : 'Preview pages';
  const artwork = lesson.id === 'atlas' ? icon('books') : missionIcon(lesson.kind);
  const time = lesson.planned && lesson.planned < lesson.minutes ?
    `${lesson.planned} min today · ${lesson.minutes} min total` : `${lesson.minutes} min`;
  return `<a class="mission ${active ? 'current' : ''} ${cleared ? 'cleared' : ''}" href="${href}" title="${status}">
    <span class="mission-mark type-${lesson.kind} ${lesson.id === 'atlas' ? 'atlas' : ''}">${artwork}</span>
    <span class="grow"><strong>${escapeText(lesson.title)}</strong>
    <span class="meta">${lesson.kind} <span>·</span> ${range(lesson.first, lesson.last)} <span>·</span> ${time}</span></span>
    <span class="xp">${cleared ? '' : '+'}${lesson.xp} XP</span>
    <span class="row-action" aria-label="${status}">${icon(action)}</span>
  </a>`;
}

export function targets(counts, goals) {
  return [['Applications', counts.applications, goals.applications], ['Cold emails', counts.cold, goals.cold]].map(([label, value, goal]) =>
    `<div class="target"><div class="line"><span>${label}</span>
      <span>${goal && value >= goal ? icon('check-circle') : ''}<b>${value}</b> / ${goal}</span></div>
      ${goal?meter(value, goal, label):''}</div>`).join('');
}

export function bindForm(form, callback) {
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const error = form.querySelector('[role=alert]');
    if (error) error.hidden = true;
    const submit = event.submitter;
    if (submit) submit.disabled = true;
    try {
      await callback(Object.fromEntries(new FormData(form)), form);
    } catch (failure) {
      errorMessage(failure, error);
    } finally {
      if (submit) submit.disabled = false;
    }
  });
}
