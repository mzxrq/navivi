# Themed video cards: themes, layout and your own styles

Themed cards are used by the "whole route first" (course) overview and the walking legs. A project without
`hud.json` renders in the classic look.

## Turn it on: `settings.hud` (older projects: `<project>/hud.json`)

The same keys now live in the project settings (job_config.json `settings.hud`); a project that still has only a `hud.json` is read from it, and the app moves it into the settings when the project is opened and saved.

The app rewrites `job_config.json` on every save, so these settings live in their own file.

```json
{
  "theme": "mine",
  "layout": {
    "title":    { "anchor": "top-left", "x": 16, "y": 14 },
    "modes":    { "show": false },
    "strip":    { "scale": 0.9 },
    "totals":   { "style": "ticket" }
  }
}
```

`theme`: a folder name in `services/addons/builtin/` (`sea`, `mine`), `auto`, or `classic`. Dark colors follow
the project's own light/dark setting. Only `theme` is required.

### Cards

| Name | Where | Style folder | Default place |
|---|---|---|---|
| `title` | overview | `title` | top-left |
| `totals` | overview | `totals` | top-right |
| `modes` | overview | `modes` | top-right, under the totals |
| `strip` | overview | `strip` | bottom-right |
| `notices` | overview | (drawn by the app) | bottom-left |
| `next` | leg | `next` | top-left |
| `leg_banner` | leg | `totals` | bottom-right (this leg's distance and time) |
| `compass` | leg | `compass` | top-right, under the totals |
| `leg_rail` | leg | `leg_rail` | bottom-left, hidden unless shown |
| `remaining` | leg | `totals` | top-right (what is left of the route, with the picture) |
| `outro` | outro | `outro` | the whole frame (no `hud.json` layout entry) |
| `place` | attraction clip | `place` | top-left (600-high frame, like the legs) |

On attraction clips the `place` card replaces the plain place name, in the editor and the export, from the next
render. Renaming the item in the editor shows the new words as plain text until the render after.

### Settings per card

| Field | Value |
|---|---|
| `show` | `true` / `false` |
| `anchor` | `top`, `middle` or `bottom`, then `-left`, `-center` or `-right` |
| `x`, `y` | distance from the anchored edge (from the middle for `center` / `middle`), on a frame 568 high for the overview and 600 high for legs |
| `scale` | 0.5 to 2 |
| `style` | a style file's name without its extension |

`notices` takes `show`, `anchor`, `x` and `y` only. A card never leaves the frame. The strip and the rail shrink
when they would run into the banners or a figures card. Overview stop badges and map name pills keep clear of
the cards wherever you put them. A theme can set its own defaults with a `"layout"` object in `theme.json`.

A bad value is ignored with a warning in the render log; an unreadable file gives the classic look.

## Your own styles

Put a file in `Documents\Navivi\Styles\<style folder>\<name>.html` (or `.svg`), then set `"style": "<name>"`.
Names may use letters, digits, `-` and `_`. A file named `default.html` there replaces the built-in default.
`NAVIVI_STYLES_DIR` points at another folder.

Start by copying the built-in file from `services/addons/builtin/default-cards/<style folder>/default.html`.

Files are [Jinja2](https://jinja.palletsprojects.com/) templates. Place names are escaped for you. Scripts do not
run and nothing but the bundled fonts is loaded (no web or local pictures; draw with HTML, CSS or inline SVG, or
embed a `data:` URI). A file that fails falls back to the built-in style, with a warning.

### Rules

- One element must have `class="card"`; its box is the card's size.
- `class="fit"`: the text shrinks to its box. `class="card grow"` with a `flow` child: the card grows with its text.
- `strip` must have `data-line="x0 x1 y"`: the line the video draws the progress and traveller on, in card px.
- `compass` must keep the ids `hud-compass-pointer`, `hud-compass-letter`, `hud-compass-label`.
- `leg_rail` moves smoothly when its `class="card"` element has `data-rail="x0 x1 y"` (where its line starts
  and ends, and its height, in card px). The file is then drawn three times, by `layer`: `bar` (the whole card),
  `walked` (the same size, nothing behind it, the walked line and whatever sits on it; the video cuts it off at
  the traveller) and `walker` (the traveller alone, centred in a small card; the video slides it along). `share`
  is 0 for all three. Without `data-rail` one picture is drawn per `share`, 300 steps to a leg.

### What a file can use

Every card: `theme` (the colors of `theme.json`, plus `theme.pins`, `theme.mode_colors`), `width`, `height`,
`scene` (the theme's picture), `pattern(name, pale, [[left, right]], height)`, `pin(glyph)` (the map pin's color).
Filters: `words` (break only between words), `units` (small units beside numbers), `g`, `f1`. Built-in artwork:
`{% include "parts/ferry.svg" %}` (also `driving`, `airplane`, `medallion`); macros in `parts/macros.html`.

| Style folder | Variables |
|---|---|
| `title` | `title`, `loop`, `start`, `end`, `stamp` (loop / one way), `route` (the line under the title), `subtitle` (the project's video subtitle, may be "") |
| `totals` | `distance`, `distance_km`, `time`, `distance_label`, `time_label`, `leg` (the compact banner), `clock_large`, `clock_end`, `counting` (what is left, counting down: use `units(counting)` so the digits keep their place), `most_km`, `most_distance`, `most_time` (what it started at), `mode_name`, `mode_color`, `mode_icon` (the leg's travel mode, "" off a leg) |
| `modes` | `modes`: list of `mode`, `color`, `distance`, `time`, `walker`, `icon`, `name` |
| `strip` | `segments`: list of `mode`, `color`, `glyphs`, `place`, `start`, `end` (shares 0 to 1 of the line); `start`, `end` |
| `next` | `glyph`, `name`, `heading`, `previous_label`, `previous_glyph`, `previous` |
| `place` | `glyph`, `name` |
| `compass` | `degrees`, `name` |
| `leg_rail` | `from_glyph`, `to_glyph`, `share` (0 to 1), `vias`: list of (share, glyph), `color`, `icon`, `layer` |
| `outro` | `screens`: list of `badge`, `name`, `description`, `photo` (a data URI or ""), `known`, `km`, `time`, `mode` (the arriving leg's: "walking", "ferry"…, or ""), `mode_name`, `next` (`badge`, `name`, `photo`, `known`, `km`, `time`, `mode`, `mode_name`, or none); `mode_icons` (mode → its picture); `kicker`, `title`, `subtitle`; `distance_label`, `time_label`, `unknown_km`, `unknown_time`, `start_label` and `start_note` (shown on the first place, which no leg arrives at), `next_label`; `left` (photo column width), `keyframes` ((percent, screen) at each end of every hold), `seconds` |

The outro file is a whole animated page, 600 high: it is animated by CSS animations lasting `seconds` that follow `keyframes` (the video code pauses them all and sets their time). Each `class="desc"` text must sit in an element with `data-screen="N"` inside an element with `class="about"`: the video code grows the text from three lines up to seven and sets `--h-N` (the box's height for screen N) on `.about`. `body.bare` must hide everything but the background.

## Your own picture

The picture on the totals card and the outro comes with the theme. A project can show another one:

```json
{ "theme": "sea", "scene": "katsuragi" }
```

A photo works too (`.jpg`, `.jpeg`, `.png` or `.webp`): name a file in the project folder, or give its full path
(write backslashes twice, or use `/`):

```json
{ "theme": "mine", "scene": "kada.jpg" }
```

It is cropped from its middle to the 110 x 76 canvas below, so keep the subject near the centre, a little to the left.

`katsuragi` is built in. For your own, put `<name>.svg` in `Documents\Navivi\Styles\scene\` and name it in
`hud.json`; a file there wins over a built-in one of the same name. Draw on a 110 x 76 canvas: either bare SVG shapes,
or a whole `<svg width="110" height="76" viewBox="0 0 110 76">`. The totals card rounds off the left side and covers
everything right of about 95 with its panel. Light and dark projects show the same picture. A missing file gives the
theme's own picture, with a warning in the render log.

A picture name can bring two more drawings, both optional, under the same two folders as above:
`pattern\<name>.svg` replaces the theme's pattern (same format as a theme's `pattern.svg`), and
A theme with `washi_top`, `washi_bottom`, `washi_ink` (the waves) and `washi_accent` (the stop circle, divider and ferry pill) colors ("mine") draws the scroll outro on plain paper with a faint wave band instead of the sea. `backdrop\<name>.svg` replaces either background (one `<svg>` filling a frame 600 high, drawn for
light projects). The theme's colors do not change. `katsuragi` has both.

## Names on the strip

Each stretch of the strip is labelled with one of its stops. Give your own words, or `""` for none, by the numbers
in its circle:

```json
{ "theme": "mine", "names": { "1-3": "", "4-11": "友ヶ島" } }
```

## A new theme

Copy a folder in `services/addons/builtin/`: `theme.json` (colors, optional `layout`), `scene.svg`,
`scene_dark.svg`, `pattern.svg`.

## Decorating a banner of your own (Page layout)

**Page layout > a banner > Import HTML decoration** draws your HTML file behind the banner's items. The banner's
panel, edge and shadow are then off, so whatever your file does not draw is see-through. Fill, outline and shadow
under **Paint** can turn them back on.

- Size: your page is exactly the banner's box, in pixels of a 600-high frame (a banner a quarter of the frame wide is
  about 267 px). Use `%` so it fits when you resize the banner.
- Leave `html` and `body` without a background to keep it transparent.
- Put everything in the one file: inline `<style>`, inline SVG, `data:` images. Scripts do not run and nothing is
  loaded from the internet or from other files.
- At most 100 KB. The file is copied into the project, so import it again after you edit it.
- The banner's shape clips your HTML too.

```html
<style>
  .band { position: absolute; left: 0; right: 0; bottom: 0; height: 30%;
          background: linear-gradient(90deg, #e8443a, #f5a623); }
</style>
<div class="band"></div>
```
