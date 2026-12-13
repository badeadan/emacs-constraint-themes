#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["colour-science"]
# ///

from __future__ import annotations

import html
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from colour.models import Oklch_to_Oklab, Oklab_to_XYZ, XYZ_to_Oklab, XYZ_to_sRGB, sRGB_to_XYZ

HOST = "127.0.0.1"
PORT = int(os.getenv("THEME_UI_PORT", "8123"))
OUTPUT_OVERRIDE = os.getenv("THEME_UI_OUTPUT")

DEFAULT_CONTROLS = {
    'accent_hue': 285,
    'hue_spread': 35,
    'colorfulness': 45,
    'depth': 50,
    'chrome': 36,
    'comment_dimness': 50,
    'seed': 1,
    'bg': '#f1f3f4',
}

BG_PRESETS = [
    ('White', '#ffffff'), ('Paper', '#f6f1e7'), ('Ice', '#e8eef5'), ('Mint', '#e6f2ea'),
    ('Black', '#000000'), ('Charcoal', '#1c1c1c'), ('Navy', '#14213d'),
    ('Forest', '#12261c'), ('Plum', '#2a1a33'), ('Teal', '#0f2b2e'),
]
HISTORY_LIMIT = 20

CONTROL_HELP = {
    'bg': 'The exact background color. Light or dark mode, text contrast and every surface color are derived from it.',
    'accent_hue': 'Hue of the keyword color, in degrees. Every other syntax hue is placed relative to it.',
    'hue_spread': 'How far apart the syntax hue families sit: about 45 degrees of total range at 0 (nearly one family) to about 255 degrees at 100 (a rainbow).',
    'colorfulness': 'Overall chroma of the syntax colors, 3 to 13 on average (the highest-chroma role reaches about 18 at 100). Applied to all roles together.',
    'depth': 'How far the syntax colors sit from the background in lightness. Low: soft, close to the minimum contrast (4.5:1). High: strong, much brighter on dark themes and much darker on light ones.',
    'chrome': 'How visible the interface surfaces are: the selection, highlighted line and mode-line. Low: flat and nearly neutral. High: clearly stepped from the background and tinted with the keyword color. It does not change the background you picked.',
    'comment_dimness': 'How far comments, line numbers and other secondary text fade from the main text. Low: nearly as strong as the text. High: as dim as the 4.5:1 contrast check allows.',
    'seed': 'Fixes the small variations (a few degrees of hue, a little lightness and chroma) so the same seed and settings always give the same theme. Randomize picks a new seed and explores nearby settings.',
}

SLIDERS = [
    ('accent_hue', 'Accent hue', 0, 359),
    ('hue_spread', 'Hue spread', 0, 100),
    ('colorfulness', 'Colorfulness', 0, 100),
    ('depth', 'Depth', 0, 100),
    ('chrome', 'Chrome', 0, 100),
    ('comment_dimness', 'Comment dimness', 0, 100),
]

STATE = {
    'controls': dict(DEFAULT_CONTROLS),
    'hexes': None,
    'elisp': '',
    'message': 'Ready.',
    'accepted_path': None,
    'report': [],
    'history': [],
    'notes': [],
    'mode': 'light',
    'name': 'constraint-silver-indigo',
}

SERVER = None
SHUTDOWN_TIMER = None


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def wrap_hue(h):
    return h % 360


def gamut_map_oklch_to_hex(t):
    l = t['L'] / 100.0
    c = t['C'] / 100.0
    h = t['H']
    rgb = None
    for _ in range(48):
        lab = Oklch_to_Oklab([l, c, h])
        xyz = Oklab_to_XYZ(lab)
        rgb = XYZ_to_sRGB(xyz)
        if all(0.0 <= float(x) <= 1.0 for x in rgb):
            return '#{:02x}{:02x}{:02x}'.format(*(round(float(v) * 255) for v in rgb))
        c *= 0.90
    rgb = [clamp(float(x), 0.0, 1.0) for x in rgb]
    return '#{:02x}{:02x}{:02x}'.format(*(round(v * 255) for v in rgb))


def default_output(theme_name):
    return OUTPUT_OVERRIDE or f'{theme_name}-theme.el'


def _linear(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def wcag_ratio(hex_a, hex_b):
    la, lb = relative_luminance(hex_a), relative_luminance(hex_b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def hex_to_oklch(hex_color):
    rgb = [int(hex_color[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    lightness, a, b = (float(v) for v in XYZ_to_Oklab(sRGB_to_XYZ(rgb)))
    return {'L': lightness * 100.0, 'C': math.hypot(a, b) * 100.0,
            'H': math.degrees(math.atan2(b, a)) % 360}


def neutral_lightness_for_ratio(bg_hex, ratio, dark):
    """Lightness of the gray that just reaches `ratio` against bg_hex, or
    None when even pure white (dark) or black (light) falls short."""
    far = 100.0 if dark else 0.0

    def passes(lightness):
        gray = gamut_map_oklch_to_hex({'L': lightness, 'C': 0, 'H': 0})
        return wcag_ratio(gray, bg_hex) >= ratio

    if not passes(far):
        return None
    fails, passing = hex_to_oklch(bg_hex)['L'], far
    for _ in range(24):
        mid = (fails + passing) / 2
        if passes(mid):
            passing = mid
        else:
            fails = mid
    return passing


def contrast_plan(bg_hex, fg_target=12.0):
    """Decide mode, contrast targets, and the lightness band for syntax
    roles from the background alone. Mid-tone backgrounds cannot reach the
    usual targets, so the plan relaxes them and says so."""
    dark = wcag_ratio(bg_hex, '#ffffff') >= wcag_ratio(bg_hex, '#000000')
    far = 100.0 if dark else 0.0
    best = max(wcag_ratio(bg_hex, '#ffffff'), wcag_ratio(bg_hex, '#000000'))
    notes = []

    fg_ratio, fg_l = best, far
    for ratio in [fg_target] + [r for r in (7.0, 6.0, 4.5, 3.0) if r < fg_target]:
        lightness = neutral_lightness_for_ratio(bg_hex, ratio, dark)
        if lightness is not None:
            fg_ratio, fg_l = ratio, lightness
            break
    if fg_ratio < 7.0:
        notes.append(f'This background allows at most about {fg_ratio:g}:1 for body text, below the usual 7:1.')

    syntax_ratio, syntax_l = 3.0, None
    for ratio in (4.5, 3.0):
        lightness = neutral_lightness_for_ratio(bg_hex, ratio, dark)
        headroom_ok = lightness is not None and (lightness <= 84 if dark else lightness >= 34)
        if headroom_ok:
            syntax_ratio, syntax_l = ratio, lightness
            break
    if syntax_l is None:
        notes.append('Mid-tone background: only very dark (or very light) syntax colors reach 3:1, so they will look nearly neutral.')
        syntax_l = 84.0 if dark else 34.0
    elif syntax_ratio < 4.5:
        notes.append('Mid-tone background: syntax and diagnostic colors are held to 3:1 instead of 4.5:1.')

    if dark:
        band = (syntax_l + 2, min(syntax_l + DEPTH_BAND_WIDTH, 96.0))
    else:
        band = (max(syntax_l - DEPTH_BAND_WIDTH, 5.0), syntax_l - 2)
    band = (min(band), max(band))
    return {'dark': dark, 'fg_ratio': fg_ratio, 'fg_l': fg_l, 'syntax_ratio': syntax_ratio,
            'band': band, 'notes': notes}


SYNTAX_ROLES = ['keyword', 'string', 'function', 'type', 'constant', 'number']
DIAGNOSTIC_ROLES = ('error', 'warning', 'success')


def build_checks(plan):
    """(role, background role, minimum WCAG 2 ratio). Order matters: a check
    may move its role's lightness, so roles other checks use come first."""
    fg_ratio, syntax_ratio = min(7.0, plan['fg_ratio']), plan['syntax_ratio']
    solved = (
        [('fg', 'bg', fg_ratio), ('fg', 'bg_active', min(4.5, fg_ratio)),
         ('modeline_fg', 'modeline_bg', min(4.5, fg_ratio))]
        + [(r, 'bg', syntax_ratio) for r in SYNTAX_ROLES + list(DIAGNOSTIC_ROLES)]
    )
    derived = [
        ('fg_muted', 'bg', min(4.5, syntax_ratio)),
        ('fg_subtle', 'bg', min(3.0, syntax_ratio)),
        ('modeline_inactive_fg', 'modeline_inactive_bg', min(3.0, syntax_ratio)),
    ]
    return solved, derived


def fix_contrast(palette, hexes, checks, dark):
    """Move each check's role lightness away from its background until the
    WCAG ratio is met, so the final hex values pass regardless of how
    loosely the solver's lightness band approximated contrast."""
    step = 1.0 if dark else -1.0
    for role, against, target in checks:
        for _ in range(100):
            if wcag_ratio(hexes[role], hexes[against]) >= target:
                break
            new_l = clamp(palette[role]['L'] + step, 0, 100)
            if new_l == palette[role]['L']:
                break
            palette[role]['L'] = new_l
            hexes[role] = gamut_map_oklch_to_hex(palette[role])


def contrast_report(hexes, checks):
    return [
        {'role': role, 'against': against, 'target': target,
         'ratio': wcag_ratio(hexes[role], hexes[against])}
        for role, against, target in checks
    ]


def sanitize_controls(data):
    controls = {}
    for key, default in DEFAULT_CONTROLS.items():
        raw = data.get(key, default)
        if key == 'bg':
            controls[key] = str(raw).lower() if re.fullmatch(r'#[0-9a-fA-F]{6}', str(raw)) else default
            continue
        try:
            val = int(raw)
        except Exception:
            val = default
        if key == 'accent_hue':
            controls[key] = clamp(val, 0, 359)
        elif key == 'seed':
            controls[key] = clamp(val, 0, 10_000_000)
        else:
            controls[key] = clamp(val, 0, 100)
    return controls


# role: (hue offset as a fraction of the hue spread, lightness offset from the
# band middle, relative chroma). Keyword has the highest chroma, type the lowest.
ROLE_LAYOUT = {
    'keyword': (0.0, 0.0, 1.3),
    'function': (-0.5, 5.0, 1.15),
    'type': (-0.2, -4.0, 0.8),
    'string': (1.0, 2.0, 0.95),
    'constant': (0.4, -6.0, 0.9),
    'number': (0.4, 6.0, 0.85),
}
# role: (fixed hue, lightness offset, chroma). Diagnostics keep their own hues
# and a fixed chroma so they stay recognizable on any theme.
DIAGNOSTIC_LAYOUT = {
    'error': (25, 0.0, 15.0),
    'warning': (80, 6.0, 12.0),
    'success': (145, -4.0, 11.0),
}
# Roles that sit next to each other in code and must stay distinguishable.
ADJACENT_PAIRS = [('keyword', 'function'), ('string', 'constant'), ('type', 'function'), ('number', 'constant')]
MIN_ADJACENT_DELTA_E = 6.0
COOL_ANCHOR = 250
HUE_SPAN_PER_SPREAD = 1.4
FG_CONTRAST_TARGET = 10.25
# Lightness room, beyond the contrast floor, that the Depth control can use.
DEPTH_BAND_WIDTH = 26.0


def circular_delta(a, b):
    """Signed angle from a to b, in (-180, 180]."""
    return (b - a + 180) % 360 - 180


def oklab_of(hex_color):
    rgb = [int(hex_color[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    return [float(v) * 100.0 for v in XYZ_to_Oklab(sRGB_to_XYZ(rgb))]


def delta_e_ok(hex_a, hex_b):
    return math.dist(oklab_of(hex_a), oklab_of(hex_b))


def randomized_controls(controls):
    """Explore nearby: new seed, small moves in the three controls that change
    the character of the palette. Everything else stays where the user set it."""
    c = dict(controls)
    rnd = random.Random(c['seed'])
    c['accent_hue'] = int(round(c['accent_hue'] + rnd.uniform(-40, 40))) % 360
    c['hue_spread'] = int(round(clamp(c['hue_spread'] + rnd.uniform(-25, 25), 0, 100)))
    c['depth'] = int(round(clamp(c['depth'] + rnd.uniform(-15, 15), 0, 100)))
    c['seed'] = rnd.randint(1, 10_000_000)
    return c


def syntax_layout(controls, rnd):
    """Hue, lightness offset and chroma for each syntax role, from the controls."""
    span = 30 + controls['hue_spread'] * HUE_SPAN_PER_SPREAD
    base_chroma = 3 + controls['colorfulness'] * 0.10

    weights = {r: w for r, (_, _, w) in ROLE_LAYOUT.items()}
    mean_weight = sum(weights.values()) / len(weights)
    roles = {}
    for role, (fraction, d_lightness, _) in ROLE_LAYOUT.items():
        hue = controls['accent_hue'] + fraction * span
        roles[role] = {
            'H': wrap_hue(hue + rnd.uniform(-10, 10)),
            'dL': d_lightness + rnd.uniform(-2.5, 2.5),
            'C': base_chroma * weights[role] / mean_weight * rnd.uniform(0.9, 1.1),
        }
    return roles


HUE_NAMES = [(20, 'red'), (55, 'orange'), (90, 'amber'), (125, 'lime'), (150, 'green'), (185, 'teal'),
             (215, 'cyan'), (245, 'azure'), (265, 'blue'), (290, 'indigo'), (315, 'violet'), (345, 'magenta')]
# Words for the background part of a theme name. A background with OKLCH chroma
# below BG_NEUTRAL_CHROMA is named by its lightness; one with chroma of at least
# BG_COLORED_CHROMA by its hue; in between, by a word for a tinted dark or light
# background.
BG_NEUTRAL_CHROMA = 0.5
BG_COLORED_CHROMA = 8.0
# (upper lightness bound, word) for neutral backgrounds; the last bound is open.
BG_NEUTRAL_WORDS = [(10, 'black'), (40, 'charcoal'), (75, 'gray'), (97, 'silver'), (101, 'white')]
BG_DARK_WORDS = {
    'red': 'wine',
    'orange': 'cocoa',
    'amber': 'olive',
    'lime': 'moss',
    'green': 'forest',
    'teal': 'pine',
    'cyan': 'lagoon',
    'azure': 'denim',
    'blue': 'navy',
    'indigo': 'midnight',
    'violet': 'grape',
    'magenta': 'plum',
}
BG_LIGHT_WORDS = {
    'red': 'rose',
    'orange': 'peach',
    'amber': 'cream',
    'lime': 'sage',
    'green': 'mint',
    'teal': 'aqua',
    'cyan': 'ice',
    'azure': 'mist',
    'blue': 'periwinkle',
    'indigo': 'lavender',
    'violet': 'lilac',
    'magenta': 'blush',
}


def hue_name(hue):
    return min(HUE_NAMES, key=lambda entry: abs(circular_delta(hue, entry[0])))[1]


def background_word(bg, mode):
    hue = hue_name(bg['H'])
    if bg['C'] >= BG_COLORED_CHROMA:
        return hue
    if bg['C'] < BG_NEUTRAL_CHROMA:
        return next(word for bound, word in BG_NEUTRAL_WORDS if bg['L'] < bound)
    return (BG_DARK_WORDS if mode == 'dark' else BG_LIGHT_WORDS)[hue]


def theme_name(controls, mode):
    """Deterministic name from the controls, e.g. constraint-navy-green-prismatic.
    The parts are a word for the background, the accent hue name, and the first
    control far from neutral, left out when none is."""
    bg = hex_to_oklch(controls['bg'])
    background = background_word(bg, mode)
    hue = hue_name(controls['accent_hue'])
    traits = [
        ('prismatic', controls['hue_spread'] >= 70), ('vivid', controls['colorfulness'] >= 70),
        ('muted', controls['colorfulness'] <= 20), ('mono', controls['hue_spread'] <= 12),
        ('deep', controls['depth'] >= 75), ('soft', controls['depth'] <= 25),
        ('tinted', controls['chrome'] >= 70),
    ]
    adjective = next((word for word, hit in traits if hit), None)
    return '-'.join(['constraint', background, hue] + ([adjective] if adjective else []))


def solve_theme(controls):
    bg_hex = controls['bg']
    bg = hex_to_oklch(bg_hex)
    plan = contrast_plan(bg_hex, fg_target=FG_CONTRAST_TARGET)
    dark = plan['dark']
    mode = 'dark' if dark else 'light'
    name = theme_name(controls, mode)
    # Direction from bg toward its raised surfaces. Conventional: lighter on
    # dark themes, darker on light ones. When body text cannot reach its
    # target, the surfaces move away from the text so they do not eat contrast.
    sign = 1 if dark else -1
    if plan['fg_ratio'] < 9.0:
        sign = -sign
    rnd = random.Random(controls['seed'])

    # A colored background has a hue of its own; a near-neutral one gets a
    # cool tint on its surfaces.
    colored_bg = bg['C'] >= 1.5
    hue_clash = bg['C'] >= 6
    surface_hue = bg['H'] if colored_bg else COOL_ANCHOR - 15
    # Chrome: how far the selection and mode-line step away from the
    # background, how much color they carry, and how far their hue moves from
    # the background's toward the keyword's.
    chrome = controls['chrome'] / 100.0
    surface_step = 3 + 0.11 * controls['chrome']
    surface_extra = 0.05 * controls['chrome']
    band_lo, band_hi = plan['band']
    # Depth: where in the allowed lightness band the syntax colors sit. The
    # near edge is the one closest to the minimum contrast with the background.
    # Offset from the near edge: 0.5 at depth 0, 7 at the default 50, 22 at 100.
    depth = controls['depth']
    depth_offset = 0.5 + 0.13 * depth if depth <= 50 else 7.0 + 0.3 * (depth - 50)
    band_mid = (band_lo + depth_offset) if dark else (band_hi - depth_offset)

    def off_bg_hue(hue):
        # Roles whose hue matches a strongly colored background blend into it.
        if not hue_clash:
            return hue
        delta = circular_delta(bg['H'], hue)
        if abs(delta) >= 40:
            return hue
        return wrap_hue(bg['H'] + (40 if delta >= 0 else -40))

    fg_l = clamp(plan['fg_l'] + (3 if dark else -3), 0, 100)
    neutral_c = clamp(bg['C'] * 0.4, 1.0, 3.0) if colored_bg else 1.0
    syntax = {}
    for role, spec in syntax_layout(controls, rnd).items():
        syntax[role] = {'L': clamp(band_mid + spec['dL'], band_lo, band_hi),
                        'C': spec['C'], 'H': off_bg_hue(spec['H'])}
    for role, (hue, d_lightness, chroma) in DIAGNOSTIC_LAYOUT.items():
        syntax[role] = {'L': clamp(band_mid + d_lightness, band_lo, band_hi),
                        'C': chroma, 'H': off_bg_hue(hue)}
    chrome_hue = wrap_hue(surface_hue + circular_delta(surface_hue, syntax['keyword']['H']) * 0.6 * chrome * chrome)
    palette = {
        'bg': dict(bg),
        'fg': {'L': fg_l, 'C': neutral_c, 'H': surface_hue},
        'bg_active': {'L': clamp(bg['L'] + sign * surface_step, 0, 100),
                      'C': (bg['C'] if colored_bg else 1.5) + surface_extra, 'H': chrome_hue},
        'modeline_bg': {'L': clamp(bg['L'] + sign * surface_step * 12 / 7, 0, 100),
                        'C': (bg['C'] * 1.1 if colored_bg else 2.0) + surface_extra, 'H': chrome_hue},
        'modeline_fg': {'L': fg_l, 'C': neutral_c, 'H': surface_hue},
    }
    palette.update(syntax)

    solved_checks, derived_checks = build_checks(plan)
    hexes = {name: gamut_map_oklch_to_hex(vals) for name, vals in palette.items()}
    hexes['bg'] = bg_hex
    fix_contrast(palette, hexes, solved_checks, dark)

    palette['bg_alt'] = {
        'L': clamp(palette['bg']['L'] + sign * 2.5, 0, 100),
        'C': clamp(palette['bg']['C'] + 1.0, 0, 40),
        'H': surface_hue,
    }
    palette['bg_hl'] = {
        'L': (palette['bg']['L'] + palette['bg_active']['L']) / 2,
        'C': (palette['bg']['C'] + palette['bg_active']['C']) / 2,
        'H': palette['bg_active']['H'],
    }
    palette['fg_muted'] = {
        'L': clamp(palette['fg']['L'] + (-1 if dark else 1) * (8 + 0.24 * controls['comment_dimness']), 0, 100),
        'C': neutral_c + 1.0,
        'H': palette['fg']['H'],
    }
    palette['fg_subtle'] = {
        'L': clamp(palette['fg']['L'] + (-1 if dark else 1) * (12 + 0.36 * controls['comment_dimness']), 0, 100),
        'C': neutral_c + 0.5,
        'H': palette['fg']['H'],
    }
    palette['modeline_inactive_bg'] = {
        'L': clamp(palette['modeline_bg']['L'] - sign * 5, 0, 100),
        'C': palette['modeline_bg']['C'] * 0.6,
        'H': palette['modeline_bg']['H'],
    }
    palette['modeline_inactive_fg'] = {
        'L': clamp(palette['modeline_fg']['L'] + (-18 if dark else 18), 0, 100),
        'C': neutral_c + 1.0,
        'H': palette['modeline_fg']['H'],
    }

    hexes = {name: gamut_map_oklch_to_hex(vals) for name, vals in palette.items()}
    hexes['bg'] = bg_hex
    fix_contrast(palette, hexes, derived_checks, dark)

    notes = list(plan['notes'])
    for first, second in ADJACENT_PAIRS:
        distance = delta_e_ok(hexes[first], hexes[second])
        if distance < MIN_ADJACENT_DELTA_E:
            notes.append(f'{first} and {second} are hard to tell apart (difference {distance:.1f}, want '
                         f'{MIN_ADJACENT_DELTA_E:g} or more). Raise Hue spread or Colorfulness.')
    return {
        'hexes': hexes,
        'elisp': render_elisp(hexes, name),
        'report': contrast_report(hexes, solved_checks + derived_checks),
        'notes': notes,
        'mode': mode,
        'name': name,
    }


# Palette keys that become `let` bindings in the generated theme.
LET_VARS = [
    'bg', 'bg_active', 'bg_alt', 'bg_hl', 'fg', 'fg_muted', 'fg_subtle',
    'keyword', 'string', 'function', 'type', 'constant', 'number',
    'error', 'warning', 'success',
    'modeline_bg', 'modeline_fg', 'modeline_inactive_bg', 'modeline_inactive_fg',
]


def elisp_name(key):
    return 'function-name' if key == 'function' else key.replace('_', '-')


# Face table: (face, {attribute: value}). A value starting with '$' names a
# palette key; any other value is emitted as written.
FACES = [
    # Core UI
    ('default', {'background': '$bg', 'foreground': '$fg'}),
    ('cursor', {'background': '$fg'}),
    ('fringe', {'background': '$bg', 'foreground': '$fg_muted'}),
    ('region', {'background': '$bg_active', 'extend': 't'}),
    ('secondary-selection', {'background': '$bg_hl', 'extend': 't'}),
    ('highlight', {'background': '$bg_hl'}),
    ('hl-line', {'background': '$bg_hl', 'extend': 't'}),
    ('minibuffer-prompt', {'foreground': '$keyword', 'weight': 'bold'}),
    ('mode-line', {'background': '$modeline_bg', 'foreground': '$modeline_fg', 'box': 'nil'}),
    ('mode-line-inactive', {'background': '$modeline_inactive_bg', 'foreground': '$modeline_inactive_fg', 'box': 'nil'}),
    ('mode-line-emphasis', {'foreground': '$keyword', 'weight': 'bold'}),
    ('mode-line-buffer-id', {'weight': 'bold'}),
    ('header-line', {'background': '$bg_alt', 'foreground': '$fg'}),
    ('vertical-border', {'foreground': '$bg_alt'}),
    ('window-divider', {'foreground': '$bg_alt'}),
    ('link', {'foreground': '$function', 'underline': 't'}),
    ('link-visited', {'foreground': '$type', 'underline': 't'}),
    ('button', {'foreground': '$function', 'underline': 't'}),
    ('shadow', {'foreground': '$fg_subtle'}),
    ('match', {'background': '$bg_active', 'foreground': '$fg', 'weight': 'bold'}),
    ('show-paren-match', {'background': '$bg_active', 'foreground': '$keyword', 'weight': 'bold'}),
    ('show-paren-mismatch', {'background': '$error', 'foreground': '$bg'}),
    ('escape-glyph', {'foreground': '$constant'}),
    ('trailing-whitespace', {'background': '$error'}),
    ('tooltip', {'background': '$bg_alt', 'foreground': '$fg'}),
    ('success', {'foreground': '$success', 'weight': 'semibold'}),
    ('warning', {'foreground': '$warning', 'weight': 'semibold'}),
    ('error', {'foreground': '$error', 'weight': 'semibold'}),
    ('next-error', {'background': '$bg_active'}),
    ('isearch', {'background': '$warning', 'foreground': '$bg', 'weight': 'bold'}),
    ('isearch-fail', {'background': '$error', 'foreground': '$bg'}),
    ('lazy-highlight', {'background': '$bg_active', 'foreground': '$fg'}),
    ('line-number', {'background': '$bg', 'foreground': '$fg_subtle'}),
    ('line-number-current-line', {'background': '$bg_hl', 'foreground': '$fg'}),
    ('tab-bar', {'background': '$bg_alt', 'foreground': '$fg_muted'}),
    ('tab-bar-tab', {'background': '$bg', 'foreground': '$fg', 'weight': 'bold'}),
    ('tab-bar-tab-inactive', {'background': '$bg_alt', 'foreground': '$fg_muted'}),
    # Font lock
    ('font-lock-builtin-face', {'foreground': '$keyword'}),
    ('font-lock-comment-face', {'foreground': '$fg_muted', 'slant': 'italic'}),
    ('font-lock-comment-delimiter-face', {'foreground': '$fg_subtle'}),
    ('font-lock-constant-face', {'foreground': '$constant'}),
    ('font-lock-doc-face', {'foreground': '$fg_muted'}),
    ('font-lock-function-name-face', {'foreground': '$function', 'weight': 'semibold'}),
    ('font-lock-keyword-face', {'foreground': '$keyword', 'weight': 'semibold'}),
    ('font-lock-number-face', {'foreground': '$number'}),
    ('font-lock-preprocessor-face', {'foreground': '$keyword'}),
    ('font-lock-string-face', {'foreground': '$string'}),
    ('font-lock-type-face', {'foreground': '$type'}),
    ('font-lock-variable-name-face', {'foreground': '$fg'}),
    ('font-lock-warning-face', {'foreground': '$warning', 'weight': 'bold'}),
    # Completion and minibuffer UIs
    ('completions-common-part', {'foreground': '$function'}),
    ('completions-first-difference', {'foreground': '$keyword', 'weight': 'bold'}),
    ('vertico-current', {'background': '$bg_active', 'extend': 't'}),
    ('orderless-match-face-0', {'foreground': '$function', 'weight': 'bold'}),
    ('orderless-match-face-1', {'foreground': '$keyword', 'weight': 'bold'}),
    ('orderless-match-face-2', {'foreground': '$string', 'weight': 'bold'}),
    ('orderless-match-face-3', {'foreground': '$type', 'weight': 'bold'}),
    ('marginalia-documentation', {'foreground': '$fg_muted', 'slant': 'italic'}),
    ('corfu-default', {'background': '$bg_alt', 'foreground': '$fg'}),
    ('corfu-current', {'background': '$bg_active', 'foreground': '$fg'}),
    ('company-tooltip', {'background': '$bg_alt', 'foreground': '$fg'}),
    ('company-tooltip-selection', {'background': '$bg_active', 'foreground': '$fg'}),
    ('company-tooltip-common', {'foreground': '$function', 'weight': 'bold'}),
    # Dired
    ('dired-header', {'foreground': '$keyword', 'weight': 'bold'}),
    ('dired-directory', {'foreground': '$function', 'weight': 'bold'}),
    ('dired-symlink', {'foreground': '$constant'}),
    ('dired-marked', {'foreground': '$warning', 'weight': 'bold'}),
    ('dired-flagged', {'foreground': '$error', 'weight': 'bold'}),
    # Diff
    ('diff-added', {'foreground': '$success'}),
    ('diff-removed', {'foreground': '$error'}),
    ('diff-changed', {'foreground': '$warning'}),
    ('diff-header', {'background': '$bg_alt', 'foreground': '$fg'}),
    ('diff-file-header', {'background': '$bg_alt', 'foreground': '$fg', 'weight': 'bold'}),
    ('diff-hunk-header', {'background': '$bg_active', 'foreground': '$fg'}),
    # Org
    ('org-document-title', {'foreground': '$keyword', 'weight': 'bold'}),
    ('org-document-info', {'foreground': '$function'}),
    ('org-document-info-keyword', {'foreground': '$fg_subtle'}),
    ('org-level-1', {'foreground': '$keyword', 'weight': 'bold'}),
    ('org-level-2', {'foreground': '$function', 'weight': 'bold'}),
    ('org-level-3', {'foreground': '$type', 'weight': 'bold'}),
    ('org-level-4', {'foreground': '$string', 'weight': 'bold'}),
    ('org-level-5', {'foreground': '$constant', 'weight': 'bold'}),
    ('org-level-6', {'foreground': '$number', 'weight': 'bold'}),
    ('org-level-7', {'foreground': '$keyword'}),
    ('org-level-8', {'foreground': '$function'}),
    ('org-todo', {'foreground': '$error', 'weight': 'bold'}),
    ('org-done', {'foreground': '$success', 'weight': 'bold'}),
    ('org-headline-done', {'foreground': '$fg_muted'}),
    ('org-priority', {'foreground': '$warning'}),
    ('org-checkbox', {'foreground': '$warning', 'weight': 'bold'}),
    ('org-tag', {'foreground': '$fg_muted', 'weight': 'normal'}),
    ('org-date', {'foreground': '$function', 'underline': 't'}),
    ('org-link', {'foreground': '$function', 'underline': 't'}),
    ('org-code', {'foreground': '$constant'}),
    ('org-verbatim', {'foreground': '$string'}),
    ('org-formula', {'foreground': '$number'}),
    ('org-table', {'foreground': '$type'}),
    ('org-quote', {'foreground': '$fg_muted', 'slant': 'italic'}),
    ('org-block', {'background': '$bg_alt', 'foreground': '$fg', 'extend': 't'}),
    ('org-block-begin-line', {'background': '$bg_alt', 'foreground': '$fg_subtle', 'extend': 't'}),
    ('org-block-end-line', {'background': '$bg_alt', 'foreground': '$fg_subtle', 'extend': 't'}),
    ('org-meta-line', {'foreground': '$fg_subtle'}),
    ('org-drawer', {'foreground': '$fg_subtle'}),
    ('org-special-keyword', {'foreground': '$fg_subtle'}),
    ('org-property-value', {'foreground': '$fg_muted'}),
    ('org-agenda-date', {'foreground': '$function'}),
    ('org-agenda-date-today', {'foreground': '$keyword', 'weight': 'bold'}),
    ('org-agenda-structure', {'foreground': '$keyword', 'weight': 'bold'}),
    ('org-scheduled', {'foreground': '$fg'}),
    ('org-scheduled-today', {'foreground': '$success'}),
    ('org-upcoming-deadline', {'foreground': '$warning'}),
    ('org-warning', {'foreground': '$warning', 'weight': 'bold'}),
    # Magit
    ('magit-section-heading', {'foreground': '$keyword', 'weight': 'bold'}),
    ('magit-section-highlight', {'background': '$bg_hl', 'extend': 't'}),
    ('magit-section-heading-selection', {'foreground': '$warning'}),
    ('magit-branch-local', {'foreground': '$function'}),
    ('magit-branch-remote', {'foreground': '$string'}),
    ('magit-branch-current', {'foreground': '$function', 'weight': 'bold', 'box': 'nil'}),
    ('magit-tag', {'foreground': '$warning'}),
    ('magit-hash', {'foreground': '$fg_muted'}),
    ('magit-dimmed', {'foreground': '$fg_muted'}),
    ('magit-filename', {'foreground': '$fg'}),
    ('magit-log-author', {'foreground': '$string'}),
    ('magit-log-date', {'foreground': '$fg_muted'}),
    ('magit-diff-file-heading', {'foreground': '$fg', 'weight': 'bold'}),
    ('magit-diff-file-heading-highlight', {'background': '$bg_hl', 'foreground': '$fg', 'weight': 'bold', 'extend': 't'}),
    ('magit-diff-hunk-heading', {'background': '$bg_alt', 'foreground': '$fg_muted', 'extend': 't'}),
    ('magit-diff-hunk-heading-highlight', {'background': '$bg_active', 'foreground': '$fg', 'extend': 't'}),
    ('magit-diff-context', {'foreground': '$fg_muted', 'extend': 't'}),
    ('magit-diff-context-highlight', {'background': '$bg_hl', 'foreground': '$fg', 'extend': 't'}),
    ('magit-diff-added', {'foreground': '$success', 'extend': 't'}),
    ('magit-diff-added-highlight', {'background': '$bg_hl', 'foreground': '$success', 'extend': 't'}),
    ('magit-diff-removed', {'foreground': '$error', 'extend': 't'}),
    ('magit-diff-removed-highlight', {'background': '$bg_hl', 'foreground': '$error', 'extend': 't'}),
    ('magit-process-ok', {'foreground': '$success', 'weight': 'bold'}),
    ('magit-process-ng', {'foreground': '$error', 'weight': 'bold'}),
]


def render_face(face, attrs):
    parts = []
    for attr, value in attrs.items():
        if value.startswith('$'):
            value = ',' + elisp_name(value[1:])
        parts.append(f':{attr} {value}')
    return f"   `({face} (({{class}} ({' '.join(parts)}))))"


def render_elisp(hexes, name):
    theme_name = name
    bindings = '\n      '.join(f'({elisp_name(k)} "{hexes[k]}")' for k in LET_VARS)
    faces = '\n'.join(render_face(f, a).replace('{class}', ',class') for f, a in FACES)
    return (
        f';;; {theme_name}-theme.el --- Generated constraint theme -*- lexical-binding: t; -*-\n\n'
        f'(deftheme {theme_name}\n'
        '  "Generated Emacs theme with WCAG-checked contrast.")\n\n'
        "(let ((class '((class color) (min-colors 89)))\n"
        f'      {bindings})\n'
        '  (custom-theme-set-faces\n'
        f"   '{theme_name}\n"
        f'{faces}))\n\n'
        f"(provide-theme '{theme_name})\n"
        f';;; {theme_name}-theme.el ends here\n'
    )


def theme_css(hexes):
    return f"""
    :root {{
      --bg: {hexes['bg']};
      --bg-active: {hexes['bg_active']};
      --bg-alt: {hexes['bg_alt']};
      --bg-hl: {hexes['bg_hl']};
      --fg: {hexes['fg']};
      --fg-muted: {hexes['fg_muted']};
      --fg-subtle: {hexes['fg_subtle']};
      --keyword: {hexes['keyword']};
      --string: {hexes['string']};
      --function: {hexes['function']};
      --type: {hexes['type']};
      --constant: {hexes['constant']};
      --number: {hexes['number']};
      --error: {hexes['error']};
      --warning: {hexes['warning']};
      --success: {hexes['success']};
      --modeline-bg: {hexes['modeline_bg']};
      --modeline-fg: {hexes['modeline_fg']};
      --modeline-inactive-bg: {hexes['modeline_inactive_bg']};
      --modeline-inactive-fg: {hexes['modeline_inactive_fg']};
    }}
    """


def palette_swatches(hexes, report):
    by_role = {}
    for check in report:
        by_role.setdefault(check['role'], []).append(check)
    order = [
        'bg', 'bg_active', 'bg_hl', 'fg', 'fg_muted', 'keyword', 'string', 'function',
        'type', 'constant', 'number', 'error', 'warning', 'success', 'modeline_bg'
    ]
    items = []
    for name in order:
        badge = ''
        for check in by_role.get(name, []):
            ok = check['ratio'] >= check['target']
            badge += (f'<small class="{"pass" if ok else "fail"}">'
                      f'{check["ratio"]:.1f}:1 vs {html.escape(check["against"])} '
                      f'({"ok" if ok else "needs " + format(check["target"], ".1f")})</small>')
        items.append(
            f'<div class="swatch"><div class="chip" style="background:{hexes[name]}"></div>'
            f'<div><strong>{html.escape(name)}</strong><code>{html.escape(hexes[name])}</code>{badge}</div></div>'
        )
    return ''.join(items)


def preview_code():
    return """
<div class="window">
  <div class="titlebar">theme-preview.py — Emacs sample buffer</div>
  <div class="editor">
    <div class="gutter">
      <div>1</div><div>2</div><div class="current">3</div><div>4</div><div>5</div><div>6</div><div>7</div><div>8</div><div>9</div>
    </div>
    <pre class="code"><span class="comment"># constraint-solved preview buffer</span>
<span class="keyword">def</span> <span class="function">score_theme</span>(<span class="constant">palette</span>):
    <span class="keyword">if</span> palette[<span class="string">"keyword"</span>] == <span class="string">"flat"</span>:
        <span class="keyword">return</span> <span class="error">False</span>

    accent = <span class="number">0.82</span>
    token_kind: <span class="type">TokenClass</span> = <span class="constant">PRIMARY</span>
    <span class="keyword">return</span> <span class="function">contrast_proxy</span>(palette, accent)

<span class="comment"># diagnostics</span>
<span class="success">ok:</span> keyword emphasis improved
<span class="warning">warn:</span> active region may be too saturated
<span class="error">error:</span> monochrome syntax detected</pre>
  </div>
  <div class="modeline">U: constraint-theme   Python  L9   Preview ready</div>
</div>
<div class="search-row">
  <span class="search-hit">isearch</span>
  <span class="lazy-hit">lazy-highlight</span>
  <span class="link">link face</span>
  <span class="shadow">shadow text</span>
</div>
<div class="window sample">
  <div class="titlebar">notes.org — org-mode</div>
  <pre class="code"><span class="o-title">#+TITLE: Release notes</span>
<span class="o-meta">#+STARTUP: overview</span>
<span class="o-l1">* </span><span class="o-todo">TODO</span> <span class="o-l1">Ship the tuner</span> <span class="o-tag">:work:</span>
  <span class="o-meta">SCHEDULED:</span> <span class="o-date">&lt;2026-12-14 Mon&gt;</span>
<span class="o-l2">** </span><span class="o-done">DONE</span> <span class="o-hdone">Add dark mode</span>
<span class="o-l3">*** </span><span class="o-l3">Contrast checks</span> <span class="o-check">[2/3]</span>
<span class="o-l4">**** </span><span class="o-l4">Notes</span>
  - <span class="o-check">[X]</span> see <span class="o-link">[[https://example.com][link]]</span>, <span class="o-code">~code~</span>, <span class="o-verb">=verbatim=</span>
<span class="o-block">#+begin_src python
print("hi")
#+end_src</span>
| <span class="o-table">name</span> | <span class="o-table">value</span> |</pre>
</div>
<div class="window sample">
  <div class="titlebar">magit: project</div>
  <pre class="code"><span class="m-head">Head:</span>     <span class="m-local">main</span> Fix contrast
<span class="m-head">Merge:</span>    <span class="m-remote">origin/main</span> Fix contrast
<span class="m-head">Unstaged changes (1)</span>
<span class="m-file">modified   constraint_theme.py</span>
<span class="m-hunk">@@ -270,6 +270,9 @@ def solve_theme</span>
<span class="m-ctx"> context line</span>
<span class="m-add">+added line</span>
<span class="m-rem">-removed line</span>
<span class="m-head">Recent commits</span>
<span class="m-hash">3fa9c21</span> <span class="m-local">main</span> Two-stage solver <span class="m-author">dev</span> <span class="m-date">2 hours ago</span></pre>
</div>
"""


def hue_color(hue):
    # Same lightness and chroma at every hue, so only the hue changes.
    return f'oklch(0.62 0.18 {hue})'


HUE_GRADIENT = 'linear-gradient(to right, ' + ', '.join(
    f'{hue_color(h)} {h / 360 * 100:.1f}%' for h in range(0, 361, 30)) + ')'


def set_result(controls, result, message, record=True):
    """Make a solved theme current and remember it in the history."""
    with STATE_LOCK:
        STATE['controls'] = controls
        STATE['hexes'] = result['hexes']
        STATE['elisp'] = result['elisp']
        STATE['report'] = result['report']
        STATE['notes'] = result['notes']
        STATE['mode'] = result['mode']
        STATE['name'] = result['name']
        STATE['message'] = message
        history = STATE['history']
        if record and not (history and history[-1]['controls'] == controls):
            history.append({'controls': controls, 'result': result})
            del history[:-HISTORY_LIMIT]


def history_panel():
    entries = []
    for index in range(len(STATE['history']) - 1, -1, -1):
        entry = STATE['history'][index]
        c, h = entry['controls'], entry['result']['hexes']
        chips = ''.join(
            f'<span class="hchip" style="background:{h[name]}"></span>'
            for name in ('bg', 'fg', 'keyword', 'string', 'function', 'type')
        )
        entries.append(
            f'<form method="post" action="/restore" class="hist">'
            f'<input type="hidden" name="index" value="{index}">'
            f'<button type="submit" class="hbtn">{chips}'
            f'<span>#{index + 1} {html.escape(entry["result"]["mode"])} {html.escape(c["bg"])} seed {c["seed"]} hue {c["accent_hue"]}</span></button></form>'
        )
    if not entries:
        return ''
    return '<h2 class="hhead">History</h2>' + ''.join(entries)


def hidden_inputs(controls):
    return ''.join(
        f'<input type="hidden" name="{html.escape(k)}" value="{v}">' for k, v in controls.items()
    )


def render_page(message=''):
    controls = STATE['controls']
    hexes = STATE['hexes']
    elisp = STATE['elisp']
    if not hexes:
        set_result(controls, solve_theme(controls), 'Ready.')
        hexes, elisp = STATE['hexes'], STATE['elisp']

    sliders = []
    for key, label, lo, hi in SLIDERS:
        value = controls[key]
        is_hue = key == 'accent_hue'
        hue_class = ' class="hue"' if is_hue else ''
        dot = f'<i class="hue-dot" style="background:{hue_color(value)}"></i>' if is_hue else ''
        sliders.append(f"""
        <label class=\"slider\" data-help=\"{html.escape(CONTROL_HELP[key], quote=True)}\">
          <div class=\"slider-head\"><span class=\"lbl\">{html.escape(label)}</span><span class=\"value\">{dot}<output>{value}</output></span></div>
          <input type=\"range\" min=\"{lo}\" max=\"{hi}\" name=\"{html.escape(key)}\" value=\"{value}\"{hue_class}>
        </label>
        """)

    preset_buttons = ''.join(
        f'<button type="button" class="preset" data-bg="{value}" data-help="{html.escape(name)} {value}" style="background:{value}"></button>'
        for name, value in BG_PRESETS
    )
    notes = ''.join(f'<div class="note">{html.escape(n)}</div>' for n in STATE['notes'])

    accepted = ''
    if STATE['accepted_path']:
        accepted = f'<p class="ok">Accepted and wrote: <code>{html.escape(str(STATE["accepted_path"]))}</code></p>'

    page = f"""<!doctype html>
<html>
<head>
  <meta charset=\"utf-8\">
  <title>Constraint Theme Tuner</title>
  <style>
    body {{ font-family: ui-sans-serif, system-ui, sans-serif; margin: 0; background: #f3f4f6; color: #111827; }}
    .app {{ display: grid; grid-template-columns: 360px 1fr; min-height: 100vh; }}
    .panel {{ padding: 24px; background: white; border-right: 1px solid #e5e7eb; overflow: auto; }}
    .preview {{ padding: 24px; overflow: auto; }}
    h1 {{ margin: 0 0 8px; font-size: 22px; }}
    p {{ line-height: 1.5; }}
    form {{ display: grid; gap: 14px; }}
    .slider {{ display: grid; gap: 8px; }}
    .slider-head {{ display: flex; justify-content: space-between; font-size: 14px; }}
    #tip {{ position: fixed; z-index: 1000; display: none; max-width: 320px; padding: 10px 12px; border-radius: 8px;
           background: #111827; color: #f9fafb; font-size: 13px; line-height: 1.45; box-shadow: 0 8px 24px rgba(0,0,0,.25); pointer-events: none; }}
    .lbl {{ cursor: help; border-bottom: 1px dotted #9ca3af; }}
    .value {{ display: inline-flex; align-items: center; gap: 8px; }}
    .hue-dot {{ width: 16px; height: 16px; border-radius: 50%; border: 1px solid rgba(0,0,0,.2); }}
    input.hue {{ -webkit-appearance: none; appearance: none; height: 12px; border-radius: 6px; background: {HUE_GRADIENT}; }}
    input.hue::-webkit-slider-thumb {{ -webkit-appearance: none; width: 20px; height: 20px; border-radius: 50%; background: white; border: 2px solid #111827; cursor: pointer; }}
    input.hue::-moz-range-thumb {{ width: 16px; height: 16px; border-radius: 50%; background: white; border: 2px solid #111827; cursor: pointer; }}
    .buttons {{ display: flex; gap: 12px; flex-wrap: wrap; margin-top: 8px; }}
    button {{ border: 0; border-radius: 8px; padding: 10px 14px; font-weight: 600; cursor: pointer; }}
    .primary {{ background: #111827; color: white; }}
    .secondary {{ background: #e5e7eb; color: #111827; }}
    .accent {{ background: #7c3aed; color: white; }}
    .emacs {{ background: #047857; color: white; }}
    .message {{ background: #eef2ff; border: 1px solid #c7d2fe; color: #312e81; padding: 10px 12px; border-radius: 8px; margin: 12px 0; }}
    .ok {{ background: #ecfdf5; border: 1px solid #a7f3d0; color: #065f46; padding: 10px 12px; border-radius: 8px; }}
    .swatches {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; margin-bottom: 20px; }}
    .swatch {{ display: flex; gap: 10px; align-items: center; background: white; border: 1px solid #e5e7eb; border-radius: 10px; padding: 10px; cursor: pointer; }}
    .chip {{ width: 34px; height: 34px; border-radius: 8px; border: 1px solid rgba(0,0,0,.08); }}
    .swatch code {{ display: block; color: #6b7280; }}
    .swatch small {{ display: block; font-size: 12px; }}
    .pass {{ color: #047857; }}
    .fail {{ color: #b91c1c; font-weight: 700; }}
    .window {{ border-radius: 12px; overflow: hidden; box-shadow: 0 20px 50px rgba(0,0,0,.08); border: 1px solid rgba(0,0,0,.08); }}
    .titlebar {{ padding: 10px 14px; background: var(--bg-alt); color: var(--fg-muted); font-size: 13px; border-bottom: 1px solid rgba(0,0,0,.06); }}
    .editor {{ display: grid; grid-template-columns: 54px 1fr; background: var(--bg); }}
    .gutter {{ background: var(--bg); color: var(--fg-subtle); padding: 16px 8px; text-align: right; line-height: 1.7; user-select: none; }}
    .gutter .current {{ color: var(--fg); background: var(--bg-hl); border-radius: 6px; padding-right: 6px; }}
    .code {{ margin: 0; padding: 16px 20px; color: var(--fg); line-height: 1.7; font: 15px/1.7 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; background: var(--bg); overflow: auto; }}
    .modeline {{ padding: 8px 14px; background: var(--modeline-bg); color: var(--modeline-fg); font: 13px ui-monospace, monospace; }}
    .comment {{ color: var(--fg-muted); font-style: italic; }}
    .keyword {{ color: var(--keyword); font-weight: 700; }}
    .string {{ color: var(--string); }}
    .function {{ color: var(--function); font-weight: 600; }}
    .type {{ color: var(--type); }}
    .constant {{ color: var(--constant); }}
    .number {{ color: var(--number); }}
    .error {{ color: var(--error); font-weight: 700; }}
    .warning {{ color: var(--warning); font-weight: 700; }}
    .success {{ color: var(--success); font-weight: 700; }}
    .search-row {{ display: flex; gap: 12px; flex-wrap: wrap; align-items: center; padding: 14px 4px 0; }}
    .search-hit {{ background: var(--warning); color: var(--bg); padding: 4px 8px; border-radius: 6px; font-weight: 700; }}
    .lazy-hit {{ background: var(--bg-active); color: var(--fg); padding: 4px 8px; border-radius: 6px; }}
    .link {{ color: var(--function); text-decoration: underline; }}
    .shadow {{ color: var(--fg-subtle); }}
    .bgpick {{ width: 100%; height: 38px; padding: 2px; border: 1px solid #d1d5db; border-radius: 8px; background: white; cursor: pointer; }}
    .presets {{ display: flex; gap: 6px; flex-wrap: wrap; }}
    .preset {{ width: 26px; height: 26px; padding: 0; border-radius: 50%; border: 1px solid rgba(0,0,0,.25); }}
    .note {{ background: #fffbeb; border: 1px solid #fde68a; color: #78350f; padding: 8px 12px; border-radius: 8px; margin: 0 0 8px; font-size: 13px; line-height: 1.4; }}
    .sample {{ margin-top: 20px; }}
    .hhead {{ font-size: 15px; margin: 22px 0 8px; }}
    .hist {{ margin: 0 0 6px; }}
    .hbtn {{ display: flex; gap: 8px; align-items: center; width: 100%; background: #f9fafb; border: 1px solid #e5e7eb; font-weight: 500; font-size: 13px; text-align: left; }}
    .hchip {{ width: 14px; height: 14px; border-radius: 4px; border: 1px solid rgba(0,0,0,.1); flex: none; }}
    .o-title, .o-l1 {{ color: var(--keyword); font-weight: 700; }}
    .o-l2 {{ color: var(--function); font-weight: 700; }}
    .o-l3 {{ color: var(--type); font-weight: 700; }}
    .o-l4 {{ color: var(--string); font-weight: 700; }}
    .o-meta {{ color: var(--fg-subtle); }}
    .o-todo {{ color: var(--error); font-weight: 700; }}
    .o-done {{ color: var(--success); font-weight: 700; }}
    .o-hdone, .o-tag {{ color: var(--fg-muted); }}
    .o-date, .o-link {{ color: var(--function); text-decoration: underline; }}
    .o-check {{ color: var(--warning); font-weight: 700; }}
    .o-code {{ color: var(--constant); }}
    .o-verb {{ color: var(--string); }}
    .o-table {{ color: var(--type); }}
    .o-block {{ display: block; background: var(--bg-alt); }}
    .m-head {{ color: var(--keyword); font-weight: 700; }}
    .m-local {{ color: var(--function); }}
    .m-remote, .m-author {{ color: var(--string); }}
    .m-file {{ color: var(--fg); font-weight: 700; }}
    .m-hunk {{ display: block; background: var(--bg-alt); color: var(--fg-muted); }}
    .m-ctx, .m-hash, .m-date {{ color: var(--fg-muted); }}
    .m-add {{ color: var(--success); }}
    .m-rem {{ color: var(--error); }}
    textarea {{ width: 100%; min-height: 300px; margin-top: 18px; border: 1px solid #d1d5db; border-radius: 10px; padding: 12px; font: 13px/1.5 ui-monospace, monospace; }}
    .meta {{ color: #6b7280; font-size: 14px; margin-bottom: 16px; }}
    .seed {{ padding: 10px; border: 1px solid #d1d5db; border-radius: 8px; width: 100%; box-sizing: border-box; }}
  </style>
  <style>{theme_css(hexes)}</style>
</head>
<body>
  <div id="tip"></div>
  <div class=\"app\">
    <aside class=\"panel\">
      <h1>Constraint Theme Tuner</h1>
      <p class=\"theme-name\"><code>{html.escape(STATE['name'])}</code></p>
      <p class=\"meta\">Pick a background, shape the palette with a few controls, and every color is checked for contrast.</p>
      <div class=\"message\">{html.escape(message or STATE['message'])}</div>
      {notes}
      {accepted}
      <form method=\"post\" action=\"/rerun\">
        <label class=\"slider\" data-help=\"{html.escape(CONTROL_HELP['bg'], quote=True)}\">
          <div class=\"slider-head\"><span class=\"lbl\">Background</span><span class=\"value\"><i class=\"hue-dot bg-dot\" style=\"background:{controls['bg']}\"></i><output>{controls['bg']}</output></span></div>
          <input type=\"color\" name=\"bg\" value=\"{controls['bg']}\" class=\"bgpick\">
        </label>
        <div class=\"presets\">{preset_buttons}</div>
        {''.join(sliders)}
        <label class=\"slider\" data-help=\"{html.escape(CONTROL_HELP['seed'], quote=True)}\">
          <div class=\"slider-head\"><span class=\"lbl\">Seed</span><output>{controls['seed']}</output></div>
          <input class=\"seed\" type=\"number\" name=\"seed\" value=\"{controls['seed']}\">
        </label>
        <div class=\"buttons\">
          <button class=\"primary\" type=\"submit\" data-help=\"Solve again with the current settings and seed.\">Re-run solver</button>
        </div>
      </form>
      <form method=\"post\" action=\"/randomize\" style=\"margin-top:12px;\">
        {hidden_inputs(controls)}
        <div class=\"buttons\">
          <button class=\"accent\" type=\"submit\" data-help=\"Pick a new seed and nudge Accent hue, Hue spread and Depth, then regenerate.\">Randomize within constraints</button>
        </div>
      </form>
      <form method=\"post\" action=\"/emacs/apply\" style=\"margin-top:12px;\">
        <div class=\"buttons\">
          <button class=\"emacs\" type=\"submit\" data-help=\"Load the current theme into your running Emacs right now, so you can see it in your own windows. Needs the Emacs server (server-start).\">Apply to Emacs</button>
          <button class=\"secondary\" type=\"submit\" formaction=\"/emacs/revert\" data-help=\"Switch Emacs back to the themes that were active before the first Apply.\">Revert Emacs theme</button>
        </div>
      </form>
      <form method=\"post\" action=\"/accept\" style=\"margin-top:12px;\">
        {hidden_inputs(controls)}
        <label class=\"slider\">
          <div class=\"slider-head\"><span>Output file</span></div>
          <input type=\"text\" name=\"output_path\" value=\"{html.escape(default_output(STATE['name']))}\" style=\"padding:10px;border:1px solid #d1d5db;border-radius:8px;\">
        </label>
        <div class=\"buttons\">
          <button class=\"secondary\" type=\"submit\" data-help=\"Write the current theme to the output file and stop the server.\">Accept, write Elisp, exit</button>
        </div>
      </form>
      {history_panel()}
    </aside>
    <main class=\"preview\">
      <div class=\"swatches\">{palette_swatches(hexes, STATE['report'])}</div>
      {preview_code()}
      <textarea readonly>{html.escape(elisp)}</textarea>
    </main>
  </div>
  <script>
    document.querySelectorAll('.preset').forEach(btn => {{
      btn.addEventListener('click', () => {{
        const picker = document.querySelector('input[name=bg]');
        picker.value = btn.dataset.bg;
        picker.dispatchEvent(new Event('input', {{bubbles: true}}));
      }});
    }});
    // Mirror each control's value into its header while it is being dragged or typed.
    document.querySelectorAll('.slider input').forEach(el => {{
      const out = el.closest('.slider').querySelector('output');
      const dot = el.closest('.slider').querySelector('.hue-dot');
      const sync = () => {{
        out.textContent = el.value;
        if (dot) dot.style.background = el.name === 'bg' ? el.value : `oklch(0.62 0.18 ${{el.value}})`;
      }};
      el.addEventListener('input', sync);
      el.addEventListener('change', sync);
    }});
    document.querySelectorAll('.swatch').forEach(el => {{
      el.addEventListener('click', () => {{
        const hex = el.querySelector('code').textContent;
        navigator.clipboard.writeText(hex).then(() => {{
          const orig = el.querySelector('strong').textContent;
          el.querySelector('strong').textContent = 'copied!';
          setTimeout(() => el.querySelector('strong').textContent = orig, 1200);
        }});
      }});
    }});
    // Hover help: native title tooltips are slow and easy to miss.
    const tip = document.getElementById('tip');
    const panel = document.querySelector('.panel');
    document.querySelectorAll('[data-help]').forEach(el => {{
      el.addEventListener('mouseenter', () => {{
        tip.textContent = el.dataset.help;
        tip.style.display = 'block';
        const box = el.getBoundingClientRect();
        const left = panel.getBoundingClientRect().right + 12;
        const top = Math.min(box.top, window.innerHeight - tip.offsetHeight - 8);
        tip.style.left = left + 'px';
        tip.style.top = Math.max(8, top) + 'px';
      }});
      el.addEventListener('mouseleave', () => {{ tip.style.display = 'none'; }});
    }});
  </script>
</body>
</html>"""
    return page.encode('utf-8')


LIVE_DIR = Path(tempfile.gettempdir()) / 'constraint-theme-live'
EMACSCLIENT_TIMEOUT_S = 10


def elisp_string(text):
    return '"' + text.replace('\\', '\\\\').replace('"', '\\"') + '"'


def run_in_emacs(expression):
    """Evaluate `expression` in the running Emacs through emacsclient.
    Returns (ok, message)."""
    client = shutil.which('emacsclient')
    if not client:
        return False, 'emacsclient was not found on PATH.'
    try:
        done = subprocess.run([client, '--eval', expression], capture_output=True, text=True,
                              timeout=EMACSCLIENT_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return False, f'Emacs did not answer within {EMACSCLIENT_TIMEOUT_S}s.'
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip().splitlines()
        return False, 'Emacs server not reachable: ' + (detail[-1] if detail else 'unknown error')
    return True, done.stdout.strip()


def apply_to_emacs(name, elisp):
    """Write the theme where Emacs can load it and switch to it. The themes
    that were active before the first apply are remembered for a revert."""
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    (LIVE_DIR / f'{name}-theme.el').write_text(elisp, encoding='utf-8')
    return run_in_emacs(f'''(progn
  (setq custom-theme-load-path (cons {elisp_string(str(LIVE_DIR) + '/')} (delete {elisp_string(str(LIVE_DIR) + '/')} custom-theme-load-path)))
  (unless (get 'constraint-tuner 'saved)
    (put 'constraint-tuner 'previous
         (seq-remove (lambda (th) (string-prefix-p "constraint-" (symbol-name th))) custom-enabled-themes))
    (put 'constraint-tuner 'saved t))
  (mapc #'disable-theme (copy-sequence custom-enabled-themes))
  (load-theme '{name} t)
  (quote applied))''')


def revert_emacs_theme():
    return run_in_emacs('''(if (not (get 'constraint-tuner 'saved))
    (quote nothing-to-revert)
  (mapc #'disable-theme (copy-sequence custom-enabled-themes))
  (mapc (lambda (th) (load-theme th t)) (reverse (get 'constraint-tuner 'previous)))
  (put 'constraint-tuner 'saved nil)
  (quote reverted))''')


def write_elisp(path_str, text):
    path = Path(path_str).expanduser().resolve()
    path.write_text(text, encoding='utf-8')
    return path


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.split('?', 1)[0] != '/':
            self.send_error(404)
            return
        body = render_page()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        global SHUTDOWN_TIMER
        length = int(self.headers.get('Content-Length', '0'))
        raw = self.rfile.read(length).decode('utf-8')
        form = {k: v[-1] for k, v in urllib.parse.parse_qs(raw, keep_blank_values=True).items()}
        path = self.path.split('?', 1)[0]

        # These endpoints write files and drive Emacs, so refuse requests that
        # come from another website (CSRF) or a rebound hostname.
        allowed_hosts = {f'{HOST}:{PORT}', f'localhost:{PORT}'}
        origin = self.headers.get('Origin')
        if self.headers.get('Host') not in allowed_hosts or (
                origin is not None and origin not in {f'http://{h}' for h in allowed_hosts}):
            self.send_error(403)
            return

        if path in ('/emacs/apply', '/emacs/revert'):
            with STATE_LOCK:
                name, elisp = STATE['name'], STATE['elisp']
            ok, detail = apply_to_emacs(name, elisp) if path == '/emacs/apply' else revert_emacs_theme()
            if path == '/emacs/apply':
                message = f'Applied {name} to Emacs.' if ok else f'Could not apply to Emacs. {detail}'
            elif ok and detail == 'nothing-to-revert':
                message = 'Nothing to revert: no theme was applied from this page yet.'
            else:
                message = 'Restored the themes Emacs had before.' if ok else f'Could not revert. {detail}'
            body = render_page(message)
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path == '/rerun':
            controls = sanitize_controls(form)
            set_result(controls, solve_theme(controls), 'Regenerated with the current settings.')
            body = render_page(STATE['message'])
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path == '/randomize':
            controls = sanitize_controls(form)
            controls = randomized_controls(controls)
            set_result(controls, solve_theme(controls),
                       'New seed, with nearby hue, spread and depth settings. Contrast is still enforced.')
            body = render_page(STATE['message'])
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path == '/restore':
            try:
                entry = STATE['history'][int(form.get('index', ''))]
            except (ValueError, IndexError):
                self.send_error(400)
                return
            set_result(entry['controls'], entry['result'],
                       f'Restored history entry #{int(form["index"]) + 1}.', record=False)
            body = render_page(STATE['message'])
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path == '/accept':
            output_path = form.get('output_path', '').strip() or default_output(STATE['name'])
            with STATE_LOCK:
                elisp = STATE['elisp']
                hexes = STATE['hexes']
            written = write_elisp(output_path, elisp)
            with STATE_LOCK:
                STATE['accepted_path'] = written
                STATE['message'] = f'Accepted theme and wrote {written}'
            sys.stdout.write(elisp)
            sys.stdout.flush()
            body = render_page(STATE['message'])
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            SHUTDOWN_TIMER = threading.Timer(0.5, SERVER.shutdown)
            SHUTDOWN_TIMER.start()
            return

        self.send_error(404)

    def log_message(self, fmt, *args):
        return


def main():
    global SERVER, STATE_LOCK
    STATE_LOCK = threading.Lock()
    set_result(STATE['controls'], solve_theme(STATE['controls']), 'Ready.')
    SERVER = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f'http://{HOST}:{PORT}/'
    print(f'Theme tuner running at {url}')
    print('Use the controls, randomize if needed, then click: Accept, write Elisp, exit')
    try:
        webbrowser.open(url)
    except Exception:
        pass
    try:
        SERVER.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        SERVER.server_close()
        if STATE['accepted_path']:
            print(f'\nWrote theme file to: {STATE["accepted_path"]}')


if __name__ == '__main__':
    main()
