# services/vdoprocessing/spatial_renderer/overview_plan.py

Notes moved out of `services/vdoprocessing/spatial_renderer/overview_plan.py`, by the name they explain (first line numbers as of the move).

## _MAX_INTRO_WALK_START_SECONDS

[NOTE] The walk never waits past this for the narration's {start} cue: a long opening line would otherwise hold
the walker on the clean map well past the intro card's own freeze; the voice finishes it over the moving map.

## _estimate_frame

Frame at which the walker has travelled this waypoint's share of the route.

[NOTE] A pure 1D lookup of "how far travelled" on the speed-weighted path (cum_smooth_dist), with no notion of
XY position, so a curve passing physically close to some OTHER point earlier can't fool it. Falls back to a
frame-count fraction when there is no mode data to have produced cum_smooth_dist.

## _initial_walk

Each waypoint's fraction of the route's physical length is taken over the raw polyline, so a route that
loops or self-crosses doesn't affect it.

## _cue_walk_timing

(walk_start_frames, num_frames) once the narration's {start}/{n}/{end} cues (seconds of the real audio, see
overview_timing.py) are taken in. Nothing is sped up to make the video match the length of the voice.

## _route_latlon_samples

[NOTE] Stashed for _render_ending_highlight, which redraws the route on its own close-up tile (another
extent): reprojected from this animated path's pixels via THIS render's extent, the only one they mean anything
against. None without an extent (the highlight then draws no line).

## _reproject_popups

[NOTE] points[i] is the nearest point on the RECORDED TRACK, which is visibly off for a stop-by seen from a
distance and measurably off even for a visited waypoint (sparse or road-snapped track). Each waypoint's own
lat/lng (render_step.py's route_popups) is reprojected onto this same background so it sits where it really is.

## _number_popups

1-based visit order for each pin; the start (index 0) and stop-bys take no number (they show "S" / "+1"), and
a return stop shows the number of the stop it comes back to — only the course overview times it, on that number said again.
Matches the map editor's own MapArea.tsx normalIndex.

## _apply_job_overrides

[NOTE] job_config's "waypoints" lines up 1:1, in order, with active_popups (both include start and end), so
they are zipped by enumerate() position — NOT by popup["index"], which is a position in the animated path.

## _cap_legs

No leg between two waypoints (start and end included) animates for longer than cap_frames: a longer one is
played faster.

## _warped_total_frames.last_n

The way back is never cut shorter than its natural pace sped up MAX_WALK_SPEEDUP times (and one leg cap): a
voice that got there early leaves the ending to absorb it, not a walker that jumps home in a few frames.

## _retime_to_cues

Retime the walk so each stop is reached when its cue is spoken: the traveler speeds up / slows down between
stops (route shape kept).

## _retime_to_cues.room

The leg cap shortened the natural path, but each cued stop still has its own time (and is itself no more
than one cap after the last): the walk may be stretched back out to the length the cues need.

## _match_expected_frames

Each waypoint's own true position in the path's time-sequence ("expected_frame"), not just "is the dot
pixel-close to this pin now", which a route that loops back near a pin before reaching it would satisfy far too
early. _estimate_frame (distance-based, immune to self-crossing) picks the anchor; the nearest-XY search only
fine-tunes within a small window around it — an open-ended forward search grabbed a closer-but-wrong later
crossing (waypoint 7's card showing while the traveler passed the END pin first). Never before the previous
waypoint's own match.

## _set_leg_display_seconds

A flow-through popup lasts from its own expected frame to the next waypoint's (not a fixed freeze_seconds
regardless of the leg), so "2 to 3" shows popup 2 until 3 is reached.

## _set_leg_display_seconds.max_leg_frames

Capped at POPUP_FREEZE_SECONDS_MAX like every other popup duration: the last stop before a long return leg
would otherwise show its card across that whole stretch.
