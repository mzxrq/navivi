# services/vdoprocessing/videopipeline/finale_step.py

Notes moved out of `services/vdoprocessing/videopipeline/finale_step.py`, by the name they explain (first line numbers as of the move).

## module

The finale before the outro: the last stop's photo appears as a small pinned card first, then that same
card's picture grows to fill the frame — the hand-off into the next beat — before the camera pulls back from
there until the whole route is in view (real map tiles every frame: pydeck_overview's ending push-in, played
backwards). Nothing walks.

It lands on the overview's own recap picture, drawn the same way that screen is: the route in the project's
colour, each stop a pin, and every stop's card laid out by the overview's own layout (pin and card styles, and
whether the photo shrinks, come from storyboards/finale.json). Three things carry the data in as it arrives - the
route unspools backwards out of the close-up, then each badge lands in turn from the first stop on, and the
summary card's distance and time tick up to the real figures. Then the outro cuts in.

## _ROUTE_DRAW_FRACTION

The route finishes drawing itself this far into the pull-back, leaving the
rest of it for the stops' own badges to come in over.

## _COUNT_UP_SECONDS

The summary card's distance and time tick up over this long, finishing with
the last badge.

## _stop_colors

The RGB a stop's dot takes, by the same roles the overview's pins use
(pins.py's label_and_color): S green, E purple, a stop-by brown, a
closed place red, everything else the colour a reached stop's pin ends
the overview in. Read through render_look's own _project_color, which
knows the app writes these settings as RGB while the renderers draw in
BGR — outrocard's reader assumes BGR and hands back the project's own
colours channel-swapped (its cyan route arrives as orange).

## _map_frame

One map frame of the pull-back, overlaid the way the overview's recap
screen is: the route in the project's own colour under a white halo, and
each stop marked by its numbered pin, or a plain dot (`pin_shape` "dot"); it stays on under the cards.
`drawn` (0-1) is how much of the
route is on yet: it unspools BACKWARDS, from the last stop the camera
opens on toward the start, so the walk replays out of the close-up
instead of creeping in from off-screen. Each stop's dot lands as the
line reaches it.

## _recap_badges

Every stop's card, laid out by the overview's own layouts with this clip's graphics engine. "pill": the
recap's slim capsules, no-overlap lattice, no leader lines (_layout_recap_cards), in the order the recap
would reveal them. "popup": the overview's pop-up cards with straight leaders (_layout_ring_cards).
`named`: the walk overview's recap cards (bigger, the name inside the photo, the pin's number on the corner).
[] for a stop set it can't place.

## _recap_badges.(line 170: `if not is_stopby_label(stop["badge"]):`)

One badge per PLACE, as the overview recap (_recap_popup_set): a return stop, or a loop's E back at
S, is a second visit to a place already badged. A stop-by is always its own place.

## _recap_badges.(line 210: `return layout.pills._layout_recap_cards(popups, w,`)

No leader lines, as every other recap (the badge's number and its dot's colour are the tie): with
them the badges were all strung along the top, their lines crossing the whole map.

## _with_badges

`img` with each badge drawn at its own alpha, lines first and then the
capsules — the recap's own order, so no line lands on top of a badge.
`draw_pins(frame)` redraws the pins between the two, so no line runs over a pin.

## _graphics

The engine this clip draws its badges and summary card with, set up
the way the overview sets its own up so both look the same.

## _summary_card

render(fraction) -> BGRA summary card for the whole route, the one the
overview ends on. `fraction` (0-1) scales the distance and the times, so
the finale can tick them up to the real figures. None without a brief.

## _overview_hud

The overview recap's themed furniture (title, totals, travel modes, route strip) on this clip's view, or
None (storyboard hud "summary", no hud.json, or it can't be drawn): the plain summary card is used then.

## _finale_badges

(glyph, waypoint) of what the finale marks, in route order: the route's stops (S, 1, 2 … E), and every
stop-by ("+N") and closed place ("×") only as the storyboard asks.

## _finale_stops

Each stop as the recap knows it: where it is, the colour its dot takes, the glyph and photo its badge
shows, and the point along the track the drawing route reaches it at (so its dot lands then).

## _pull_back_maps

(frames, maps): the pydeck pull-back, close-up first, and each frame overlaid with the route and stops.
`start_view` (lon, lat, zoom): the walk's last camera, which it then starts on, in the walk's map style.

## _pull_back_maps.(line 536: `from .render_look import _project_color`)

[NOTE] The overview's own route colour, read the way render_look reads it (the app writes RGB), not the
way outrocard does, which hands back the project's cyan as orange.

## _shrinks

The fullscreen photo follows the end stop's attraction clip. A stop without narration only had its pop-up
card, so the finale carries on from that, unless the storyboard's shrink_without_voice says to shrink anyway.

## _build_scene

Loads the photo and the graphics, and lays every stop's card out on the view the pull-back ends on
exactly as the overview lays them out.

## _pull_back_frames

Opens on the held fullscreen photo, which the pull-back then shrinks back onto its pin and fades off it
(without `scene.shrink`, it holds the map with the card already on its pin, then pulls back; with
`scene.handoff` it holds that picture instead and fades it into the map).

## _hold_frames

The whole route in shot: each stop's badge arrives in turn, the summary card fades in and its distance
and time tick up to the real figures, and the finished picture (the recap's) is held.

## _pull_back_maps

`frames` and `maps` are `LazyFrames` (pydeck_overview.py): the captured PNGs stay in memory (~100 MB) and each one is
decoded and drawn only when its video frame is written. As plain lists they took about 1 GB at 1080p (measured
2026-12-22: peak 1,350 MB, now 424 MB, same pixels and speed). Read them in order; going back redraws.

## _clip_key

Until 2026-12-22 the key held gpsdata.csv's modified time, which the GPS step changes on every render, so the finale was
made again each time (about 115 s). It now holds the track's points. That date had also hidden what the key lacked, so the
brief (distance, time, modes), titles, map language and every stop's photo file were added. Something new drawn in the
finale must be added here too, or a changed project keeps an old ending.
