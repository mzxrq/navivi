# services/vdoprocessing/spatial_renderer/overview_pacing.py

Notes moved out of `services/vdoprocessing/spatial_renderer/overview_pacing.py`, by the name they explain (first line numbers as of the move).

## module

Mode-breakpoint lookup and speed-weighted path building for the overview
animation — split out of overview.py (render_overview itself) since this is
a self-contained "given the route + per-point travel modes, produce the
animated path" step with no dependency on the frame-by-frame rendering loop
that follows it.

## build_mode_breakpoints

Cumulative-distance fractions (0..1 along the route) at which the
travel mode changes, so the animated trail/icon can react to
routeMode transitions (e.g. walking -> ferry).

## build_mode_breakpoints.n

[HACK] [Animation] Resample by proportional index rather than bailing out
entirely — a length mismatch here (points resampled/trimmed
somewhere upstream of this call) used to silently disable
per-mode line coloring for the WHOLE route, which read as
every leg (walking, ferry, ...) drawn in the same flat
line_color with no visible mode distinction at all.

## build_mode_breakpoints.breakpoints

point_modes[i] is the mode of the segment ENDING at point i (see
_build_point_modes), so a change takes effect from point i-1.
Starting it at point i coloured the next segment instead - a
2-point straight ferry leg came out entirely in the walking colour.

## _dedupe_path_points.filtered_points

[NOTE] [Animation] Light dedup only: thinning harder by raw distance strips the close
points of a tight turn and lets the smoothed path swing wide of sharp corners.
get_smooth_path's own Douglas-Peucker pass reduces density by curvature instead.

## _speed_weighted_path

Samples the path densely, then picks `num_frames` samples evenly spaced by
speed-weighted distance, so fast modes (ferry, car) cover ground quicker on screen
than a walking leg of the same length. Returns (path, cum_dist, total_dist).

## build_overview_path

Builds the animated overview path and, when point_modes is given,
speed-weights it (`speed_factors` per mode) so faster real-world modes (ferry, car) cover
ground quicker on screen than a walking leg of the same length.
Returns (smooth_path, mode_breakpoints, cum_smooth_dist,
total_smooth_dist) — the latter two are None/1.0 when there's no
mode data to weight by.
