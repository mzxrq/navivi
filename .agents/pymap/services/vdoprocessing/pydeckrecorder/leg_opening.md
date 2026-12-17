# services/vdoprocessing/pydeckrecorder/leg_opening.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/leg_opening.py`, by the name they explain (first line numbers as of the move).

## play_opening.from_view

Warm-up: jump straight to the pure top-down frame (t=0)
and give Mapbox real time to fetch tiles at that much
lower zoom (`topdown_zoom` vs. the `follow_zoom` used
for the whole rest of the leg) before the eased
descent starts sweeping through the zoom range one
frame at a time -- without this, the per-frame 15ms
wait below isn't enough for new tiles to load mid-
sweep, and Mapbox paints whatever coarse placeholder
tile it already has (a flat, wrongly-scaled block)
for part of the transition. Held for a few frames so
it also reads as a brief top-down establishing shot.
A leg out of a return stop opens on the previous leg's last frame instead.

## play_opening.(line 286: `await page.wait_for_timeout(1500)`)

500ms wasn't reliably enough here -- the deck.gl
canvas has ALSO just been sitting at its own INITIAL
viewState (locked_zoom, a much tighter street-level
framing -- see render_residential_leg_pydeck's own
`view_state` construction) since page load, so this
jump isn't just "one zoom step" like the per-frame
sweep below worries about -- it can be several levels
in one go. Too short a wait here left the destination-
photo sequence right after this (which reuses this
same still-settling frame as its own backdrop) reading
as noticeably more zoomed-in than the establishing
shot it's supposed to match once tiles finish loading.

## play_opening.carried

The brief establishing hold only when the leg opens on
the map. A leg that opens on its departure photo goes
straight to that fullscreen photo: the hold showed as a
blink of bare map between the previous clip (the
attraction photo) and the photo shrinking into place.
The voice delay below is counted from the frames
actually written, so it stays in sync either way.
The leg opens on its DEPARTURE photo (fullscreen, shrinking
onto the start pin); the destination photo only when the
departure has none.
opening_photo False (a leg to or from a return stop): no fullscreen photo, the map opens it.
The previous leg ended with its photo card still up (hold_end_card): it rides along the slide.
