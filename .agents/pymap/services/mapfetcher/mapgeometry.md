# services/mapfetcher/mapgeometry.py

Notes moved out of `services/mapfetcher/mapgeometry.py`, by the name they explain (first line numbers as of the move).

## module

Map Geometry Service (map_geometry.py)
---------------------------------------------------------------------------
Handles geometry smoothing, time pacing, and downloading map tiles.
Extracted from mapfetcher.py to improve modularity.
---------------------------------------------------------------------------

## EARTH_RADIUS_METERS

Standard Web Mercator (EPSG:3857) spherical Earth radius in meters, used by
both project_latlon_to_pixel and its inverse, pixel_to_latlon.

## NOISE_FILTER_DISTANCE

Consecutive raw points closer together than this (in the same units as the
input points) are treated as redundant jitter and dropped before smoothing
— see get_smooth_path's own docstring, step 1.

## _EARTH_CIRCUMFERENCE_M

deck.gl (like mapbox-gl-js) tiles the world in 512px squares; together with
the earth's circumference this is what converts between a zoom level and
real meters-per-pixel. Kept here, alongside project_latlon_to_pixel's own
extent math, so the framing helpers below stay free of any pydeck/browser
dependency — the raster tile path uses them too, and it exists precisely
for the case where that stack isn't available.

## meters_per_pixel_for_extent

Ground distance one pixel covers in an image rendered to this Web
Mercator `extent` (the same (min_x, max_x, min_y, max_y) projected-meter
box RouteGeometryProcessor.project_latlon_to_pixel uses), at the
extent's own vertical-center latitude. Mercator stretches distances
away from the equator by 1/cos(lat), so the raw (max_x-min_x)/img_w
isn't the true ground distance a pixel covers except at the equator —
this corrects for that. Used for the overview's on-screen scale bar.

## zoom_for_ground_width

The zoom level at which `width_px` pixels span `width_m` meters — the
inverse of meters_per_pixel, for callers that think in "show me about
300m across" rather than in zoom levels.

## extent_for_view

The (min_x, max_x, min_y, max_y) Web Mercator meters extent a view
state covers — the same convention project_latlon_to_pixel takes.

## _FOCUS_MARGIN_FRAC

A close-up centred on one waypoint shows whatever the route happens to be
doing there: on a stop at the edge of town the line runs off the frame a
few hundred metres away and the shot reads as a map of nothing in
particular. These pick the view instead of assuming one.

## _FOCUS_MARGIN_FRAC

Safe inset kept clear on every side when judging whether a piece of route
is "visible": a line touching the last few pixels of the frame reads as
cut off even though it technically shows.

## _FOCUS_ZOOM_STEP

Zoom search granularity, in zoom levels. 0.1 is about a 7% change in
scale — finer than anyone can see between two candidate framings, so
there's nothing to gain from a smaller step.

## _FOCUS_CENTER_GRID

Candidate camera centres tried per axis at each zoom (the centre is free
to move only as far as keeping the target point inside the safe inset
allows, so this grid spans a small range).

## _FOCUS_VISIBLE_RATIO

How much of the best-achievable visible route length a tighter framing
must still deliver to be preferred over a wider one. At 1.0 it would
always pick the widest view; at 0.0, always the tightest. Lowered from
0.7: that value pulled the ending highlight back well short of its own
zoom_boost ceiling (ENDING_HIGHLIGHT_PYDECK_ZOOM_BOOST) whenever the
route swept away from the target point at all, which it usually does —
reported as the close-up never actually reaching street/building-level
detail even after raising the ceiling itself. 0.3 still refuses a
framing that loses the line almost entirely, but otherwise favors
getting genuinely close over keeping a long stretch of route in shot.

## _FOCUS_SAMPLES

Route samples used for the search. The route is resampled to this many
evenly-spaced points inside the neighbourhood being considered, so
"visible length" is just a count of consecutive samples times their
spacing.

## _FOCUS_BIAS_TOLERANCE

Among candidate centres at a given zoom that all show at least this
fraction of that zoom's own BEST achievable visible length, the one
closest to the bias point wins instead of the strict length-maximizer.
Keeps the tie-break from trading away a meaningful amount of visible
route just to chase the bias direction — 0.92 means "give up at most 8%
of the route this zoom could show" in exchange for better framing.

## _FOCUS_VERTICAL_BIAS_FRAC

Final vertical nudge applied to whichever centre wins, as a fraction of
the safe-inset half-height at the chosen zoom: positive pushes the
camera centre NORTH of the target, which reads as the target sitting
LOWER in frame (more headroom above); negative pushes it the other way
(target higher, more room below). Tried +0.35 (push target toward the
bottom) first, but that left too much empty space above the route on a
wide sweeping shot — reported back as "map should be upper to center".
A small negative value instead keeps the target (and the route swinging
away from it) sitting slightly above center rather than pushed to either
extreme. Clamped so the target never leaves the safe inset the rest of
the search already guarantees — this only redistributes where WITHIN
that inset it sits.

## _resample_local_route

The stretch of route around `target`, as evenly spaced Web Mercator
points plus their spacing.

Only the neighbourhood matters here: a 24km route resampled whole would
put its samples kilometres apart, far too coarse to judge a 300m-wide
close-up, while resampling all of it finely enough would be mostly
wasted work on parts of the line the camera can't reach. So the walk
starts at the vertex nearest the target and runs outward along the path
in both directions until it has covered `radius_m`, and only that
stretch is resampled.

Returns (points, spacing_m, target_index) — target_index being where
the target's own nearest sample sits, which is what makes "the run of
route through this point" well defined below. Returns None when
there's no usable route near the target at all.

## _resample_local_route.cum

Along-path distance from the nearest vertex, signed by direction, so
the cut is by how far you'd TRAVEL from the target rather than by
straight-line distance — a route that doubles back near the point
otherwise picks up a stretch it doesn't actually reach from there.

## _visible_run_length

Length of the UNBROKEN run of route through the target that falls
inside the window centred at (cx, cy).

Unbroken through the target, rather than total length inside the
window, is the whole point: a framing that catches two disconnected
scraps of line in opposite corners scores well on total length while
looking exactly like the problem being solved — a route cut in half by
the frame edge. Measuring only the run that actually passes through
the featured point rewards framings where the line reads as one
continuous path arriving at it.

## _focus_with_vertical_bias.cy

Keep the target itself within the same safe inset the search
already respected — the bias only redistributes where in it the
target sits, it never pushes the target out of frame.

## _focus_bias_point.(line 279: `return (frame.tx + nx) / 2.0, (frame.ty + ny) / 2.`)

The midpoint, not the next point itself — biasing all the way to
the next stop would fight the "keep the target in the safe
inset" constraint for anything but a very close next stop.

## _focus_scan_candidates.(line 298: `for cx in np.linspace(frame.tx - half_w, frame.tx `)

The camera may sit anywhere that still leaves the target inside
the safe inset — i.e. its centre within one half-window of it.

## _focus_best_at.best

Fit count first — among centres tied on it, the one showing
more route line wins (must_fit is a reward, never a requirement).

## _focus_best_at.(line 330: `bias_mx, bias_my = search.bias`)

Among everything within tolerance of this zoom's best route length,
prefer the most extra points fitted, then closeness to the bias point.

## choose_route_focus_view

Picks (center_lon, center_lat, zoom) for a close-up on
(target_lat, target_lon) that shows as much of the route through it as
it can while staying as tight as it can.

`route_latlon` is the route as (lat, lon) pairs — the same stash the
renderer draws the line from, so the framing is judged against the
exact geometry that will be drawn. The search is bounded by
[min_zoom, max_zoom] (callers pass the zoom they'd otherwise have used
as max_zoom, so this only ever pulls BACK from that, never past the
wide shot it started from).

Two knobs, in order:

* zoom — every level from tightest to widest is scored, and the
  TIGHTEST one still showing _FOCUS_VISIBLE_RATIO of the best
  achievable run of route wins. So a stop with the route sweeping past
  it stays close in, and only a stop where the line leaves the frame
  almost immediately pulls back.
* centre — free to move as far as keeping the target point itself
  inside the safe inset allows. That slack is what lets the camera sit
  off to one side so the line runs across the frame instead of clipping
  its corner, without ever pushing the featured waypoint out of shot.

`next_lat`/`next_lon` — the next stop along the route from the target,
when there is one — bias WHICH of several similarly-good centres gets
picked: among candidates at a zoom that all show at least
_FOCUS_BIAS_TOLERANCE of that zoom's best achievable length, the one
closest to the midpoint between the target and this point wins. A pure
length-maximizing centre is otherwise free to land anywhere that
happens to catch the most route — including squarely on the target
itself, which centres the pin dead-on but tells the viewer nothing
about where the journey is headed next. Biasing toward the outgoing
leg is what makes the shot read as "here's the stop, and here's the
way from it" rather than just a pin with some road nearby. Omit it
(e.g. the target has no next stop — it's the very end of the route)
to fall back to pure length-maximizing centring.

`must_fit_latlon` — other waypoints worth keeping in shot alongside
the route line (typically every OTHER stop, e.g. nearby stop-bys —
the scoring only ever REWARDS a candidate for including more of them,
never requires it, so a genuinely unreachable point at the chosen zoom
just contributes nothing rather than breaking the search). Without
this, the search only ever judges a candidate by how much of the
ROUTE LINE it shows — a stop-by sitting just off to one side of the
line (the common case: it's a landmark the route passes NEAR, not
through) had nothing keeping it in frame, and a tight enough zoom
would happily crop it out despite the line itself looking fine.
Candidates are compared by (how many of these points they fit, route
length) in that order, so this can still shift which of two
similar-length centres wins, but it never overrides the zoom level
itself or pulls the target out of its own safe inset.

Falls back to centring on the target at max_zoom (the old behaviour)
when there's no route geometry to frame against.

## choose_route_focus_view.reference

The widest allowed view is the yardstick: nothing tighter can show
more route than this, so it defines what "as much as possible" is
worth in metres before deciding how much of it to trade for zoom.

## bbox_for_view

The lat/lon bounding box a view state covers — the bridge from
choose_route_focus_view's answer back to the {min_lat, max_lat,
min_lon, max_lon} dict the raster tile fetcher takes.

## RouteGeometryProcessor.build_waypoint_index

For each waypoint, in order, finds the index of the closest point
in `route_df` — searched only from the PREVIOUS waypoint's own match
onward, never earlier. A plain global nearest-neighbor query (the
old behavior) breaks on any route that revisits the same spot —
most commonly an out-and-back/loop trip whose first and last
waypoint share (near-)identical coordinates — since the true last
point and the true first point are then equally "nearest" to the
last waypoint, and cKDTree has no notion of which one is actually
meant. That let the LAST waypoint's match collide with the FIRST
waypoint's (both landing on index 0), silently overwriting the
start waypoint's popup and leaving nothing matched at the route's
real final index — which is what the overview's end-of-video
highlight (stop_popup) needs to ever trigger. Restricting each
search to start where the previous waypoint left off guarantees a
monotonically non-decreasing match by construction, resolving the
ambiguity the same way a human reading the track chronologically
would: each waypoint is visited in sequence, never before the one
before it.

## RouteGeometryProcessor.build_waypoint_index.(line 524: `indices.append(search_start)`)

Off the track (a stop-by seen from afar): it stays with the stop before it. Its own closest
point can lie far ahead and pushed every later stop past its real place.

## RouteGeometryProcessor.build_waypoint_index.first

The first pass that comes about as close as the closest: a pier left from and returned to was matched
to its return, squeezing every stop in between onto the pier.

## RouteGeometryProcessor.build_waypoint_index.(line 555: `for i in range(1, len(indices)):`)

Two real, distinct waypoints placed close together on the map
(several stops on the same block, or a lookout point revisited
later in the trip) can still both land on the SAME nearest GPS
index above — forward-only search prevents them going backward,
but says nothing about ties. A caller downstream (route_popups in
render_step.py) keys its per-waypoint data by this exact index,
so a collision isn't cosmetic: the second waypoint's popup
silently OVERWRITES the first's at that shared index, and when
the animation later reaches that single point, whichever
waypoint won the overwrite is the only one that ever pops up —
which can visibly be the wrong one (e.g. a stop from later in the
trip appearing at a spot the traveler is only passing for the
first time). Bumping every duplicate forward by the smallest
possible step keeps each waypoint's own popup at its own index,
in the same visit order already established above, instead of
letting two genuinely different stops fight over one slot.

## RouteGeometryProcessor.build_waypoint_index.tail

A track that runs on a few metres past the final stop still ends there: the end pin (E) and the
overview's ending zoom look for the final stop on the route's last point.

## RouteGeometryProcessor.douglas_peucker._dp.norm

Perpendicular distance from each point to the chord via
the 2D cross product (dot with the chord's unit normal),
not a full point-to-segment distance — points can project
outside [start, end] and still get a meaningful distance.

## RouteGeometryProcessor.get_smooth_path

Process Description & Calculation Logic:
1. Noise Reduction: Filters out redundant consecutive points where the Euclidean
   distance is less than 0.1 units to eliminate jitter.
2. Geometry Simplification: Applies the Douglas-Peucker algorithm to reduce
   unnecessary vertex density along straight segments based on the tolerance threshold.
3. Edge Case Handling: Returns a static array or zero-matrix if the resulting
   points fall below the minimum threshold required for interpolation.
4. Cumulative Distance Parameterization: Computes point-to-point Euclidean distances
   via `np.hypot` and builds a cumulative distance array (cum_dists) to map
   out the true spatial length of the route.
5. Temporal Pacing & Easing: Normalizes path progress into a progress domain ($t$),
   generates linear frame markers across the requested `num_frames`, and optionally
   applies a cubic easing function (`ease_in_out_cubic`) to simulate natural
   acceleration and deceleration curves.
6. Position Evaluation: By default (`curve=False`) walks the eased frame timestamps
   along the piecewise-STRAIGHT polyline through the simplified points via linear
   interpolation, so the animated position always sits exactly on the real route —
   never bulging outside a sharp turn the way a curve fit through sparse points can.
   Pass `curve=True` to fit a cubic B-spline through the points instead for a
   rounded, cinematic path (at the cost of sometimes cutting corners).

## RouteGeometryProcessor.project_latlon_to_pixel

Projects a real-world coordinate to a specific pixel location on a map image.

Calculation Process:
1. Geographic Projection (Web Mercator EPSG:3857):
   - Flattens the Earth's curved surface onto a 2D plane using a standard radius (6,378,137m).
   - X-axis ($m_x$): Converts longitude to radians and multiplies by the Earth radius.
   - Y-axis ($m_y$): Applies the Mercator logarithm tangent formula to latitude.
2. Pixel Scaling:
   - X-axis ($p_x$): Finds the horizontal percentage of $m_x$ within the map's bounding box 
     (`extent`) and multiplies by the image width (`img_w`).
   - Y-axis ($p_y$): Finds the vertical percentage of $m_y$, but inverts the axis 
     (subtracting from `max_y`) because computer graphic pixels increment downwards, 
     while geographic coordinates increment upwards (North).

## RouteGeometryProcessor.(line 714: `@staticmethod`)

[Map] Inverse of project_latlon_to_pixel — recovers the real-world
coordinate a pixel on a map image of the given extent corresponds to.
