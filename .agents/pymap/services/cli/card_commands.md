# services/cli/card_commands.py

## redraw_cards

{"job_config": path}: draws every clean leg's card pictures again from `<leg>.cards.json` and the project's current `settings.hud`
(theme colors, `text_scale`), without the map or ffmpeg. The leg's HUD is rebuilt from the card file's `draw` record
(what `ThemedLegHud.__init__` and `prepare` were given: figures, stop-by glyphs, places, vias, windows, headings, heights),
then `prepare` runs as in a render, so the drawing code is the render's own. The share and heading keys come from the old
file's state keys, so the same state files are written under the same names; x, y and anim of each card stay as the leg wrote them
(the team's moves live in the timeline), width and height follow the new scale. Trace and `clip_starts` are put back first
because `prepare` rewrites the file. Files without `draw` (rendered before this) are skipped.
A theme set to "auto" keeps the theme the leg was rendered with: auto depends on the whole route's modes, which the file does not hold.
A later "card options" step (style settings) adds its values to `hud` the same way `text_scale` does.
Labels are the project's language now (`JobConfigManager` is opened first), not the language at render time.
