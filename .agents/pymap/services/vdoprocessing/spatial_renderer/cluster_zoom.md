# services/vdoprocessing/spatial_renderer/cluster_zoom.py

Notes moved out of `services/vdoprocessing/spatial_renderer/cluster_zoom.py`, by the name they explain (first line numbers as of the move).

## module

The overview camera's zoom in on a cluster of stops, shared by every overview style (course.py times it by its
trace, overview_animation.py by its walker): which stops make a cluster, the view that frames it, the GL map
captured at each view, and the cards placed in it (docs/OVERVIEW_RULES.md 8.9, 8.18).

## cluster_views

(first distance, last distance, zoom, crop x, crop y) per cluster along the route. `stops` is (distance along
`path`, screen x, y) of each; a cluster is `min_stops` or more of them in route order, each `within` px of the
next on screen. The view frames the stretch of route between the cluster's first and last stop (framing the cards
too left only ~1.17x, 2026-11-21): the cards move inside it while zoomed (_place_zoom_cards).

## gl_view_state

The deck.gl (longitude, latitude, zoom) that shows the crop `view` of the base frame, whose Web
Mercator `extent` (min_x, max_x, min_y, max_y) is drawn at `base_zoom` (pydeck_overview.compute_pydeck_view).

## moved_to.(line 106: `Place.stamp(out, pin_x=out["x"] + place.pin_x - ap`)

The declutter nudge keeps its own pixel size: scaled with the zoom, a pin pushed off its stop read as
detached from the route line it sits on.

## WalkCamera

The walk's camera: it eases in on a cluster (cluster_views) as the walker comes up to it, holds while the
walker passes it or waits there, and eases back out once it has left. Counted in written frames, so a hold
on the voice keeps it in.

## WalkCamera.step

(cluster, view, ease 0..1) for the next frame, the walker at `cum[index]` along its path; None on the
whole map.

## ClusterZoom._gl_view_frames

The GL map (no route, no pins) captured at each zoomed view, saved under `out_dir`: {view key: file}.
Empty with no Mapbox key or when the capture fails; the zoom then crops the base frame instead.

## ClusterZoom._place_zoom_cards

{popup index: (x, y, scale)} of a zoom's cards at their own size in the zoomed view `hold`, as on the
whole map: round their pins (card_spots), clear of the panels, every pin in `pins_shown`, the route and
each other; where no free layout works, each at the nearest clear spot to its pin (the ring search), in `order`
(the order they pop).
