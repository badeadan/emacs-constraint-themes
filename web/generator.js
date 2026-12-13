// Port of the generator in constraint_theme.py. The same controls and the
// same seed give the same palette, theme text, notes and name; parity_check_js.py
// verifies that against the Python implementation.

import { FACES } from './faces.js';

export const DEFAULT_CONTROLS = {
  accent_hue: 285, hue_spread: 35, colorfulness: 45, depth: 50, chrome: 36,
  comment_dimness: 50, seed: 1, bg: '#f1f3f4',
};

const COOL_ANCHOR = 250;
const HUE_SPAN_PER_SPREAD = 1.4;
const FG_CONTRAST_TARGET = 10.25;
const DEPTH_BAND_WIDTH = 26.0;
const MIN_ADJACENT_DELTA_E = 6.0;

const SYNTAX_ROLES = ['keyword', 'string', 'function', 'type', 'constant', 'number'];
const DIAGNOSTIC_ROLES = ['error', 'warning', 'success'];
const ROLE_LAYOUT = {
  keyword: [0.0, 0.0, 1.3], function: [-0.5, 5.0, 1.15], type: [-0.2, -4.0, 0.8],
  string: [1.0, 2.0, 0.95], constant: [0.4, -6.0, 0.9], number: [0.4, 6.0, 0.85],
};
const DIAGNOSTIC_LAYOUT = { error: [25, 0.0, 15.0], warning: [80, 6.0, 12.0], success: [145, -4.0, 11.0] };
const ADJACENT_PAIRS = [['keyword', 'function'], ['string', 'constant'], ['type', 'function'], ['number', 'constant']];
const HUE_NAMES = [[20, 'red'], [55, 'orange'], [90, 'amber'], [125, 'lime'], [150, 'green'], [185, 'teal'],
  [215, 'cyan'], [245, 'azure'], [265, 'blue'], [290, 'indigo'], [315, 'violet'], [345, 'magenta']];
// Words for the background part of a theme name. A background with OKLCH chroma
// below BG_NEUTRAL_CHROMA is named by its lightness; one with chroma of at least
// BG_COLORED_CHROMA by its hue; in between, by a word for a tinted dark or light
// background.
const BG_NEUTRAL_CHROMA = 0.5;
const BG_COLORED_CHROMA = 8.0;
// [upper lightness bound, word] for neutral backgrounds; the last bound is open.
const BG_NEUTRAL_WORDS = [[10, 'black'], [40, 'charcoal'], [75, 'gray'], [97, 'silver'], [101, 'white']];
const BG_DARK_WORDS = {
  red: 'wine',
  orange: 'cocoa',
  amber: 'olive',
  lime: 'moss',
  green: 'forest',
  teal: 'pine',
  cyan: 'lagoon',
  azure: 'denim',
  blue: 'navy',
  indigo: 'midnight',
  violet: 'grape',
  magenta: 'plum',
};
const BG_LIGHT_WORDS = {
  red: 'rose',
  orange: 'peach',
  amber: 'cream',
  lime: 'sage',
  green: 'mint',
  teal: 'aqua',
  cyan: 'ice',
  azure: 'mist',
  blue: 'periwinkle',
  indigo: 'lavender',
  violet: 'lilac',
  magenta: 'blush',
};
const LET_VARS = ['bg', 'bg_active', 'bg_alt', 'bg_hl', 'fg', 'fg_muted', 'fg_subtle', 'keyword', 'string',
  'function', 'type', 'constant', 'number', 'error', 'warning', 'success', 'modeline_bg', 'modeline_fg',
  'modeline_inactive_bg', 'modeline_inactive_fg'];

// ---------------------------------------------------------------- helpers

const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x));
const mod = (a, n) => ((a % n) + n) % n;
const wrapHue = (h) => mod(h, 360);
const circularDelta = (a, b) => mod(b - a + 180, 360) - 180;

// Python's round(): halves go to the even neighbour.
function pyRound(x) {
  const r = Math.round(x);
  return Math.abs(x % 1) === 0.5 && r % 2 !== 0 ? r - 1 : r;
}

// Python's format(x, 'g').
const fmtG = (x) => String(Number(x.toPrecision(6)));

// ------------------------------------------------- Python-compatible random

class PyRandom {
  constructor(seed) {
    this.mt = new Uint32Array(624);
    this.index = 624;
    const key = [];
    let n = Math.abs(seed);
    if (n === 0) key.push(0);
    while (n > 0) { key.push(n % 4294967296); n = Math.floor(n / 4294967296); }
    this.initByArray(key);
  }

  initByArray(key) {
    const mt = this.mt;
    mt[0] = 19650218;
    for (let i = 1; i < 624; i++) {
      const prev = mt[i - 1] ^ (mt[i - 1] >>> 30);
      mt[i] = (Math.imul(1812433253, prev) + i) >>> 0;
    }
    let i = 1, j = 0;
    for (let k = Math.max(624, key.length); k > 0; k--) {
      const prev = mt[i - 1] ^ (mt[i - 1] >>> 30);
      mt[i] = ((mt[i] ^ Math.imul(prev, 1664525)) + key[j] + j) >>> 0;
      i++; j++;
      if (i >= 624) { mt[0] = mt[623]; i = 1; }
      if (j >= key.length) j = 0;
    }
    for (let k = 623; k > 0; k--) {
      const prev = mt[i - 1] ^ (mt[i - 1] >>> 30);
      mt[i] = ((mt[i] ^ Math.imul(prev, 1566083941)) - i) >>> 0;
      i++;
      if (i >= 624) { mt[0] = mt[623]; i = 1; }
    }
    mt[0] = 0x80000000;
  }

  u32() {
    const mt = this.mt;
    if (this.index >= 624) {
      for (let k = 0; k < 624; k++) {
        const y = (mt[k] & 0x80000000) | (mt[(k + 1) % 624] & 0x7fffffff);
        mt[k] = mt[(k + 397) % 624] ^ (y >>> 1) ^ ((y & 1) ? 0x9908b0df : 0);
      }
      this.index = 0;
    }
    let y = mt[this.index++];
    y ^= y >>> 11;
    y ^= (y << 7) & 0x9d2c5680;
    y ^= (y << 15) & 0xefc60000;
    y ^= y >>> 18;
    return y >>> 0;
  }

  random() {
    const a = this.u32() >>> 5, b = this.u32() >>> 6;
    return (a * 67108864 + b) / 9007199254740992;
  }

  uniform(lo, hi) { return lo + (hi - lo) * this.random(); }

  randint(lo, hi) {
    const n = hi - lo + 1;
    const k = 32 - Math.clz32(n);
    let r = this.u32() >>> (32 - k);
    while (r >= n) r = this.u32() >>> (32 - k);
    return lo + r;
  }
}

// ------------------------------------------------------------ colour maths

const XYZ_TO_LMS = [[0.8189330101, 0.3618667424, -0.1288597137],
  [0.0329845436, 0.9293118715, 0.0361456387], [0.0482003018, 0.2643662691, 0.633851707]];
const LMS_TO_XYZ = [[1.2270138511035211, -0.5577999806518222, 0.2812561489664678],
  [-0.0405801784232806, 1.11225686961683, -0.07167667866560119],
  [-0.0763812845057069, -0.4214819784180126, 1.5861632204407947]];
const LMS_TO_LAB = [[0.2104542553, 0.793617785, -0.0040720468],
  [1.9779984951, -2.428592205, 0.4505937099], [0.0259040371, 0.7827717662, -0.808675766]];
const LAB_TO_LMS = [[0.9999999984505196, 0.3963377921737678, 0.21580375806075877],
  [1.0000000088817607, -0.10556134232365633, -0.0638541747717059],
  [1.0000000546724108, -0.08948418209496577, -1.2914855378640917]];
const XYZ_TO_RGB = [[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.204, 1.057]];
const RGB_TO_XYZ = [[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]];

const mat = (m, v) => m.map((r) => r[0] * v[0] + r[1] * v[1] + r[2] * v[2]);
const spow = (x, p) => (x > 0 ? Math.pow(x, p) : x < 0 ? -Math.pow(-x, p) : 0);
const encode = (v) => (v <= 0.0031308 ? v * 12.92 : 1.055 * spow(v, 1 / 2.4) - 0.055);
const decode = (v) => (v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4));
const hexBytes = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const toHex = (rgb) => '#' + rgb.map((v) => pyRound(clamp(v, 0, 1) * 255).toString(16).padStart(2, '0')).join('');

export function oklchToHex(L, C, H) {
  let l = L / 100, c = C / 100, rgb = null;
  const hr = (H * Math.PI) / 180;
  for (let i = 0; i < 48; i++) {
    const lab = [l, c * Math.cos(hr), c * Math.sin(hr)];
    const lms = mat(LAB_TO_LMS, lab).map((x) => x * x * x);
    rgb = mat(XYZ_TO_RGB, mat(LMS_TO_XYZ, lms)).map(encode);
    if (rgb.every((x) => x >= 0 && x <= 1)) return toHex(rgb);
    c *= 0.9;
  }
  return toHex(rgb);
}

function oklabOf(hex) {
  const rgb = hexBytes(hex).map((x) => decode(x / 255));
  const lms = mat(XYZ_TO_LMS, mat(RGB_TO_XYZ, rgb)).map((x) => spow(x, 1 / 3));
  return mat(LMS_TO_LAB, lms).map((x) => x * 100);
}

export function hexToOklch(hex) {
  const [L, a, b] = oklabOf(hex);
  return { L, C: Math.hypot(a, b), H: mod((Math.atan2(b, a) * 180) / Math.PI, 360) };
}

const luminance = (hex) => {
  const [r, g, b] = hexBytes(hex).map((x) => decode(x / 255));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

export function wcagRatio(a, b) {
  const la = luminance(a), lb = luminance(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

function deltaE(a, b) {
  const x = oklabOf(a), y = oklabOf(b);
  return Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2]);
}

// ----------------------------------------------------------- contrast plan

function neutralLightnessForRatio(bg, ratio, dark) {
  const far = dark ? 100.0 : 0.0;
  const passes = (l) => wcagRatio(oklchToHex(l, 0, 0), bg) >= ratio;
  if (!passes(far)) return null;
  let fails = hexToOklch(bg).L, passing = far;
  for (let i = 0; i < 24; i++) {
    const mid = (fails + passing) / 2;
    if (passes(mid)) passing = mid; else fails = mid;
  }
  return passing;
}

function contrastPlan(bg, fgTarget = 12.0) {
  const white = wcagRatio(bg, '#ffffff'), black = wcagRatio(bg, '#000000');
  const dark = white >= black;
  const far = dark ? 100.0 : 0.0;
  const best = Math.max(white, black);
  const notes = [];

  let fgRatio = best, fgL = far;
  for (const ratio of [fgTarget, ...[7.0, 6.0, 4.5, 3.0].filter((r) => r < fgTarget)]) {
    const l = neutralLightnessForRatio(bg, ratio, dark);
    if (l !== null) { fgRatio = ratio; fgL = l; break; }
  }
  if (fgRatio < 7.0) {
    notes.push(`This background allows at most about ${fmtG(fgRatio)}:1 for body text, below the usual 7:1.`);
  }

  let syntaxRatio = 3.0, syntaxL = null;
  for (const ratio of [4.5, 3.0]) {
    const l = neutralLightnessForRatio(bg, ratio, dark);
    if (l !== null && (dark ? l <= 84 : l >= 34)) { syntaxRatio = ratio; syntaxL = l; break; }
  }
  if (syntaxL === null) {
    notes.push('Mid-tone background: only very dark (or very light) syntax colors reach 3:1, so they will look nearly neutral.');
    syntaxL = dark ? 84.0 : 34.0;
  } else if (syntaxRatio < 4.5) {
    notes.push('Mid-tone background: syntax and diagnostic colors are held to 3:1 instead of 4.5:1.');
  }
  let band = dark
    ? [syntaxL + 2, Math.min(syntaxL + DEPTH_BAND_WIDTH, 96.0)]
    : [Math.max(syntaxL - DEPTH_BAND_WIDTH, 5.0), syntaxL - 2];
  band = [Math.min(...band), Math.max(...band)];
  return { dark, fgRatio, fgL, syntaxRatio, band, notes };
}

function buildChecks(plan) {
  const fgRatio = Math.min(7.0, plan.fgRatio), syntaxRatio = plan.syntaxRatio;
  const solved = [
    ['fg', 'bg', fgRatio], ['fg', 'bg_active', Math.min(4.5, fgRatio)],
    ['modeline_fg', 'modeline_bg', Math.min(4.5, fgRatio)],
    ...[...SYNTAX_ROLES, ...DIAGNOSTIC_ROLES].map((r) => [r, 'bg', syntaxRatio]),
  ];
  const derived = [
    ['fg_muted', 'bg', Math.min(4.5, syntaxRatio)],
    ['fg_subtle', 'bg', Math.min(3.0, syntaxRatio)],
    ['modeline_inactive_fg', 'modeline_inactive_bg', Math.min(3.0, syntaxRatio)],
  ];
  return [solved, derived];
}

const hexesOf = (palette) => Object.fromEntries(
  Object.entries(palette).map(([name, v]) => [name, oklchToHex(v.L, v.C, v.H)]));

function fixContrast(palette, hexes, checks, dark) {
  const step = dark ? 1.0 : -1.0;
  for (const [role, against, target] of checks) {
    for (let i = 0; i < 100; i++) {
      if (wcagRatio(hexes[role], hexes[against]) >= target) break;
      const newL = clamp(palette[role].L + step, 0, 100);
      if (newL === palette[role].L) break;
      palette[role].L = newL;
      hexes[role] = oklchToHex(palette[role].L, palette[role].C, palette[role].H);
    }
  }
}

// ------------------------------------------------------------------ layout

export function sanitizeControls(data) {
  const out = {};
  for (const [key, def] of Object.entries(DEFAULT_CONTROLS)) {
    const raw = data[key] ?? def;
    if (key === 'bg') { out[key] = /^#[0-9a-fA-F]{6}$/.test(String(raw)) ? String(raw).toLowerCase() : def; continue; }
    let val = Math.trunc(Number(raw));
    if (!Number.isFinite(val)) val = def;
    if (key === 'accent_hue') out[key] = clamp(val, 0, 359);
    else if (key === 'seed') out[key] = clamp(val, 0, 10000000);
    else out[key] = clamp(val, 0, 100);
  }
  return out;
}

export function randomizedControls(controls) {
  const c = { ...controls };
  const rnd = new PyRandom(c.seed);
  c.accent_hue = mod(pyRound(c.accent_hue + rnd.uniform(-40, 40)), 360);
  c.hue_spread = pyRound(clamp(c.hue_spread + rnd.uniform(-25, 25), 0, 100));
  c.depth = pyRound(clamp(c.depth + rnd.uniform(-15, 15), 0, 100));
  c.seed = rnd.randint(1, 10000000);
  return c;
}

function syntaxLayout(controls, rnd) {
  const span = 30 + controls.hue_spread * HUE_SPAN_PER_SPREAD;
  const baseChroma = 3 + controls.colorfulness * 0.10;
  const weights = {};
  for (const [r, [, , w]] of Object.entries(ROLE_LAYOUT)) weights[r] = w;
  const meanWeight = Object.values(weights).reduce((a, b) => a + b, 0) / Object.keys(weights).length;
  const roles = {};
  for (const [role, [fraction, dLightness]] of Object.entries(ROLE_LAYOUT)) {
    const hue = controls.accent_hue + fraction * span;
    roles[role] = {
      H: wrapHue(hue + rnd.uniform(-10, 10)),
      dL: dLightness + rnd.uniform(-2.5, 2.5),
      C: baseChroma * weights[role] / meanWeight * rnd.uniform(0.9, 1.1),
    };
  }
  return roles;
}

function hueName(h) {
  return HUE_NAMES.reduce((best, e) => (Math.abs(circularDelta(h, e[0])) < Math.abs(circularDelta(h, best[0])) ? e : best))[1];
}

function backgroundWord(bg, mode) {
  const hue = hueName(bg.H);
  if (bg.C >= BG_COLORED_CHROMA) return hue;
  if (bg.C < BG_NEUTRAL_CHROMA) return BG_NEUTRAL_WORDS.find(([bound]) => bg.L < bound)[1];
  return (mode === 'dark' ? BG_DARK_WORDS : BG_LIGHT_WORDS)[hue];
}

export function themeName(controls, mode) {
  const bg = hexToOklch(controls.bg);
  const background = backgroundWord(bg, mode);
  const hue = hueName(controls.accent_hue);
  const traits = [
    ['prismatic', controls.hue_spread >= 70], ['vivid', controls.colorfulness >= 70],
    ['muted', controls.colorfulness <= 20], ['mono', controls.hue_spread <= 12],
    ['deep', controls.depth >= 75], ['soft', controls.depth <= 25], ['tinted', controls.chrome >= 70],
  ];
  const hit = traits.find(([, ok]) => ok);
  return ['constraint', background, hue, ...(hit ? [hit[0]] : [])].join('-');
}

export function solveTheme(inputControls) {
  const controls = sanitizeControls(inputControls);
  const bgHex = controls.bg;
  const bg = hexToOklch(bgHex);
  const plan = contrastPlan(bgHex, FG_CONTRAST_TARGET);
  const dark = plan.dark;
  const mode = dark ? 'dark' : 'light';
  const name = themeName(controls, mode);
  let sign = dark ? 1 : -1;
  if (plan.fgRatio < 9.0) sign = -sign;
  const rnd = new PyRandom(controls.seed);

  const coloredBg = bg.C >= 1.5, hueClash = bg.C >= 6;
  const surfaceHue = coloredBg ? bg.H : COOL_ANCHOR - 15;
  const chrome = controls.chrome / 100.0;
  const surfaceStep = 3 + 0.11 * controls.chrome;
  const surfaceExtra = 0.05 * controls.chrome;
  const [bandLo, bandHi] = plan.band;
  const depth = controls.depth;
  const depthOffset = depth <= 50 ? 0.5 + 0.13 * depth : 7.0 + 0.3 * (depth - 50);
  const bandMid = dark ? bandLo + depthOffset : bandHi - depthOffset;

  const offBgHue = (hue) => {
    if (!hueClash) return hue;
    const delta = circularDelta(bg.H, hue);
    if (Math.abs(delta) >= 40) return hue;
    return wrapHue(bg.H + (delta >= 0 ? 40 : -40));
  };

  const fgL = clamp(plan.fgL + (dark ? 3 : -3), 0, 100);
  const neutralC = coloredBg ? clamp(bg.C * 0.4, 1.0, 3.0) : 1.0;
  const syntax = {};
  for (const [role, spec] of Object.entries(syntaxLayout(controls, rnd))) {
    syntax[role] = { L: clamp(bandMid + spec.dL, bandLo, bandHi), C: spec.C, H: offBgHue(spec.H) };
  }
  for (const [role, [hue, dLightness, chroma]] of Object.entries(DIAGNOSTIC_LAYOUT)) {
    syntax[role] = { L: clamp(bandMid + dLightness, bandLo, bandHi), C: chroma, H: offBgHue(hue) };
  }
  const chromeHue = wrapHue(surfaceHue + circularDelta(surfaceHue, syntax.keyword.H) * 0.6 * chrome * chrome);
  const palette = {
    bg: { ...bg },
    fg: { L: fgL, C: neutralC, H: surfaceHue },
    bg_active: { L: clamp(bg.L + sign * surfaceStep, 0, 100), C: (coloredBg ? bg.C : 1.5) + surfaceExtra, H: chromeHue },
    modeline_bg: { L: clamp(bg.L + sign * surfaceStep * 12 / 7, 0, 100), C: (coloredBg ? bg.C * 1.1 : 2.0) + surfaceExtra, H: chromeHue },
    modeline_fg: { L: fgL, C: neutralC, H: surfaceHue },
    ...syntax,
  };

  const [solvedChecks, derivedChecks] = buildChecks(plan);
  let hexes = hexesOf(palette);
  hexes.bg = bgHex;
  fixContrast(palette, hexes, solvedChecks, dark);

  palette.bg_alt = { L: clamp(palette.bg.L + sign * 2.5, 0, 100), C: clamp(palette.bg.C + 1.0, 0, 40), H: surfaceHue };
  palette.bg_hl = {
    L: (palette.bg.L + palette.bg_active.L) / 2,
    C: (palette.bg.C + palette.bg_active.C) / 2,
    H: palette.bg_active.H,
  };
  const dim = controls.comment_dimness;
  palette.fg_muted = { L: clamp(palette.fg.L + (dark ? -1 : 1) * (8 + 0.24 * dim), 0, 100), C: neutralC + 1.0, H: palette.fg.H };
  palette.fg_subtle = { L: clamp(palette.fg.L + (dark ? -1 : 1) * (12 + 0.36 * dim), 0, 100), C: neutralC + 0.5, H: palette.fg.H };
  palette.modeline_inactive_bg = { L: clamp(palette.modeline_bg.L - sign * 5, 0, 100), C: palette.modeline_bg.C * 0.6, H: palette.modeline_bg.H };
  palette.modeline_inactive_fg = { L: clamp(palette.modeline_fg.L + (dark ? -18 : 18), 0, 100), C: neutralC + 1.0, H: palette.modeline_fg.H };

  hexes = hexesOf(palette);
  hexes.bg = bgHex;
  fixContrast(palette, hexes, derivedChecks, dark);

  const notes = [...plan.notes];
  for (const [first, second] of ADJACENT_PAIRS) {
    const distance = deltaE(hexes[first], hexes[second]);
    if (distance < MIN_ADJACENT_DELTA_E) {
      notes.push(`${first} and ${second} are hard to tell apart (difference ${distance.toFixed(1)}, want ` +
        `${fmtG(MIN_ADJACENT_DELTA_E)} or more). Raise Hue spread or Colorfulness.`);
    }
  }
  const report = [...solvedChecks, ...derivedChecks].map(([role, against, target]) =>
    ({ role, against, target, ratio: wcagRatio(hexes[role], hexes[against]) }));
  return { hexes, elisp: renderElisp(hexes, name), report, notes, mode, name, controls };
}

// ------------------------------------------------------------- theme text

const elispName = (key) => (key === 'function' ? 'function-name' : key.replaceAll('_', '-'));

function renderFace(face, attrs) {
  const parts = attrs.map(([attr, value]) =>
    `:${attr} ${value.role ? ',' + elispName(value.role) : value.text}`);
  return `   \`(${face} ((,class (${parts.join(' ')}))))`;
}

export function renderElisp(hexes, name) {
  const bindings = LET_VARS.map((k) => `(${elispName(k)} "${hexes[k]}")`).join('\n      ');
  const faces = FACES.map(([face, attrs]) => renderFace(face, attrs)).join('\n');
  return `;;; ${name}-theme.el --- Generated constraint theme -*- lexical-binding: t; -*-\n\n` +
    `(deftheme ${name}\n  "Generated Emacs theme with WCAG-checked contrast.")\n\n` +
    `(let ((class '((class color) (min-colors 89)))\n      ${bindings})\n` +
    `  (custom-theme-set-faces\n   '${name}\n${faces}))\n\n` +
    `(provide-theme '${name})\n;;; ${name}-theme.el ends here\n`;
}
