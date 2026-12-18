# Step 2a: walking-leg cards as editable layers

Agreed with the user on the canvas "Navivi UX plan" (boards 5 to 8, 2026-12-17). Step 2 of the UX plan; 2a is the
walking legs. Later parts: 2b place clips, 2c overview and ending, 2d series look ("Vary").

## Why

The team that makes the videos changes the cards on every video (position, size, the whole design) and today has to ask
Claude to edit code, then re-render for hours. The videos are watched by older people, so cards are big, and a series must
not look identical every episode. The fix: Python stops burning the cards into the leg video; the editor shows them as
layers the team moves, resizes, hides and restyles; export lays them over the clean video without rendering the map again.

## Goals

1. Themed projects (`settings.hud` set, the default for new projects): every walking leg is rendered as the map alone
   (map, camera, route line, pins, place-name labels), plus a card file next to it describing each card.
2. Every leg card the leg shows today becomes a timeline item on a card layer, over that leg's clip: next stop
   (`next`), leg figures (`leg_banner`), what is left (`remaining`), progress rail (`leg_rail`), compass, and the user's
   own banners (`custom…`). Hidden cards in the layout stay hidden (no item).
3. In the editor, a card item is selected, moved and resized on the preview and in the overlay side panel that exists
   today (`overlays.tsx`, Inspector: timing, position and size, opacity, comes in). Playing shows the right picture at
   each moment (progress step, compass direction, which stop is next).
4. Moving, resizing or hiding a card asks once: "Change this on all legs?" [This leg] [All legs], with a checkbox
   "Set as default for new videos". All legs = every leg card of that name on the timeline. Default = written to
   `settings.hud.layout` (the same layout the Page layout editor writes), so later renders and new legs start there.
5. A whole-video "Text size" control (Normal, Large, Extra large) in the editor scales every card layer at once.
6. Export: card layers are laid over the clean clips. No map, voice or AI clip is rendered again.
7. A change of a card's look (theme, colors, text size beyond the drawn size) re-draws only the card pictures (Python,
   card renderer, seconds), never the map.

## Non-goals (2a)

- Classic projects (no `settings.hud`): legs stay as today, cards burned in.
- Stop-by photo pauses and street-photo pop-ups on a leg: stay in the clean video for now (they are drawn by the
  page, `stopby_pause.py`). Later step.
- Place clips, the overview, the ending, the intro: 2b and 2c.
- "Vary" and series looks: 2d.
- Editing a card's words or items in the editor: the Page layout editor keeps doing that.

## Approaches considered

- **A. Reuse the card pictures Python draws (chosen by the user).** Python already writes custom banners and the compass
  as pictures per state plus a per-second trace when the page layout is on (`themed_leg.write_banners`,
  `_write_sidecar`), and stop clips already hand their banners to the timeline as picture items
  (`timeline_step._stop_banner_items`). 2a extends both to every leg card. Move, resize, hide and text size are instant;
  a restyle re-draws pictures in seconds. The cards look exactly as today.
- B. Draw the cards live as HTML in the editor: instant restyles, but the Jinja card templates would need a second
  renderer in the editor and the export would have to film HTML; two engines to keep pixel-identical. Possible later on
  top of A.

## What exists and what changes

**Python, leg render.** `route2vdo` passes `sidecar=` to `ThemedLegHud` only when the page layout has sections. Change:
always for themed legs. In sidecar mode `ThemedLegHud.__init__` hides the built-in cards and `write_banners` writes only
`custom` and `compass`. Change: write every shown card in `CARDS` the same way, each with its states:
- `next`: changes with the banner window (which stop or stop-by is next); key the states by window.
- `remaining`, `leg_rail` (and any counter in a custom banner): by walked share, `_REMAINING_STEPS` steps; equal
  pictures are shared (the existing `drawn` dedupe by html).
- `compass`: by heading, as today.
- `leg_banner`: one state.
The trace (`trace`, `heading_trace`, plus the window) must cover every frame the leg writes, including the opening,
arrival and hold frames (the spike found only walking frames recorded; log from `FrameSink.write` and carry the last
state forward). The window (which stop is next) is logged per frame from `show()`; `next` is keyed by it.

**Existing projects (user's decision).** No forced re-render. The clean-leg mode is not part of the finished-leg
fingerprint check for legs already on disk: an old leg keeps its baked cards and plays as before, and has no card items.
A leg switches to clean + card items the next time it renders for its own reasons. A **"Make cards editable"** button
(project level, shown when any leg of a themed project still has baked cards) re-renders those legs on demand, with the
usual time estimate first.

**Python, compose.** `page_compose` lays the banners over the page when sections are on, and over a leg with no
section too (`page_compose.py` ~266); both paths stop for clean legs. With the timeline laying every
leg card, `page_compose` stops drawing leg banners (sections still place the clean leg video on the page). Bump
`COMPOSE_VERSION`.

**Python, timeline.** `timeline_step` adds, per leg clip, one item per card from the card file, on a card layer, the way
`_stop_banner_items` does for stops: name, position and size in the 1080-high frame, anim, the state pictures, what picks
the state (`share` / `heading` / `window`) and the trace (or a path to the card file).

**Editor.** A new overlay kind `card` in `model.Overlay` (or the text-item picture shape stop banners use today; the
builder picks whichever keeps one code path for preview and export), carrying `states`, `by` and the trace. Preview and
`OverlayLayer` pick the picture for the playhead. Selection, drag, resize, the side panel: the existing overlay code.
The "all legs?" prompt and the default checkbox are a small dialog on commit of a move, resize or hide of a `card` item.
Text size: one setting in the timeline (`TimelineData`), applied as a scale to every card item.

**Export.** `toManifest` / the Python exporter must not make one ffmpeg overlay per state (a 3-minute leg has up to ~100
steps per card). Each card becomes one moving picture: its state pictures in order with their durations (concat demuxer
of PNGs with alpha, or one short transparent clip per card), laid over the clip once.

**Restyle.** A sidecar mode (e.g. `redraw_cards <project>`) re-draws the state pictures of every leg from the card files
and the current `settings.hud`, without touching the map. The editor calls it after a theme, color or text-size change
that needs sharper pictures, shows the scaled pictures meanwhile, and swaps in the new ones.

## Checks

- Python: a leg render test (existing leg recorder trace tests) asserts the card file lists every shown card, with states
  and a trace that covers the first and last frame; timeline_step test for the card items; page_compose no longer draws
  leg banners; export test that a card with many states becomes one input.
- Frontend: model tests for picking a state at a time, the all-legs apply, text-size scale; Vitest for the prompt.
- Golden frames: the leg goldens change once (no cards in the clean video); regenerate with `NAVIVI_UPDATE_GOLDENS=1`
  only after the user looks at the diff (repo rule: a refactor needing a golden update stops and asks).
- Real check: render Shirahama, move a card on all legs, export, watch the result.

## Calls made after the builder check (Claude's, the user may overrule)

1. Coordinates: card items are in the finished 1920x1080 frame and sit over the clip as the timeline has it (composed
   when sections are on). Built-in cards placed in a narrower leg frame are converted to page coordinates when written.
2. Progress rail: stepped pictures (fine steps, deduped), the layered walker included. Its automatic shrink when it
   meets `leg_banner` / `remaining` is dropped: the team places cards now.
3. Animation: custom banners keep their `anim` (layout "fade" / "slide" map to the editor's `OverlayAnim` of the same
   name, "none" to none); built-in cards appear at once, as today.
4. "All legs" edits the card items that exist; a card hidden on some legs comes back only through the default layout.
   Hide on all legs with "Set as default" writes `show: false` to the layout.
5. Text size: one value in `settings.hud` (`text_scale`: 1, 1.25, 1.5 for Normal, Large, Extra large), read by the
   editor and by the card redraw. The editor scales at once and asks Python for sharp pictures in the background.
6. Re-renders keep the team's card edits, matched by leg and card name (like the timeline's existing carry-over of looks).

## Left to the builder

Exact JSON field names of the card file and the timeline item; whether the card item is an `Overlay` kind or a text-item
picture; how the trace is stored (inline or path); the ffmpeg recipe for one moving picture per card.
