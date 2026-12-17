# services/vdoprocessing/spatial_renderer/course_timing.py

Notes moved out of `services/vdoprocessing/spatial_renderer/course_timing.py`, by the name they explain (first line numbers as of the move).

## trace_anchors

(seconds, distance along the route) the trace passes through, in order.
`stop_dists` is (cue seconds or None, distance[, stops]) per place in route
order; places without a cue are passed on the way. A cued place with
stops=False (named mid-sentence, no {go}) becomes (seconds, distance, False):
the trace goes through it without slowing. (seconds, distance, True, until)
arrives at `seconds` and waits there until `until`. Without any cue the trace runs
COURSE_SECONDS_PER_LEG per leg, within COURSE_TRACE_MIN..MAX_SECONDS.

## trace_anchors.pace

The last stretch goes at the pace so far (2..LAST_LEG_MAX_SECONDS) and rests at the end;
stretching it to the end cue made a short walk crawl while the voice talked on.

## hold_before_slow_stretches

A stretch slower than `share` of the trace's average pace (places close together, named seconds apart)
waits where it starts and then goes at that pace, still arriving on time, instead of crawling.

## stop_distances

Distance along `path` of each place, in route order: the first point after the previous place's where
the path passes it (within `tol` px of its closest pass from there on).

## pin_reveal_time

When a stop's pin shows: when the voice names it (`said`), or when the trace gets there
if that is within `window` seconds after; never earlier than the voice, never later than the window.

## relax_anchors

Eases the pace between cues: a place the trace only passes may be reached up to
`window` seconds AFTER its cue (never before: a pin should not show ahead of the voice),
which evens out the speed before and after it. Settling stops, the start and the end keep
their times, so every cue still lands within 0..window seconds.

## distance_at

How far the trace has got at `t` seconds: it settles on each stop and
sets off again, and goes straight through a passed place (a 3-tuple anchor).

## zoom_view

(zoom, crop x, crop y) of the camera at `t` in base-frame pixels, or None at the whole map. The opening
eases out from the route's own framing (the middle 1/COURSE_OPEN_ZOOM of the wider map, see
overview_framing._widen); later it eases in on each group of stops while the trace runs through it
(dense_zooms). The GL map is captured at this view, or the base frame is cropped to it (_crop_zoom).

## dense_zooms

(time in, time out, zoom, crop x, crop y) per cluster of stops along the route (cluster_views): the trace
reaches the cluster's first stop at `time in` and leaves its last at `time out`. A cluster the camera cannot
ease into after the opening (or after the zoom before it) stays on the whole map.

## zoom_exit_limits

Per zoom, the latest time its zoom-out may end: the trace head's exit from the view less the ease (inf when
it never leaves), searched from the group's own end.

## release_zooms_before_exit

`zooms` with each one let go early enough that its zoom-out is done before the trace head (a ferry
leaving the pier) leaves the zoomed view, but never before the group's last stop is reached.

## _split_popups.(line 341: `for ap, dist in zip(on_route, stop_distances(path,`)

[NOTE] [Course] In route order, the first place after the previous stop where the path passes it (within a
few px of its closest pass). Estimating it from its share of the raw route first put the island loop's
stops (and a pier passed twice) at the wrong pass.

## _return_stops

ids of the stops that draw no pin or card of their own. A return stop ("Add return stop": a copy of an
earlier stop, same place) is still walked to on its cue, but not drawn over the original.

## _arrive_cue

A {go} stop is reached when its name is said and the walker waits there until {go} (arriving at {go}
spread the walk over the whole description: a crawl between close stops). A stop named without a {go} is
passed at the second its name is said.

## hold_for_goal

The voice gives the totals before it names the goal: the trace is at the last stop by then (at its own cue,
if it has an earlier one), waits there, and runs the last stretch as the goal is said.

## _set_reveal_times.said

A pin and its card appear when the voice names the stop: never before, and
at most COURSE_CUE_WINDOW_SECONDS after, wherever the trace is by then.

## _set_reveal_times.spans

Each kind's pins come one at a time across their own sentence (to the next kind's cue, or the end),
so the still map after the trace keeps moving with the voice instead of popping all at once.
