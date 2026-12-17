# services/vdoprocessing/spatial_renderer/leg_parts.py

Notes moved out of `services/vdoprocessing/spatial_renderer/leg_parts.py`, by the name they explain (first line numbers as of the move).

## _LABEL_FRAME_MARGIN_PX

Landmark label placement (pixels): frame margin, padding between boxes, inset of the box inside its sprite,
and the candidate vertical nudges tried from the pin outward.

## _EndpointResolver

Finds a leg endpoint's real position in the WHOLE route and its visit order.

[NOTE] job_config's "waypoints" holds only the intermediate stops (the true start/end live in
"start_point"/"end_point"), so positions are stored as `pos + 1` to line up with
pins.label_and_color's index==0 ("S") / index==total-1 ("E") checks. Label text alone is not reliable
(one place name can repeat along a route), hence id, then nearest coordinate, then fuzzy label.

## _EndpointResolver.__init__.self.numbers

{position: the number its pin shows}, the overview's own numbering: a stop-by keeps the running
count (it shows a dot), a return stop repeats the number of the stop it comes back to.

## _marker_display_px

Where a merged stop-by's pin is drawn.

[NOTE] The nearest recorded-track pixel ("px") is wrong for a place only seen from a distance (an offshore
island, a viewpoint), so a marker with its own lat/lng is reprojected (same fix as overview.py's stop-bys).

## _place_landmark_label

Closest non-overlapping spot beside the pin: left/right side, minimal vertical nudges, so a label never
drifts far from its pin. Falls back to the least-overlapping candidate when none is free.
