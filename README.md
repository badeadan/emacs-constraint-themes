# Constraint Theme Tuner

Generates Emacs themes from a background color and a few tuning controls. The
background and the controls set the character of the palette. The syntax colors
are then computed, and every text color is checked against [WCAG
2](https://en.wikipedia.org/wiki/Web_Content_Accessibility_Guidelines) contrast
ratios on the final sRGB values. It works for light and dark backgrounds, and also
for blue, green or any other color. Backgrounds in the middle of the lightness
range are the exception: the usual contrast cannot be reached on them, so the
contrast targets are lowered and a note says so (see [Reading the
notes](#reading-the-notes)).

There are three front ends for the same generator: a static web page, a local
browser tuner, and an Emacs buffer. The same controls and the same seed give the
same theme in all three.

![constraint-navy-green](images/example-navy.svg)

## Quick start

Pick one of the three front ends. The web page needs no installation:
<https://badeadan.github.io/emacs-constraint-themes/>. For the other two, clone
the repository:

```sh
git clone https://github.com/badeadan/emacs-constraint-themes.git
cd emacs-constraint-themes
```

**Local browser tuner**

Needs [uv](https://docs.astral.sh/uv/) (it installs the one Python dependency,
`colour-science`, by itself).

```sh
uv run constraint_theme.py
```

Opens http://127.0.0.1:8123/. Pick a background (a color picker, or presets named
White, Paper, Ice, Mint, Black, Charcoal, Navy, Forest, Plum, Teal), move the
sliders, press **Re-run solver**. The page does not update while you drag; it
regenerates when you press the button. **Randomize within constraints** sets a
new seed, every generated theme goes into a history with a restore button, and
**Accept, write Elisp, exit** writes the theme file and stops the server.

Set `THEME_UI_PORT` (default 8123) to change the port, and `THEME_UI_OUTPUT` to
write to a fixed output file. The server accepts POST requests only from its own
page (it checks the Host and Origin headers), so another website cannot make it
write files.

**Emacs**

Needs [vui.el](https://github.com/d12frosted/vui.el) on the `load-path`.

```elisp
(add-to-list 'load-path "/path/to/emacs-constraint-themes/emacs")
(require 'constraint-tuner)
```

`M-x constraint-tuner` opens a controls buffer and a preview buffer side by side.
The preview updates on every change and shows real Emacs text.

- **Sliders:** click a bar, use the `-`/`+` buttons, or put point on a bar and
  press `<left>`/`<right>` (1) or `S-<left>`/`S-<right>` (10).
- **Background:** type a hex color, use the `pick…` button, or choose a preset.
- **Randomize** and **Pin** add entries to the history; each entry has a restore
  button. **Reset** returns to the defaults and leaves the history alone.
- **Save** writes the theme file and keeps the tuner running.
- **Quit**, `C-c C-q`, or `q` in the preview closes both buffers. Killing the
  controls buffer (`C-x k`) or closing its window (`C-x 0`) also closes the preview.

**Static web page**

`web/index.html` is the same tuner as a static page. It needs no backend: the
generator runs in JavaScript in your browser, and the preview updates while you
drag a slider. **Download .el** saves the theme file, **Copy theme** copies its
source, and **Copy link** copies a URL that reproduces the settings. History is
kept in the browser's local storage. There is no Apply to Emacs button, since a
web page cannot reach your Emacs; save the file and load it as described below.

To try it locally, serve the folder and open it:

```sh
# Python
cd web && python3 -m http.server 8000     # then open http://127.0.0.1:8000/

# Node.js
npx http-server web -p 8000               # then open http://127.0.0.1:8000/
# or
npx serve web                             # prints the address it listens on
```

Any other static file server works too. Opening `index.html` as a file does not
work, because browsers block ES modules from `file://` URLs.

To publish it on GitHub Pages, open the repository's Settings, choose Pages, and
set the source to "GitHub Actions". The workflow in
`.github/workflows/pages.yml` then publishes the `web/` folder on every push to
`main`. No release is needed.

**Using the result**

The Emacs tuner and the local browser tuner have an **Apply to Emacs** button
that loads the theme into a running Emacs so you can see it in your own windows
(see [Apply to Emacs](#apply-to-emacs)). All three front ends can write the theme
to a file. To use a saved theme, put the file on `custom-theme-load-path` and
load it by name:

```elisp
(load-theme 'constraint-cream-indigo t)
```

The file must be called `<theme name>-theme.el`. The static page names the
download that way. The local browser tuner writes to the current directory.
Setting `THEME_UI_OUTPUT` changes its file name, so a theme saved that way will
not load by name until you rename the file.

## Ready-made themes

[`examples/`](examples/README.md) holds 17 generated themes with previews: four
light, five dark, and unconventional, funky and retro ones. To use one without
running the generator, put the folder on `custom-theme-load-path` and load it:

```elisp
(add-to-list 'custom-theme-load-path "/path/to/emacs-constraint-themes/examples/")
(load-theme 'constraint-navy-green t)
```

## Gallery

Each image is a preview of a theme made by the generator. The text above it lists
the settings that differ from the defaults.

### Paper

Background `#f6f1e7`, accent hue 285.

![constraint-cream-indigo](images/example-paper.svg)

### Ice

Background `#e8eef5`, accent hue 205, hue spread 45, colorfulness 35.

![constraint-mist-cyan](images/example-ice.svg)

### Navy

Background `#14213d`, accent hue 150, hue spread 45.

![constraint-navy-green](images/example-navy.svg)

### Charcoal

Background `#1c1c1c`, accent hue 40, colorfulness 55, chrome 60.

![constraint-charcoal-orange](images/example-charcoal.svg)

### Forest

Background `#12261c`, accent hue 95, hue spread 30.

![constraint-forest-amber](images/example-forest.svg)

### Plum

Background `#2a1a33`, accent hue 335, hue spread 40, chrome 70.

![constraint-grape-magenta-tinted](images/example-plum.svg)

## The controls

Defaults: background `#f1f3f4`, accent hue 285, hue spread 35, colorfulness 45,
depth 50, chrome 36, comment dimness 50, seed 1.

| Control | Range | Changes |
|---|---|---|
| [Background](#background) | any `#rrggbb` | mode, contrast targets, all surfaces |
| [Accent hue](#accent-hue) | 0 to 359 | which hue the palette is built around |
| [Hue spread](#hue-spread) | 0 to 100 | how many different hues the syntax uses |
| [Colorfulness](#colorfulness) | 0 to 100 | how saturated the syntax colors are |
| [Depth](#depth) | 0 to 100 | how much the syntax colors differ from the background in lightness |
| [Chrome](#chrome) | 0 to 100 | how visible the selection, highlight and mode-line are |
| [Comment dimness](#comment-dimness) | 0 to 100 | how much comments and line numbers fade |
| [Seed](#seed) | 0 to 10,000,000 | small random variations |

Each control changes one thing: the first four and Depth change the syntax
colors, Chrome changes the interface surfaces, and Comment dimness changes
secondary text. Every contrast check still passes at any setting.

Hue angles are [OKLCH](https://en.wikipedia.org/wiki/Oklab_color_space) degrees,
not HSL: 0 is pink-red, 90 is yellow, 145 is green, 240 is blue, 330 is purple.
The examples below use the Navy background (`#14213d`) with accent hue 150, and
all other controls at their defaults, so only the named control changes. Every
front end shows a description of each control: on hover in the browsers, as a
help-echo in Emacs.

### Background

The one fixed input. It is never modified. The following are derived from it:

- **Mode.** Dark when white text would contrast more than black, otherwise light.
- **Contrast targets.** Body text targets about 10:1 and syntax colors 4.5:1.
- **Surfaces.** On a near-gray background the surfaces get a slight cool tint. On
  a strongly colored background they keep the background's own hue.

On a strongly colored background, syntax hues are pushed at least 40 degrees away
from the background hue so they stay distinguishable from it. In the image below
the accent hue (250) is close to the blue background, and the keyword is still
cyan.

![Blue background](images/example-colored-bg.svg)

A background in the middle of the lightness range, like the gray below, cannot
reach the usual contrast with any text color. The targets are lowered (body text
about 4.5:1, syntax 3:1) and the syntax colors become dark and nearly neutral.
The notes list this. Prefer a lighter or darker background for colorful syntax.

![Mid-tone background](images/example-mid-tone.svg)

### Accent hue

The hue of the keyword color. Every other syntax hue is at a fixed offset from
it, so this control rotates the whole palette.

![Accent hue sweep](images/sweep-accent-hue.svg)

Set it first. Keep Hue spread low if you want all syntax colors close to this
hue.

### Hue spread

How far apart the syntax hue families sit: about 45 degrees of total range at 0,
about 255 degrees at 100. It changes only hues, not lightness or chroma.

At 0 every role stays within hues 130 to 170 (name adjective "mono"). At 100 the
name adjective is "prismatic".

![Hue spread sweep](images/sweep-hue-spread.svg)

If a note says two roles are hard to tell apart, raise this.

### Colorfulness

The overall chroma (saturation) of the syntax colors, from about 3 to 13 on
average. The most saturated role reaches about 18 at 100. Lightness and hues stay
the same.

![Colorfulness sweep](images/sweep-colorfulness.svg)

Low values give a low-saturation, almost monochrome theme. High values give a
vivid one; combined with a high Hue spread they give the
[colorful "candy" look](#the-colorful-candy-look).

### Depth

How much the syntax colors differ from the background in lightness. Every setting
keeps at least 4.5:1 against the background; Depth moves the colors within the
range above that minimum.

Keyword contrast against the background is 5.5:1 at 0 (name adjective "soft"),
7.0:1 at 50 (default) and 11.6:1 at 100 ("deep"). On dark backgrounds higher
values mean brighter colors, on light backgrounds darker ones.

![Depth 0 versus 100](images/compare-depth.svg)

Lower it for a low-contrast, pastel-like theme; raise it for high-contrast
syntax. On mid-tone backgrounds the range is smaller.

### Chrome

How visible the interface surfaces are: the selection, the highlighted line
(`hl-line`) and the mode-line. It changes how far they step away from the
background, and how much of the keyword hue they take on. It does not change the
background you picked or any syntax color.

In the example, the selection (`bg-active`) is `#1b2845` at 0, nearly the
background, and `#0d504e` at 100, clearly lighter and tinted green from the
keyword color.

![Chrome 0 versus 100](images/compare-chrome.svg)

Lower it for a low-contrast interface; raise it when you want to find the region
and mode-line at a glance, or want the accent color in the interface.

### Comment dimness

How far comments, line numbers and other secondary text fade from the main text.
Comments must still reach 4.5:1 against the background, so 100 is the dimmest value
that passes the check.

Comment contrast against the background is 8.6:1 at 0, 5.6:1 at 50 (default) and
4.6:1 at 100. At 100, line numbers and other subtle text drop to 3.1:1.

![Comment dimness 0 versus 100](images/compare-comment-dimness.svg)

Raise it to make code stand out from comments; lower it if you read a lot of
comments or documentation strings.

### Seed

Fixes the small random variations: a few degrees of hue, a little lightness and a
little chroma for each role. The same seed and settings always give the same
theme. The seed is not part of the theme name, so two themes that differ only
in the seed have the same name. Rename the file (and the theme) if you keep both.

![Seed sweep](images/sweep-seed.svg)

**Randomize** sets a new seed and also changes Accent hue by up to 40 degrees,
Hue spread by up to 25 and Depth by up to 15. The other controls keep their
values.

## Recipes

Settings that are not listed stay at their defaults.

- **A calm dark theme.** Background `#1c1c1c`, accent hue 210, hue spread 45,
  colorfulness 30. Gives a low-saturation cyan theme.
- **Match a brand or terminal background.** Enter the exact hex color and leave
  everything else alone. A background of `#0b3d91` gives a dark theme with
  light syntax colors. Then adjust Accent hue.
- **More color, but still calm.** Raise Colorfulness and keep Hue spread at 45 or
  lower, so the colors stay in one family. Navy with accent hue 150,
  colorfulness 70, hue spread 40 gives `constraint-navy-green-vivid`.
- **A soft light theme.** Background `#ffffff`, accent hue 250, depth 15, chrome
  15 gives `constraint-white-azure-soft`.
- **Two roles look alike.** See the next section.

## Reading the notes

Notes appear under the palette when a goal cannot be met. The theme is still
usable; the note says what is weaker than usual.

| Note | Cause | Fix |
|---|---|---|
| "keyword and function are hard to tell apart (difference 5.6, want 6 or more)" | Two neighbouring roles have an [OKLab](https://en.wikipedia.org/wiki/Oklab_color_space) distance below 6. Example: background `#e8eef5`, accent hue 205, hue spread 30, colorfulness 35. | Raise Hue spread (45 clears it on that example) or Colorfulness. |
| "This background allows at most about 4.5:1 for body text" | The background is too mid-tone for 7:1 text. | Pick a lighter or darker background. |
| "Mid-tone background: syntax and diagnostic colors are held to 3:1" | Same cause; the syntax target drops from 4.5:1 to 3:1. | Same. |
| "Mid-tone background: only very dark (or very light) syntax colors reach 3:1" | Even 3:1 needs near-black or near-white. | Same. |

The contrast numbers next to the colors are
[WCAG 2 contrast ratios](https://www.w3.org/WAI/WCAG21/Understanding/contrast-minimum)
of the final hex colors, each against the background it is shown on.

## The colorful "candy" look

Many hues at similar lightness and high chroma give a bright, multicolored look.
Some people like it. Hue spread 100 and colorfulness 100 on Navy produce it, and
the contrast checks still pass.

![Candy look](images/example-candy.svg)

To tone it down, lower Hue spread first (fewer hue families), then Colorfulness,
then Depth (colors closer to the background look softer).

## Apply to Emacs

**Apply to Emacs** and **Revert Emacs theme** work the same in the local browser
tuner and the Emacs tuner. The static page has neither, because a web page cannot
reach your Emacs.

- **Apply** disables every theme that is currently enabled, then loads the
  generated theme with `load-theme`. The theme file is written to a temporary
  folder and that folder is put first on `custom-theme-load-path`.
- **Revert** disables all themes and re-enables the ones that were active before
  the first Apply. The two tuners share this memory, so you can apply from one
  and revert from the other.
- The Emacs tuner runs inside Emacs, so it needs nothing more. The local browser
  tuner talks to Emacs through `emacsclient`, so `emacsclient` must be on your
  `PATH` and Emacs must be running a server (`M-x server-start`, or
  `(server-start)` in your config). Without them the button reports an error and
  nothing changes.
- In the browser, Apply uses the last generated theme, not slider changes you
  have not submitted.
- If you use the `agent-shell` package, the Emacs tuner also rebuilds its header
  after a theme change, because that package caches the colors. Nothing else
  depends on it.

## How a theme is built

1. The mode and the contrast targets are derived from the background.
2. The six syntax roles (keyword, function, type, string, constant, number) are
   placed in OKLCH by formula from the controls. Error, warning and success have
   fixed hues.
3. A contrast pass moves each role's lightness away from its background until the
   ratio is met. Neighbouring roles closer than 6 in OKLab produce a note.
4. Over 130 faces are generated: core UI, font-lock, completion UIs, dired,
   diff, org and magit.
5. The theme name is `constraint-<background>-<accent>[-<adjective>]`.
   - The background word depends on the background's OKLCH lightness (L, 0 to
     100), chroma (C) and hue:
     - C below 0.5 (neutral): black (L below 10), charcoal (below 40), gray
       (below 75), silver (below 97), white.
     - C of 8 or more (strongly colored): the hue name, such as `orange`.
     - Otherwise a tinted background gets a word for its hue, one set for dark
       themes and one for light themes:

       | Hue | red | orange | amber | lime | green | teal | cyan | azure | blue | indigo | violet | magenta |
       |---|---|---|---|---|---|---|---|---|---|---|---|---|
       | Dark | wine | cocoa | olive | moss | forest | pine | lagoon | denim | navy | midnight | grape | plum |
       | Light | rose | peach | cream | sage | mint | aqua | ice | mist | periwinkle | lavender | lilac | blush |

   - The accent is the nearest of the twelve hue names (red, orange, amber, lime,
     green, teal, cyan, azure, blue, indigo, violet, magenta) for the accent hue.
   - The adjective is the first match in this order: prismatic (hue spread 70 or
     more), vivid (colorfulness 70 or more), muted (colorfulness 20 or less),
     mono (hue spread 12 or less), deep (depth 75 or more), soft (depth 25 or
     less), tinted (chrome 70 or more). If none matches, it is left out.

## Project layout

```
constraint_theme.py          generator (source of truth) and local browser tuner
emacs/                       Emacs port of the generator, and the Emacs tuner
  constraint-theme.el          generator
  constraint-theme-faces.el    face table (generated)
  constraint-tuner.el          tuner UI
  parity_check.el              Emacs side of the comparison test
web/                         static page (index.html, app.js, generator.js, style.css)
  faces.js, data.js            generated from the Python file
examples/                    ready-made themes and their previews (generated)
images/                      README pictures (generated)
tools/                       scripts that generate or check the files above
.github/workflows/pages.yml  publishes web/ to GitHub Pages
```

The Python file is the source of truth. The elisp and JavaScript generators are
ports of it, written to give the same output for the same controls.

## Development

Run the scripts from the project root.

- `uv run tools/export_faces_to_elisp.py` regenerates
  `emacs/constraint-theme-faces.el` from the `FACES` table in
  `constraint_theme.py`. Run it after changing faces.
- `uv run tools/export_site_data.py` regenerates `web/faces.js` and `web/data.js`
  (face table, control texts, presets, preview markup) from the Python file. Run
  it after changing any of those.
- `uv run tools/make_readme_examples.py` regenerates the SVG files in `images/`
  from the generator. Run it after changing the generator, so the README colors
  stay true.
- `uv run tools/make_examples.py` regenerates the themes, previews and README in
  `examples/`. The list of themes and their settings is at the top of the script.
- `uv run tools/parity_check.py [count]` generates random controls in Python,
  solves them in Python and in elisp (`emacs/parity_check.el` runs the Emacs
  side), and compares hex colors, theme text, notes, names and Randomize results.
  It needs `emacs` on the `PATH`.
- `uv run tools/parity_check_js.py [count]` does the same comparison for the
  JavaScript generator in `web/generator.js`. It needs `node`.
- Changing the generator means changing all three implementations, then running
  both parity checks.

## License and credits

MIT, see [LICENSE](LICENSE).

The palette math uses the
[OKLab and OKLCH color spaces](https://bottosson.github.io/posts/oklab/) by
Björn Ottosson ([Wikipedia](https://en.wikipedia.org/wiki/Oklab_color_space)).
Contrast ratios follow the
[WCAG 2 formula](https://www.w3.org/WAI/WCAG21/Understanding/contrast-minimum)
published by the W3C
([Wikipedia](https://en.wikipedia.org/wiki/Web_Content_Accessibility_Guidelines)).
The Python generator uses the `colour-science` package for color conversions.
