#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["colour-science"]
# ///
"""Generate the ready-made themes in examples/: one <name>-theme.el and one
preview <name>.svg per theme, plus examples/README.md. Run again after changing
the generator or the list below."""
import importlib.util
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tuner = load('tuner', root / 'constraint_theme.py')
previews = load('previews', here / 'make_readme_examples.py')

# (group, title, settings that differ from the defaults, one-line description)
EXAMPLES = [
    ('Light', 'Paper', dict(bg='#f6f1e7', accent_hue=285), 'Warm off-white, indigo keywords.'),
    ('Light', 'Mist', dict(bg='#e8eef5', accent_hue=205, hue_spread=45, colorfulness=35),
     'Cool blue-gray, cyan keywords.'),
    ('Light', 'White', dict(bg='#ffffff', accent_hue=250), 'Pure white, azure keywords.'),
    ('Light', 'Sakura', dict(bg='#fbeef0', accent_hue=350, hue_spread=40), 'Pale pink, magenta keywords.'),
    ('Dark', 'Charcoal', dict(bg='#1c1c1c', accent_hue=40, colorfulness=55, chrome=60),
     'Neutral dark gray, orange keywords.'),
    ('Dark', 'Black', dict(bg='#000000', accent_hue=200, hue_spread=45), 'Pure black, teal keywords.'),
    ('Dark', 'Navy', dict(bg='#14213d', accent_hue=150, hue_spread=45), 'Deep blue, green keywords.'),
    ('Dark', 'Cocoa', dict(bg='#2a1e17', accent_hue=60, hue_spread=35), 'Dark brown, orange keywords.'),
    ('Dark', 'Moss', dict(bg='#1f2a1a', accent_hue=95, hue_spread=30), 'Dark olive green, amber keywords.'),
    ('Unconventional', 'Pine', dict(bg='#0f2a1d', accent_hue=25, hue_spread=45, colorfulness=60),
     'Dark pine green with red keywords.'),
    ('Unconventional', 'Indigo night',
     dict(bg='#1c1a3d', accent_hue=285, hue_spread=70, colorfulness=55, chrome=55),
     'Dark indigo with a wide range of hues.'),
    ('Funky', 'Christmas red',
     dict(bg='#8b1220', accent_hue=130, hue_spread=30, colorfulness=60, chrome=60),
     'Red background, lime and gold text.'),
    ('Funky', 'Unicorn',
     dict(bg='#8f1068', accent_hue=20, hue_spread=100, colorfulness=100, depth=25, chrome=60),
     'Magenta background, pastel rainbow text.'),
    ('Funky', 'Extreme candy',
     dict(bg='#000000', accent_hue=320, hue_spread=100, colorfulness=100, depth=85, chrome=100),
     'Black background, every hue at full colorfulness.'),
    ('Retro', 'CRT green (deep)', dict(bg='#0a5a22', accent_hue=60, hue_spread=80, colorfulness=80, depth=20),
     'Deep green screen, light text.'),
    ('Retro', 'CRT green (bright)',
     dict(bg='#4cd964', accent_hue=20, hue_spread=100, colorfulness=100, depth=0),
     'Bright green screen, dark text.'),
    ('Retro', 'CRT orange', dict(bg='#ff9a1f', accent_hue=250, hue_spread=80, colorfulness=70, depth=0),
     'Bright orange screen, dark text.'),
]

SETTING_LABELS = [('bg', 'background'), ('accent_hue', 'accent hue'), ('hue_spread', 'hue spread'),
                  ('colorfulness', 'colorfulness'), ('depth', 'depth'), ('chrome', 'chrome')]


def describe(overrides):
    return ', '.join(f'{label} {overrides[key]}' if key != 'bg' else f'background `{overrides[key]}`'
                     for key, label in SETTING_LABELS if key in overrides)


if __name__ == '__main__':
    out = root / 'examples'
    out.mkdir(exist_ok=True)
    for old in list(out.glob('*-theme.el')) + list(out.glob('*.svg')):
        old.unlink()
    names, sections = {}, {}
    for group, title, overrides, blurb in EXAMPLES:
        controls = tuner.sanitize_controls(dict(tuner.DEFAULT_CONTROLS, **overrides))
        svg, result = previews.card(controls, None)
        name = result['name']
        if name in names:
            raise SystemExit(f'duplicate theme name {name}: {names[name]} and {title}')
        names[name] = title
        if result['notes']:
            raise SystemExit(f'{title} has notes: {result["notes"]}')
        (out / f'{name}-theme.el').write_text(result['elisp'], encoding='utf-8')
        (out / f'{name}.svg').write_text(svg, encoding='utf-8')
        sections.setdefault(group, []).append((title, name, overrides, blurb))
        print(f'{title:20} {name}')
    lines = [
        '# Ready-made themes',
        '',
        'Each theme is a generated file. To use one, put this folder on',
        '`custom-theme-load-path` and load the theme by name:',
        '',
        '```elisp',
        "(add-to-list 'custom-theme-load-path \"/path/to/emacs-themes/examples/\")",
        "(load-theme 'constraint-navy-green t)",
        '```',
        '',
        'Or copy a single `<name>-theme.el` file into a folder that is already on the',
        'path. All themes were generated with seed 1; the settings listed under each',
        'preview are the ones that differ from the defaults. Enter them in a tuner to',
        'adjust a theme. `tools/make_examples.py` regenerates this folder.',
        '',
    ]
    for group, items in sections.items():
        lines += [f'## {group}', '']
        for title, name, overrides, blurb in items:
            settings = describe(overrides)
            lines += [f'### {title}', '',
                      f'`{name}`. {blurb} {settings[0].upper() + settings[1:]}.', '',
                      f'![{name}]({name}.svg)', '']
    (out / 'README.md').write_text('\n'.join(lines), encoding='utf-8')
    print(f'wrote {len(names)} themes to {out}')
