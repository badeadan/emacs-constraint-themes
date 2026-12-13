#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["colour-science"]
# ///
"""Generate the SVG examples in images/ from the real generator, so the README
shows colors the tuner actually produces. Run again after changing the generator."""
import importlib.util
from pathlib import Path
from xml.sax.saxutils import escape

here = Path(__file__).resolve().parent
root = here.parent
spec = importlib.util.spec_from_file_location('tuner', root / 'constraint_theme.py')
tuner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tuner)

FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
CODE = [
    [('# score a palette', 'fg_muted')],
    [('def ', 'keyword'), ('score_theme', 'function'), ('(', 'fg'), ('palette', 'constant'), ('):', 'fg')],
    [('    if ', 'keyword'), ('palette[', 'fg'), ('"keyword"', 'string'), (']', 'fg'), (' == ', 'fg'), ('"flat"', 'string'), (':', 'fg')],
    [('        return ', 'keyword'), ('False', 'warning')],
    [('    accent = ', 'fg'), ('0.82', 'number')],
    [('    kind: ', 'fg'), ('TokenClass', 'type'), (' = ', 'fg'), ('PRIMARY', 'constant')],
    [('    return ', 'keyword'), ('contrast', 'function'), ('(palette, accent)', 'fg')],
    [('error: ', 'error'), ('flat palette  ', 'fg'), ('ok: ', 'success'), ('contrast met', 'fg')],
]
SWATCH_ROLES = ['bg', 'bg_active', 'fg', 'keyword', 'function', 'string', 'type', 'constant', 'number', 'error', 'warning', 'success']


def ink(hexes, hex_color):
    return '#000000' if tuner.wcag_ratio(hex_color, '#000000') >= tuner.wcag_ratio(hex_color, '#ffffff') else '#ffffff'


def card(controls, label=None):
    result = tuner.solve_theme(controls)
    h = result['hexes']
    width, char = 560, 8.4
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="338" viewBox="0 0 {width} 338" '
           f'font-family="{FONT}" font-size="14">',
           f'<rect width="{width}" height="338" rx="8" fill="{h["bg"]}" stroke="{h["fg_subtle"]}" stroke-opacity=".5"/>',
           f'<rect y="0" width="{width}" height="30" rx="8" fill="{h["bg_alt"]}"/>'
           f'<rect y="20" width="{width}" height="10" fill="{h["bg_alt"]}"/>',
           f'<text x="14" y="20" fill="{h["fg"]}" font-size="13" font-weight="bold">{escape(label or result["name"])}</text>',
           f'<text x="{width - 14}" y="20" fill="{h["fg_muted"]}" font-size="12" text-anchor="end">'
           f'bg {controls["bg"]} · {result["mode"]}</text>']
    y = 54
    for i, line in enumerate(CODE):
        if i == 2:
            out.append(f'<rect x="0" y="{y - 15}" width="{width}" height="22" fill="{h["bg_hl"]}"/>')
        x = 18
        parts = []
        for text, role in line:
            parts.append(f'<tspan fill="{h[role]}">{escape(text).replace(" ", "&#160;")}</tspan>')
            x += len(text) * char
        out.append(f'<text x="18" y="{y}" xml:space="preserve">{"".join(parts)}</text>')
        y += 23
    out.append(f'<rect x="0" y="{y - 8}" width="{width}" height="24" fill="{h["modeline_bg"]}"/>')
    out.append(f'<text x="14" y="{y + 9}" fill="{h["modeline_fg"]}" font-size="12">U:---  constraint-theme   Python   L3</text>')
    y += 28
    chip = (width - 28) / len(SWATCH_ROLES)
    for i, role in enumerate(SWATCH_ROLES):
        x = 14 + i * chip
        out.append(f'<rect x="{x:.1f}" y="{y}" width="{chip - 4:.1f}" height="40" rx="4" fill="{h[role]}" stroke="{h["fg_subtle"]}" stroke-opacity=".4"/>')
        out.append(f'<text x="{x + (chip - 4) / 2:.1f}" y="{y + 25}" fill="{ink(h, h[role])}" font-size="7.5" text-anchor="middle">{role.replace("_", "-")}</text>')
    out.append('</svg>')
    return '\n'.join(out), result


SYNTAX_ROLES = ['keyword', 'function', 'type', 'string', 'constant', 'number']
SURFACE_ROLES = ['bg', 'bg_active', 'bg_hl', 'bg_alt', 'modeline_bg', 'fg']


def strip(base, key, values, title, roles=SYNTAX_ROLES, caption=None):
    """Palette strips for one control swept over `values`; everything else fixed.
    `caption(controls, result)` adds a short text after each row label."""
    width = 560
    h0 = tuner.solve_theme(base)['hexes']
    height = 58 + len(values) * 34
    chip = 52 if len(roles) <= 6 else 44
    x0 = 200
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="{FONT}" font-size="12">',
           f'<rect width="{width}" height="{height}" rx="8" fill="{h0["bg"]}" stroke="{h0["fg_subtle"]}" stroke-opacity=".5"/>',
           f'<text x="14" y="24" fill="{h0["fg"]}" font-weight="bold">{escape(title)}</text>']
    for j, role in enumerate(roles):
        out.append(f'<text x="{x0 + j * (chip + 6) + chip / 2}" y="46" fill="{h0["fg_muted"]}" font-size="9" text-anchor="middle">{role.replace("_", "-")}</text>')
    for i, value in enumerate(values):
        controls = dict(base, **{key: value})
        result = tuner.solve_theme(controls)
        h = result['hexes']
        y = 58 + i * 34
        out.append(f'<text x="14" y="{y + 17}" fill="{h0["fg_muted"]}">{key.replace("_", " ")} {value}</text>')
        if caption:
            out.append(f'<text x="14" y="{y + 29}" fill="{h0["fg_subtle"]}" font-size="9.5">{escape(caption(controls, result))}</text>')
        for j, role in enumerate(roles):
            out.append(f'<rect x="{x0 + j * (chip + 6)}" y="{y}" width="{chip}" height="26" rx="4" fill="{h[role]}" stroke="{h0["fg_subtle"]}" stroke-opacity=".35"/>')
    out.append('</svg>')
    return '\n'.join(out)


def compare(base, key, values, title, caption=None):
    """Mini editors for each value of one control, next to each other, so effects
    that are small in a swatch can be judged in running code. Each panel shows
    code with a comment, the highlighted line, a selected region and a mode-line."""
    panel, gap, line_h = 340, 12, 21
    width = len(values) * panel + (len(values) + 1) * gap
    rows = len(CODE)
    height = 74 + rows * line_h + 30 + 16
    h0 = tuner.solve_theme(base)['hexes']
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="{FONT}" font-size="12.5">',
           f'<rect width="{width}" height="{height}" rx="8" fill="{h0["bg"]}" stroke="{h0["fg_subtle"]}" stroke-opacity=".5"/>',
           f'<text x="{gap + 2}" y="24" fill="{h0["fg"]}" font-weight="bold">{escape(title)}</text>']
    for n, value in enumerate(values):
        controls = dict(base, **{key: value})
        result = tuner.solve_theme(controls)
        h = result['hexes']
        x0 = gap + n * (panel + gap)
        top = 38
        out.append(f'<rect x="{x0}" y="{top}" width="{panel}" height="{height - top - 10}" rx="6" fill="{h["bg"]}" stroke="{h["fg_subtle"]}" stroke-opacity=".5"/>')
        out.append(f'<text x="{x0 + 10}" y="{top + 18}" fill="{h["fg_muted"]}" font-size="11">{key.replace("_", " ")} {value}'
                   f'{"  ·  " + escape(caption(controls, result)) if caption else ""}</text>')
        y = top + 40
        for i, line in enumerate(CODE):
            if i == 2:
                out.append(f'<rect x="{x0 + 1}" y="{y - 15}" width="{panel - 2}" height="{line_h}" fill="{h["bg_hl"]}"/>')
            if i == 4:
                out.append(f'<rect x="{x0 + 10 + 4 * 7.5}" y="{y - 15}" width="{13 * 7.5 + 4}" height="{line_h - 2}" fill="{h["bg_active"]}"/>')
            parts = ''.join(f'<tspan fill="{h[role]}">{escape(text).replace(" ", "&#160;")}</tspan>' for text, role in line)
            out.append(f'<text x="{x0 + 10}" y="{y}" xml:space="preserve">{parts}</text>')
            y += line_h
        out.append(f'<rect x="{x0 + 1}" y="{y - 8}" width="{panel - 2}" height="24" fill="{h["modeline_bg"]}"/>')
        out.append(f'<text x="{x0 + 10}" y="{y + 8}" fill="{h["modeline_fg"]}" font-size="11">U:---  constraint-theme   Python</text>')
    out.append('</svg>')
    return '\n'.join(out)


def chroma_of(result, role):
    return tuner.hex_to_oklch(result['hexes'][role])['C']


EXAMPLES = [
    ('paper', dict(bg='#f6f1e7', accent_hue=285)),
    ('ice', dict(bg='#e8eef5', accent_hue=205, hue_spread=45, colorfulness=35)),
    ('navy', dict(bg='#14213d', accent_hue=150, hue_spread=45)),
    ('charcoal', dict(bg='#1c1c1c', accent_hue=40, colorfulness=55, chrome=60)),
    ('forest', dict(bg='#12261c', accent_hue=95, hue_spread=30)),
    ('plum', dict(bg='#2a1a33', accent_hue=335, hue_spread=40, chrome=70)),
    ('colored-bg', dict(bg='#1e3a8a', accent_hue=250, hue_spread=60)),
    ('mid-tone', dict(bg='#777777', accent_hue=150)),
    ('candy', dict(bg='#14213d', accent_hue=150, hue_spread=100, colorfulness=100)),
]

if __name__ == '__main__':
    images = root / 'images'
    images.mkdir(exist_ok=True)
    for stem, overrides in EXAMPLES:
        controls = tuner.sanitize_controls(dict(tuner.DEFAULT_CONTROLS, **overrides))
        labels = {'candy': 'the colorful "candy" look',
                  'colored-bg': 'blue background, accent hue near it',
                  'mid-tone': 'mid-tone gray background'}
        svg, result = card(controls, labels.get(stem))
        (images / f'example-{stem}.svg').write_text(svg, encoding='utf-8')
        print(stem, result['name'], result['notes'])
    base = tuner.sanitize_controls(dict(tuner.DEFAULT_CONTROLS, bg='#14213d', accent_hue=150))
    navy = 'on navy, other controls fixed'
    sweeps = [
        ('accent-hue', 'accent_hue', [0, 150, 285], 'Accent hue', {}),
        ('hue-spread', 'hue_spread', [0, 35, 70, 100], 'Hue spread', {}),
        ('colorfulness', 'colorfulness', [0, 45, 100], 'Colorfulness', {}),
        ('seed', 'seed', [1, 2, 3], 'Seed', {'caption': lambda c, r: r['name']}),
    ]
    comparisons = [
        ('depth', 'depth', [0, 100], 'Depth 0 vs 100 on navy', None),
        ('chrome', 'chrome', [0, 100], 'Chrome 0 vs 100 on navy', None),
        ('comment-dimness', 'comment_dimness', [0, 100], 'Comment dimness 0 vs 100 on navy',
         lambda c, r: f'comments {tuner.wcag_ratio(r["hexes"]["fg_muted"], r["hexes"]["bg"]):.1f}:1'),
    ]
    for stem, key, values, title, caption in comparisons:
        (images / f'compare-{stem}.svg').write_text(compare(base, key, values, title, caption), encoding='utf-8')
    for stem, key, values, label, extra in sweeps:
        (images / f'sweep-{stem}.svg').write_text(strip(base, key, values, f'{label} {navy}', **extra), encoding='utf-8')
