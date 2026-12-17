# services/hudtheme/components.py

Notes moved out of `services/hudtheme/components.py`, by the name they explain (first line numbers as of the move).

## module

Banner items that come from "component" add-ons (docs/addons/component.md): data only, no code.

An add-on folder holds `component.html` (a Jinja snippet, sandboxed like a card style) and `component.json`
(`label`, default `width` / `height` as fractions of the banner). Its `addon.json` `settings` are the item's own
settings: each item stores its values in `layout.custom…items[].settings`, bad ones fall back to the defaults.
An item's type is `component:<addon id>`.

## render

The component's HTML for an item `box` px big, or nothing (with a warning) when it is gone or broken.
`values`: what the banner knows (the stop's glyph and the counters' text, by source).
