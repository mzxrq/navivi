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

Draws each user-made banner as pictures beside the leg (one per figure it shows, as `prepare` does for the
cards) and lists them in the sidecar with where they go; `page_compose` lays them over the composed frame, the
picture changing with `trace` (the walked share at each moment, written by write_trace).

## ThemedLegHud.items

[name, src, left, top, width, height, pad] of every card whose picture or place changed; the rail's
walked layer adds how much of its right side is cut off. `seconds`: how far into the clip, for a user-made
banner that comes in (hud.json "anim"): it adds the cut (None) and the opacity.
