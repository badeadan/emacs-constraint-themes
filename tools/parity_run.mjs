// Compares generator.js with the cases written by parity_check_js.py.
import { readFileSync } from 'node:fs';
import { solveTheme, randomizedControls } from '../web/generator.js';

const cases = JSON.parse(readFileSync(process.argv[2], 'utf8'));
let bad = 0;
for (const c of cases) {
  const r = solveTheme(c.controls);
  const diffs = [];
  for (const [k, v] of Object.entries(c.hexes)) if (r.hexes[k] !== v) diffs.push(`${k} want ${v} got ${r.hexes[k]}`);
  if (r.elisp !== c.elisp) diffs.push('theme text differs');
  if (JSON.stringify(r.notes) !== JSON.stringify(c.notes)) diffs.push(`notes differ: ${JSON.stringify(c.notes)} vs ${JSON.stringify(r.notes)}`);
  if (r.name !== c.name) diffs.push(`name want ${c.name} got ${r.name}`);
  const rand = randomizedControls(c.controls);
  for (const [k, v] of Object.entries(c.randomized)) if (rand[k] !== v) diffs.push(`randomize ${k} want ${v} got ${rand[k]}`);
  if (diffs.length) { bad++; if (bad <= 5) console.error('MISMATCH', JSON.stringify(c.controls), '\n  ' + diffs.slice(0, 6).join('\n  ')); }
}
console.log(`${cases.length} cases, ${bad} with differences`);
process.exit(bad ? 1 : 0);
