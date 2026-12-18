# services/vdoprocessing/pydeckrecorder/themed_leg.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/themed_leg.py`, by the name they explain (first line numbers as of the move).

## module

A walking leg's HUD in a themed design: next stop, leg banner, compass, progress rail and what is left.

The cards are drawn as pictures before the walk is recorded (in the sandboxed, script-free renderer, so a style
file never runs in the map page) and swapped into the page as <img> as the numbers change. The classic HUD is
only hidden, so the code that writes to it keeps working.

## _ROOM

Artboard sizes the map's name pills keep clear of (the next-stop card grows with its name: allow for a long one).
[NOTE] next: 144 = a two-line name (the card clamps it there) over the "Previous" row; 104 left a long English
name's card covering its own pin.

## ThemedLegHud.__init__

`leg` and `after`: (km, seconds) of this leg and of every later one. `stopby_glyphs`: what the map pin
of each of the banner's stop-bys shows ("+n"), in banner order. `photo`: the destination's picture file.
`texts`: the destination's name and scripts for text items (cards.waypoint_texts); `kind`: its kind (model.wp_kind), which picks the banners.
`sidecar`: with the page layout on (sections), where the user-made banners are written instead of drawn in the
leg's picture: a section would squeeze or crop them, and they may cross its edge (write_banners).

## ThemedLegHud.places_of

The leg's banner items (text, badge, is stop-by) with the glyph each card shows. `badges`: the start's
and the destination's.

## ThemedLegHud._counters

What each counter source reads with `share` of this leg walked (layout.COUNTER_SOURCES).
`window`: the banner's (before, coming) stop indexes, as the "next" card reads them.

## ThemedLegHud.margins

`top` and `bottom`, the camera's usual clear bands (video px), grown so the route and its pins stay out
from under the wide cards. The compass, narrow and at the side, does not count, nor does a card hud.json puts
in the middle; one put far from its edge takes at most _MAX_BAND of the frame.

## ThemedLegHud.prepare

Draws every picture the walk can show, in one browser pass per size. Blocking: call it off the
event loop.

## ThemedLegHud.write_banners

Draws every shown card (the built-in ones, the user-made banners, the compass) as pictures beside the leg, one per
state (`_states`: next by window, remaining and the rail by walked share in `_REMAINING_STEPS` steps, the compass by
heading), and lists them in `cards_path` (`<clip>.cards.json`: version, frame, cards with `by`, `states`, place and size,
trace). Placed on the 1920x1080 page, built-in cards included (the leg's own frame may be narrower); built-in cards
come in at once, only user-made banners keep their `anim`. A layered rail (bar, walked line, traveller) is laid together per step into one picture (`_draw_rail`).
The old sidecar keeps only the user-made banners and the compass, for `page_compose`.
`trace`: seconds, share, heading and window of every frame the leg writes, from the leg's first frame across the clips a
stop-by pause cuts it into (one card file per leg, named for the first clip; `clip_starts` lists where each clip begins).
`watch` hooks `FrameSink.on_write` to `log_frame` for each frame, so the opening, arrival and hold frames repeat the last state `show` set.

## ThemedLegHud.items

[name, src, left, top, width, height, pad] of every card whose picture or place changed; the rail's
walked layer adds how much of its right side is cut off. `seconds`: how far into the clip, for a user-made
banner that comes in (hud.json "anim"): it adds the cut (None) and the opacity.

## ThemedLegHud.text_scale

`hud["text_scale"]` (the editor's Text size, 1 to 2): the cards written by `write_banners` are drawn this much bigger. It is left out of
`layout.fingerprint`, so a new size redraws pictures (`redraw_cards`) and never re-renders a leg. The card file's `draw` record holds
what `redraw_cards` needs to build the same HUD again.
