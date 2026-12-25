# Data add-ons: theme, card-style, storyboard, component

Data add-ons are files only: no `entry`, no code, no confirmation to install, work as soon as the folder is in place. Changing a file takes effect on the
next render (the files are read fresh; a card add-on's `renderVersion` is part of the render fingerprint, so raise it when you change a design to remake finished clips).

## theme

A theme is the colors and artwork of the themed cards. Layout of the folder:

```
my-theme/
  addon.json        {"id": "harbor", "name": "Harbor", "version": "1.0.0", "api": 1, "kind": "theme"}
  theme.json
  pattern.svg
  scene.svg
  scene_dark.svg
```

`theme.json` (see `services/addons/builtin/sea/theme.json`, the model reads it in `services/hudtheme/model.py`):

- `colors`: `ink accent gold pattern_dark pale pattern_pale muted soft primary start end hill water sky sunset paper clock panel closed edge label line walker icon road` (hex strings).
- `mode_colors`: `walking ferry driving airplane`.
- `dark`: `{"colors": {...}, "mode_colors": {...}}` laid over the above when the project is dark.
- `cards/` (optional folder): the theme's own card designs, `<card>/default.html` as in `card-style`; they replace the built-in ones while the theme is on (a `card-style` add-on or the user's Styles still wins).
- `layout` (optional): the theme's own default card positions (see `docs/themed-card-styles.md`).
- `font` (optional): a `.ttf` / `.otf` inside the folder, used by every card of the theme (map name pills keep the app's font).
- `number_font` (optional): a `.ttf` / `.otf` inside the folder for the figures (`.num`: counters, stop numbers, card values); the rest of the text keeps `font`.
- `pins` (optional): `{ "start": "#rrggbb", "end": …, "stopby": … }`, the colors of those pins on the map and of their circles on the cards. A pin color the project sets itself wins.
- `layout.place.anim`: `"wipe"` uncovers the stop name card left to right and covers it again at the end (only this card has it).
- `room` (optional): `{ "next": [width, height], … }`, the size of the theme's own leg cards (`next`, `remaining`, `leg_banner`, `compass`) on the 600-high frame, so the map's name pills keep clear of them.
- `layout.navilayout.json` (optional file): a Page layout template, copied into a project the first time the theme is picked there with no banners of its own. With `"replace_legs": true` inside its `hud`, picking the theme always swaps the project's walking-leg banners for the leg cards in that `hud.layout`; banners of the stops, overview and ending stay.

A folder without `theme.json` is not a theme. A theme add-on with a built-in id (`sea`, `mine`) replaces it. A project picks it with `"theme": "<id>"` in its `hud.json`.
The simplest way to start is to copy `services/addons/builtin/sea/` and change the colors; `tests/addons/test_hud_addons.py` does exactly that.

## card-style

A card style is the HTML or SVG of one kind of card, in the same layout as the built-in `services/addons/builtin/default-cards/`:

```
my-cards/
  addon.json        {"id": "ribbons", "name": "Ribbons", "version": "1.0.0", "api": 1, "kind": "card-style"}
  title/ribbon.html
```

`<card>/<style>.html|.svg`, where the card is `title`, `totals`, `modes`, `strip`, `next`, `place`, `compass`, `leg_rail`, `outro`...; the style name uses letters, digits, `-` and `_`.
A project selects it with `"style": "ribbon"` for that card in `hud.json`. Files are Jinja2 templates in a sandbox (scripts off, network blocked);
the rules (one `class="card"` element, required ids for `strip` and `compass`) and the variables each card receives are in `docs/themed-card-styles.md`. Lookup order for a file:
card-style add-ons, then the user's `Documents/Navivi/Styles`, then the built-in designs (the `default-cards` add-on, which therefore ranks below Styles). A broken file falls back to the built-in default with a warning in the render log.
Minimal working file (the one the tests use): `<div class="card">{{ title }}</div>`.

## storyboard

A storyboard is the beats and flags of an overview style (`walk`, `map`, `course`). The add-on's `id` is the style name; a project selects it with `settings.overview_style`.

```
quiet-course/
  addon.json        {"id": "quiet-course", "name": "Quiet course", "version": "1.0.0", "api": 1, "kind": "storyboard"}
  storyboard.json
```

`storyboard.json` has the same keys as `services/addons/builtin/{walk,map,course}/storyboard.json` (the fields of the `Storyboard` dataclass in
`services/vdoprocessing/storyboard.py`, which documents each one): `name`, the on/off flags (`passby_stopbys`, `cards_stay`, `traced_route`, `cluster_zoom`...),
`arrival_slow_seconds`, `ending_pin_shape`, `sub_course_slot`, `cluster_min_stops`, and `timings` (seconds). Every key is required except
`stop_card_spotlight`. A file with a missing or unknown key (or a bad value) is ignored with a warning and the built-in storyboard is used. An add-on with a built-in id (`course`)
replaces it. Only the keys are checked, not their types.

Working example: `docs/addons/examples/quiet-course/`, a copy of the course storyboard with `cards_stay` off, loaded by
`tests/addons/test_storyboard_addons.py::test_the_documented_example_storyboard_works`.

## component

A component is one kind of item a user can put inside a HUD banner (Project settings > Page layout > a banner > Edit items). Data only, like the others.

```
gauge/
  addon.json        {"id": "gauge", "name": "Gauge", "version": "1.0.0", "api": 1, "kind": "component",
                     "settings": {"color": {"type": "text", "default": "#ffffff", "label": "Color"}}}
  component.json    {"label": "Gauge", "width": 0.4, "height": 0.6}
  component.html
```

- `component.json`: `label` (the button in the editor) and the item's default `width` / `height`, fractions (0.02 to 1) of the banner.
- `settings` in `addon.json` are the item's own settings (same types and form as a voice add-on's). Each item keeps its own values in `hud.json`
  (`layout.custom1.items[].settings`); a missing or bad value falls back to the default.
- `component.html` is a Jinja2 snippet in the same sandbox as a card style (scripts off, network blocked), not a whole card: no `class="card"` needed.
  It fills the item's box. Variables: `width` and `height` (the box, px on the leg artboard), `settings`, `theme` (the theme's colors),
  `pin(glyph)` (a stop number's map pin color) and `values`: `values.glyph` (the destination's number) and the banner's figures by source
  (`distance_left`, `distance_walked`, `time_left`, `route_distance_left`, `route_time_left` (the whole route's), `stop_count`, `elevation`, `leg_distance`, `leg_time`, `next_stop`, `prev_stop`, `time_elapsed`, `progress` (0 to 100), `heading` (the letter), `heading_degrees`,
  `elevation_points` ("x,y" pairs in 0..1, y up), as text; plus `values.prev_glyph`, the stop before the one coming; `elevation` only when the leg has heights).
- Built in (`services/addons/builtin/`, copy one to start): `compass-dial`, `progress-bar`, `hud-icon`, `elevation-chart`. The heading is the one the leg starts on.
- The item type is `component:<id>`. An add-on that is gone, or a file that fails, leaves the item out with a warning in the render log;
  the render goes on. Changing a file re-renders the legs (the folder is part of the HUD fingerprint).
- With the page layout on, a banner is drawn once per leg, so `values` are the leg's starting figures (see the page layout plan).
- Tests: `tests/addons/test_component_addons.py`.
