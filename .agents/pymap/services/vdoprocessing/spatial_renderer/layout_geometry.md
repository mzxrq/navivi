# services/vdoprocessing/spatial_renderer/layout_geometry.py

Notes moved out of `services/vdoprocessing/spatial_renderer/layout_geometry.py`, by the name they explain (first line numbers as of the move).

## _SPIRAL_RADIUS_STEP_PX

Archimedean-spiral search step sizes used by _layout_beside_popups's
free_spot — how far the radius grows and the angle advances per
iteration while probing outward for a free card spot.

## _ROUTE_CROSS_TOLERANCE_PX

How close a candidate leader line may pass to a route point before it's
treated as visibly crossing the route (px) — see _leader_crosses_route.

## _BESIDE_CARD_GAP

A small buffer on top of the raw rectangles so two cards end up with a visible gap between
them instead of just touching edge-to-edge (which, at video resolution, reads as overlapping
even though it technically isn't).

## zoom_card_alphas

(opacity at its whole-map spot, opacity at its zoomed spot) of a standing card while a camera zoom is `ease`
(0..1) of the way in: it fades out at one and in at the other, so cards never slide across each other. A card
whose pin is out of the zoomed view has no zoomed spot: it is gone until the camera is back.

## _anchor_point

Where a leader line actually meets its card: the pin clamped onto
the card box's nearest edge — matches render_popup_box's own anchor
exactly (popup_box.py's anchor_x/anchor_y). Shared (module-level, not
a method) so both layout functions below check crossings against the
same line the frame will actually draw, not an approximation (e.g. the
box center) that could clear a crossing check the real drawn line
doesn't.

## _leader_crosses_placed

Checks every segment of a candidate leader-line polyline (pin -> its
own card's real anchor point) against every OTHER already-placed
card's box edges AND every other already-placed popup's own leader-
line polyline — a candidate whose line would visually cut across a
different card, or simply cross another line out in the open, should
be deprioritized by the caller even when the candidate box itself
doesn't overlap anything. Takes a polyline (not just a single
straight segment) so a caller with a multi-point leader line (pin ->
an intermediate routing point -> card) can still be checked the same
way as a plain 2-point pin -> card line.

## _segment_hits_box

Whether a leader's straight leg runs into a card's box. Only the horizontal and vertical
legs an elbow is made of (see render_popup_box), so an overlap test on the leg's own
bounding box is exact — no general segment/rectangle clipping needed.

## _leader_crosses_route

Whether a candidate leader line (pin -> card anchor) passes close to
the route line itself. `route_obstacles` is a decimated point array,
not a polyline, so this samples points along the candidate segment and
checks each one against every route point's proximity — the same
"sample points, check proximity" idea free_spot's own overlaps() already
uses for its box-vs-route check, applied to the line instead of the
box. Deliberately out of scope until now (see _layout_beside_popups'
own docstring) — this is what fixes leader lines visibly crossing the
route line on the map.

## _route_cells

The route painted into a coarse boolean grid, one cell per
_ROUTE_CROSS_TOLERANCE_PX and grown by a cell all round. Scoring every
pin-to-slot leader against every route point directly is tens of
millions of comparisons on a real route; a lookup per sampled point is
a few thousand.

## _segment_hits_route

Whether the straight line from (x0, y0) to (x1, y1) runs over the
route, read off _route_cells' grid.

## _leader_over_route

Whether the leader drawn from a pin at (px, py) to a card anchor at
(ax, ay) would run over the route. The drawn line is an ELBOW, not a
straight line (see _layout_recap_cards' leader_via), and it is the
elbow's long leg that ends up running ALONG the route — so both of the
two bends the draw chooses between are tested, and only a leader where
neither is clear counts. The first `skip` pixels out of the pin are
ignored: a stop sits ON the route, so its own spot always reads as
"over the line".

## _cluster_points_by_distance

Groups point INDICES into clusters via union-find: two points join
the same cluster if within `link_dist` of each other, directly or
transitively through a chain of other points — so a tight run of
waypoints (e.g. several attractions on the same small island) forms
one cluster even though the two farthest-apart members of it might
exceed link_dist on their own. Used to detect the "many pins packed
into a small area" case where individual straight leader lines
tangle no matter how carefully each one is placed (see
_padded_boundary's own docstring for the fix).

## _padded_boundary

A closed polygon comfortably wrapping every point in `points` plus
`padding` px of clearance on every side — the convex hull of the
cluster, pushed outward from its own centroid. Falls back to a
padded circle around the centroid when the points are collinear (a
degenerate hull ConvexHull can't wrap) or when there are fewer than
3 points to hull at all.

Every line in a tight cluster first travels to the NEAREST point on
this shared outer boundary (see _nearest_point_on_polygon), then out
to its card from there, instead of anchoring straight at the pin —
measured (on a real dense cluster) to reduce total leader-line
crossings across the whole map from 6 to 4 versus anchoring every
line straight at its own pin.

## _recap_popups_clusters

Tight-cluster detection: route lines around the cluster's own outer
edge instead of straight through its middle. Returns (hull anchor,
cluster centroid) keyed by id(popup).

## _recap_popups_search_origin

Push the search's own starting point further outward from the
cluster centroid, past the padded hull, so cards seed OUTSIDE the
boundary (a halo around the cluster) rather than right on its edge.

## _RecapCardsGeom

The lattice cells one `_layout_recap_cards` call works in, and the route's cell
grid its leaders are tested against. `card_hs` (each card's own height) is set
once the cards to place are known.

## _RecapCardsGeom.leader_hits

Whether the leader from (px_, py_) to this slot would be drawn
over the route (see _leader_over_route). No leader, nothing to hit.
