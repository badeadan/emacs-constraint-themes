# Ready-made themes

Each theme is a generated file. To use one, put this folder on
`custom-theme-load-path` and load the theme by name:

```elisp
(add-to-list 'custom-theme-load-path "/path/to/emacs-themes/examples/")
(load-theme 'constraint-navy-green t)
```

Or copy a single `<name>-theme.el` file into a folder that is already on the
path. All themes were generated with seed 1; the settings listed under each
preview are the ones that differ from the defaults. Enter them in a tuner to
adjust a theme. `tools/make_examples.py` regenerates this folder.

## Light

### Paper

`constraint-cream-indigo`. Warm off-white, indigo keywords. Background `#f6f1e7`, accent hue 285.

![constraint-cream-indigo](constraint-cream-indigo.svg)

### Mist

`constraint-mist-cyan`. Cool blue-gray, cyan keywords. Background `#e8eef5`, accent hue 205, hue spread 45, colorfulness 35.

![constraint-mist-cyan](constraint-mist-cyan.svg)

### White

`constraint-white-azure`. Pure white, azure keywords. Background `#ffffff`, accent hue 250.

![constraint-white-azure](constraint-white-azure.svg)

### Sakura

`constraint-rose-magenta`. Pale pink, magenta keywords. Background `#fbeef0`, accent hue 350, hue spread 40.

![constraint-rose-magenta](constraint-rose-magenta.svg)

## Dark

### Charcoal

`constraint-charcoal-orange`. Neutral dark gray, orange keywords. Background `#1c1c1c`, accent hue 40, colorfulness 55, chrome 60.

![constraint-charcoal-orange](constraint-charcoal-orange.svg)

### Black

`constraint-black-teal`. Pure black, teal keywords. Background `#000000`, accent hue 200, hue spread 45.

![constraint-black-teal](constraint-black-teal.svg)

### Navy

`constraint-navy-green`. Deep blue, green keywords. Background `#14213d`, accent hue 150, hue spread 45.

![constraint-navy-green](constraint-navy-green.svg)

### Cocoa

`constraint-cocoa-orange`. Dark brown, orange keywords. Background `#2a1e17`, accent hue 60, hue spread 35.

![constraint-cocoa-orange](constraint-cocoa-orange.svg)

### Moss

`constraint-moss-amber`. Dark olive green, amber keywords. Background `#1f2a1a`, accent hue 95, hue spread 30.

![constraint-moss-amber](constraint-moss-amber.svg)

## Unconventional

### Pine

`constraint-forest-red`. Dark pine green with red keywords. Background `#0f2a1d`, accent hue 25, hue spread 45, colorfulness 60.

![constraint-forest-red](constraint-forest-red.svg)

### Indigo night

`constraint-midnight-indigo-prismatic`. Dark indigo with a wide range of hues. Background `#1c1a3d`, accent hue 285, hue spread 70, colorfulness 55, chrome 55.

![constraint-midnight-indigo-prismatic](constraint-midnight-indigo-prismatic.svg)

## Funky

### Christmas red

`constraint-red-lime`. Red background, lime and gold text. Background `#8b1220`, accent hue 130, hue spread 30, colorfulness 60, chrome 60.

![constraint-red-lime](constraint-red-lime.svg)

### Unicorn

`constraint-magenta-red-prismatic`. Magenta background, pastel rainbow text. Background `#8f1068`, accent hue 20, hue spread 100, colorfulness 100, depth 25, chrome 60.

![constraint-magenta-red-prismatic](constraint-magenta-red-prismatic.svg)

### Extreme candy

`constraint-black-violet-prismatic`. Black background, every hue at full colorfulness. Background `#000000`, accent hue 320, hue spread 100, colorfulness 100, depth 85, chrome 100.

![constraint-black-violet-prismatic](constraint-black-violet-prismatic.svg)

## Retro

### CRT green (deep)

`constraint-green-orange-prismatic`. Deep green screen, light text. Background `#0a5a22`, accent hue 60, hue spread 80, colorfulness 80, depth 20.

![constraint-green-orange-prismatic](constraint-green-orange-prismatic.svg)

### CRT green (bright)

`constraint-green-red-prismatic`. Bright green screen, dark text. Background `#4cd964`, accent hue 20, hue spread 100, colorfulness 100, depth 0.

![constraint-green-red-prismatic](constraint-green-red-prismatic.svg)

### CRT orange

`constraint-orange-azure-prismatic`. Bright orange screen, dark text. Background `#ff9a1f`, accent hue 250, hue spread 80, colorfulness 70, depth 0.

![constraint-orange-azure-prismatic](constraint-orange-azure-prismatic.svg)
