# services/vdoprocessing/pydeckrecorder/leg_camera.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/leg_camera.py`, by the name they explain (first line numbers as of the move).

## module

Camera framing and screen projection for the pydeck route pages: fitting a view to a path, the leg
margins kept clear of the HUD, lon/lat -> pixel projection and where a photo card can sit.

## _ease_in_out_cubic

Standard ease-in-out cubic (0..1 -> 0..1) -- used to shape the
top-down/chase-cam transitions (see `topdown_transition_seconds` on
render_residential_leg_pydeck) so they read as a smooth cinematic
camera move rather than a linear ramp.

## _fit_view_for_path

Center (lon, lat) and Mapbox GL zoom that fits every point of
`lons`/`lats` inside `output_size`, padded by `padding_frac` on each
side -- the "locked" camera framing used for a leg's whole walking
animation (see render_residential_leg_pydeck's locked-camera
docstring): unlike `follow_zoom` (sized for a close, street-level
chase-cam), this is sized to keep the ENTIRE leg's path on screen at
once. `top_margin_px`/`bottom_margin_px` keep taller clear bands (the
corner banners, the burned-in caption) and center the path between them.

## _fit_view_for_path.(line 63: `padding_frac += ((1.0 / math.cos(pitch_rad)) - 1.0`)

A pitched camera shrinks the horizontal field of view at the bottom
of the screen due to perspective. We must pad the bounding box
proportionately more to keep the bottom corners in frame.
cos(pitch) exactly models the horizontal squeeze at the target plane.
proportionately more to keep the bottom corners in frame, but scale
the effect down so it doesn't zoom out *too* far and make the path tiny.

## _fit_view_for_path.lat_shift_frac

It also shifts the vertical center of the visible ground plane far
upwards. We counteract this by pulling the camera's target coordinate
south (downwards), so the bounding box remains centered in the
trapezoidal visible area instead of clinging to the bottom edge.

## _fit_view_for_path._marker_margin_px

`padding_frac` alone only pads the path's own geographic bounding box
by a PERCENTAGE of its span -- fine for a long leg, but the start/dest
pins and their name pills take up a FIXED number of screen pixels
(the pin extends ~80px above its point, its label pill another ~40px
below), so on a short/tight leg a percentage of a small span still
isn't enough actual pixels to keep them on screen -- the marker at
the bbox edge gets clipped by the frame. Subtracting this fixed pixel
margin from the usable width/height (on top of the existing
percentage padding) guarantees that much real screen space around the
path regardless of how small its own span is.

## _fit_view_for_path.shift_px

Shift the camera so the path sits centered between the two margins
(south when the bottom band is taller).

## _view_keeping_pin

`view` (lon, lat, zoom), unless the `pin` (lon, lat) of a stop outside the stretch would show half cut or
pressed against the frame's edge: then the view that takes it in with the stretch (`lons`, `lats`).

## _framed_points

(lons, lats) of the path rows `lo:hi` plus every stop-by within _FRAME_STOPBY_MAX_M of the
route whose nearest path row falls in that stretch, so a stop-by seen from the route is inside
the leg's camera frame too. Not one popped up at a stop ("pops_after"): the camera flies out to it there, and
keeping it in the walk's frame as well shrank the route.

## _LEG_TOP_MARGIN_PX

Top clearance for a leg's locked framing, measured to a pin's POINT: the corner banners (24px down,
~70px tall), a 16px gap, then the 60px pin standing above its point. tuning.LEG_FRAME_TOP_MARGIN_PX.

## _leg_bottom_margin_px

Bottom margin for a leg's locked framing: the caption band plus room
for the start pin's name pill under its point.

## _project_lonlat_to_px

Screen pixel a (lon, lat) point projects to under a north-up
Mapbox GL view centered on (view_lon, view_lat) at `zoom`, with an
optional camera `pitch` (tilt).

This matches the Web Mercator projection and 3D camera model deck.gl
uses, allowing a marker's on-screen position to be accurately computed
in Python (so HTML overlays can be perfectly anchored to it).

## _recenter_view_for_target_px

The (view_lon, view_lat) that puts (lon, lat) at `target_px` under this same `zoom`, north-up
(pitch=0) -- the exact inverse of `_project_lonlat_to_px`'s flat-projection branch, used to slide
the arrival camera so the destination pin lands at a fixed screen spot instead of wherever the
whole-leg locked frame happened to leave it (so its popup card has guaranteed room above it).

## _clear_card_spot

(left, top) of a w x h card beside the marker at (mx, my): first off every on-screen prop in
`obstacles` (left, top, w, h), then covering the fewest route points, then with the shortest leader.
Above first (the old spot), then below, right, left, diagonals; the leader grows only when the near spots hit a prop
or the route.

`prefer_top`: the caller already made sure there's nothing ELSE in the way up there (e.g. the arrival
camera recenter below, which exists for exactly this) -- so once the plain "above" spot clears actual
screen furniture, take it even if the route line runs under it, instead of letting a few covered route
points bump the card off to a side where it no longer reads as sitting on top of the pin.

## _joined_zoom

The zoom of a leg that carries on from the one before: `prev` (a pure slide) while the leg fits at it and is
not too small (within tuning.LEG_KEEP_ZOOM_SLACK of `fit`), else the leg's own `fit`.

## _piece_glide

The camera's (lon, lat, zoom) per frame from `start` into the next stop-by piece's `fit` framing: a straight
eased glide, zooming only as far as _joined_zoom needs.
