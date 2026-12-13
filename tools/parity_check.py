#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["colour-science"]
# ///
"""Check that constraint-theme.el produces the same themes as constraint_theme.py.

Usage: uv run parity_check.py [count]
"""
import importlib.util
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parent
spec = importlib.util.spec_from_file_location('tuner', root / 'constraint_theme.py')
tuner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tuner)

count = int(sys.argv[1]) if len(sys.argv) > 1 else 60
rnd = random.Random(2024)
bgs = [bg for _, bg in tuner.BG_PRESETS] + ['#4a7fb5', '#808080', '#7a9e7e', '#9aa5b8', '#5b6b3a', '#1e3a8a', '#166534', '#f1f3f4']
cases = []
for i in range(count):
    controls = {
        'accent_hue': rnd.randint(0, 359), 'hue_spread': rnd.randint(0, 100),
        'colorfulness': rnd.randint(0, 100), 'depth': rnd.randint(0, 100),
        'chrome': rnd.randint(0, 100), 'comment_dimness': rnd.randint(0, 100),
        'seed': rnd.choice([0, 1, 2, rnd.randint(1, 10_000_000)]),
        'bg': bgs[i % len(bgs)] if i < len(bgs) * 2 else '#%06x' % rnd.randint(0, 0xFFFFFF),
    }
    controls = tuner.sanitize_controls(controls)
    result = tuner.solve_theme(controls)
    cases.append({'controls': controls, 'hexes': result['hexes'], 'elisp': result['elisp'],
                  'notes': result['notes'], 'name': result['name'], 'randomized': tuner.randomized_controls(controls)})

with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp) / 'cases.json'
    data.write_text(json.dumps(cases))
    done = subprocess.run(
        ['emacs', '--batch', '-Q', '-L', str(root / 'emacs'), '-l', str(root / 'emacs' / 'parity_check.el'), '--eval',
         f'(constraint-parity-run "{data}")'], capture_output=True, text=True)
sys.stdout.write(done.stdout)
sys.stderr.write(done.stderr[-3000:] if done.returncode else '')
sys.exit(done.returncode)
