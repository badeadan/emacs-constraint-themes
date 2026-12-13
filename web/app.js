import { solveTheme, randomizedControls, sanitizeControls, DEFAULT_CONTROLS } from './generator.js';
import { CONTROL_HELP, SLIDERS, BG_PRESETS, PREVIEW_HTML, HUE_GRADIENT } from './data.js';

const $ = (id) => document.getElementById(id);
const HISTORY_KEY = 'constraint-theme-tuner-history';
const HISTORY_LIMIT = 20;
const PREVIEW_VARS = ['bg', 'bg_active', 'bg_alt', 'bg_hl', 'fg', 'fg_muted', 'fg_subtle', 'keyword', 'string',
  'function', 'type', 'constant', 'number', 'error', 'warning', 'success', 'modeline_bg', 'modeline_fg',
  'modeline_inactive_bg', 'modeline_inactive_fg'];
const SWATCH_ORDER = ['bg', 'bg_active', 'bg_hl', 'fg', 'fg_muted', 'keyword', 'string', 'function', 'type',
  'constant', 'number', 'error', 'warning', 'success', 'modeline_bg'];

let controls = loadFromHash() || sanitizeControls(DEFAULT_CONTROLS);
let result = solveTheme(controls);
let history = loadHistory();

// ------------------------------------------------------------ persistence

function loadFromHash() {
  const params = new URLSearchParams(location.hash.slice(1));
  if (![...params.keys()].length) return null;
  const raw = Object.fromEntries(params);
  if (raw.bg) raw.bg = '#' + raw.bg.replace(/^#/, '');
  return sanitizeControls(raw);
}

function writeHash() {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(controls)) params.set(k, k === 'bg' ? v.slice(1) : String(v));
  history_replace('#' + params.toString());
}
const history_replace = (hash) => window.history.replaceState(null, '', hash);

function loadHistory() {
  try { return JSON.parse(localStorage.getItem(HISTORY_KEY)) || []; } catch { return []; }
}
function saveHistory() {
  try { localStorage.setItem(HISTORY_KEY, JSON.stringify(history)); } catch { /* storage may be blocked */ }
}
function remember(c) {
  const key = JSON.stringify(c);
  history = [c, ...history.filter((e) => JSON.stringify(e) !== key)].slice(0, HISTORY_LIMIT);
  saveHistory();
}

// ------------------------------------------------------------------ build

const escapeHtml = (s) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const hueColor = (h) => `oklch(0.62 0.18 ${h})`;

function buildStatic() {
  $('sliders').innerHTML = SLIDERS.map(([key, label, lo, hi]) => {
    const hue = key === 'accent_hue';
    return `<label class="slider" data-help="${escapeHtml(CONTROL_HELP[key])}">
      <div class="slider-head"><span class="lbl">${label}</span><span class="value">${hue ? '<i class="hue-dot" id="hue-dot"></i>' : ''}<output id="out-${key}"></output></span></div>
      <input type="range" min="${lo}" max="${hi}" id="in-${key}"${hue ? ' class="hue"' : ''}>
    </label>`;
  }).join('');
  $('presets').innerHTML = BG_PRESETS.map(([name, value]) =>
    `<button type="button" class="preset" data-bg="${value}" data-help="${name} ${value}" style="background:${value}" aria-label="${name}"></button>`).join('');
  $('preview').innerHTML = PREVIEW_HTML;
  for (const el of document.querySelectorAll('[data-help-key]')) el.dataset.help = CONTROL_HELP[el.dataset.helpKey];

  for (const [key] of SLIDERS) {
    $('in-' + key).addEventListener('input', (e) => update({ [key]: Number(e.target.value) }));
  }
  $('seed').addEventListener('change', (e) => update({ seed: Number(e.target.value) }));
  $('bg-picker').addEventListener('input', (e) => update({ bg: e.target.value }));
  $('bg-text').addEventListener('input', (e) => {
    const v = e.target.value.startsWith('#') ? e.target.value : '#' + e.target.value;
    if (/^#[0-9a-fA-F]{6}$/.test(v)) update({ bg: v }, { keepText: true });
  });
  $('presets').addEventListener('click', (e) => { if (e.target.dataset.bg) update({ bg: e.target.dataset.bg }); });
  $('randomize').addEventListener('click', () => {
    remember(controls);
    controls = randomizedControls(controls);
    render('Randomized. The previous theme is in the history.');
  });
  $('pin').addEventListener('click', () => { remember(controls); renderHistory(); setMessage('Added to the history.'); });
  $('reset').addEventListener('click', () => { controls = sanitizeControls(DEFAULT_CONTROLS); render('Back to the default settings.'); });
  $('download').addEventListener('click', download);
  $('copy').addEventListener('click', () => copy(result.elisp, 'Copied the theme source.'));
  $('share').addEventListener('click', () => copy(location.href, 'Copied a link to these settings.'));
  $('history').addEventListener('click', (e) => {
    const btn = e.target.closest('[data-index]');
    if (!btn) return;
    controls = sanitizeControls(history[Number(btn.dataset.index)]);
    render('Restored from history.');
  });
  setupTooltip();
}

function update(change, { keepText = false } = {}) {
  controls = sanitizeControls({ ...controls, ...change });
  render(null, { keepText });
}

function setMessage(text) { $('message').textContent = text; }

function render(message, { keepText = false } = {}) {
  result = solveTheme(controls);
  const h = result.hexes;
  $('theme-vars').textContent = ':root {' + PREVIEW_VARS.map((k) => `--${k.replaceAll('_', '-')}: ${h[k]};`).join('') + '}';
  $('theme-name').textContent = result.name;
  $('file-name').textContent = `${result.name}-theme.el`;
  $('load-form').textContent = `(load-theme '${result.name} t)`;
  for (const [key] of SLIDERS) {
    $('in-' + key).value = controls[key];
    $('out-' + key).textContent = controls[key];
  }
  $('hue-dot').style.background = hueColor(controls.accent_hue);
  $('seed').value = controls.seed;
  $('bg-picker').value = controls.bg;
  $('bg-out').textContent = controls.bg;
  if (!keepText) $('bg-text').value = controls.bg;
  $('notes').innerHTML = result.notes.map((n) => `<div class="note">${escapeHtml(n)}</div>`).join('');
  $('swatches').innerHTML = swatches();
  $('elisp').value = result.elisp;
  if (message !== null) setMessage(message || `${result.mode} theme · ${result.name}`);
  renderHistory();
  writeHash();
}

function swatches() {
  const byRole = {};
  for (const c of result.report) (byRole[c.role] ||= []).push(c);
  return SWATCH_ORDER.map((name) => {
    const badges = (byRole[name] || []).map((c) => {
      const ok = c.ratio >= c.target;
      return `<small class="${ok ? 'pass' : 'fail'}">${c.ratio.toFixed(1)}:1 vs ${escapeHtml(c.against)} (${ok ? 'ok' : 'needs ' + c.target.toFixed(1)})</small>`;
    }).join('');
    return `<div class="swatch"><div class="chip" style="background:${result.hexes[name]}"></div>
      <div><strong>${name}</strong><code>${result.hexes[name]}</code>${badges}</div></div>`;
  }).join('');
}

function renderHistory() {
  if (!history.length) { $('history').innerHTML = ''; return; }
  $('history').innerHTML = '<h2 class="hhead">History</h2>' + history.map((c, i) => {
    const r = solveTheme(c);
    const chips = ['bg', 'fg', 'keyword', 'string', 'function', 'type']
      .map((k) => `<span class="hchip" style="background:${r.hexes[k]}"></span>`).join('');
    return `<div class="hist-row"><button class="hbtn" data-index="${i}">${chips}<span>${escapeHtml(r.name)}</span></button></div>`;
  }).join('');
}

// ---------------------------------------------------------------- actions

function download() {
  const blob = new Blob([result.elisp], { type: 'text/plain;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `${result.name}-theme.el`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  setMessage(`Downloaded ${result.name}-theme.el`);
}

async function copy(text, message) {
  try { await navigator.clipboard.writeText(text); setMessage(message); }
  catch { setMessage('Copy failed: the browser blocked clipboard access.'); }
}

function setupTooltip() {
  const tip = $('tip');
  const panel = document.querySelector('.panel');
  for (const el of document.querySelectorAll('[data-help]')) {
    el.addEventListener('mouseenter', () => {
      tip.textContent = el.dataset.help;
      tip.style.display = 'block';
      const box = el.getBoundingClientRect();
      const wide = window.innerWidth > 900;
      const left = wide ? panel.getBoundingClientRect().right + 12 : Math.max(8, box.left);
      const top = wide ? Math.min(box.top, window.innerHeight - tip.offsetHeight - 8) : box.bottom + 6;
      tip.style.left = left + 'px';
      tip.style.top = Math.max(8, top) + 'px';
    });
    el.addEventListener('mouseleave', () => { tip.style.display = 'none'; });
  }
}

window.addEventListener('hashchange', () => {
  const fromHash = loadFromHash();
  if (fromHash && JSON.stringify(fromHash) !== JSON.stringify(controls)) { controls = fromHash; render('Loaded settings from the link.'); }
});

buildStatic();
document.head.insertAdjacentHTML('beforeend',
  `<style>input.hue { background: ${HUE_GRADIENT}; }</style>`);
render('Ready.');
