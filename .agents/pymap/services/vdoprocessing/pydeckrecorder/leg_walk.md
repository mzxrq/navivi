# services/vdoprocessing/pydeckrecorder/leg_walk.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/leg_walk.py`, by the name they explain (first line numbers as of the move).

## module

The walk itself: one frame per step of the walker, pausing on stop-bys and cards, with the camera hopping to the
next stretch after a stop-by. The opening comes before it and the arrival after (pedestrian._record_leg).

## _stops_passed

How many stop-bys the walk has left behind at frame `index`; `banner_pass`: the frame that reaches each. On
that frame (and while its photo holds the walk there) the next-stop card still names it.

## Walker.__post_init__.(line 85: `self.stopby_triggers, self.pip_triggers, self.wait`)

Connected stop-by photo pauses (see render_residential_leg_
pydeck's `landmarks` docstring): a merged-in stop-by with
"connectToRoute" true AND its own photo gets a full
fullscreen-pause moment the instant the walker reaches it,
not just the plain static dot every other landmark gets.
Triggered on whichever walking-loop frame's own position
lands closest to that stop-by's coordinates.

## Walker.__post_init__.self.all_trigger_indices

Every trigger index on this leg, connected or not, in
order. A pip popup now keeps the walker moving through
real path frames while its card is up (see
`_play_stopby_photo_pause`'s pip_only branch) -- with two
trigger points close together (an unconnected landmark
sitting right before a connected stop-by, say), that walk-
through could otherwise land PAST the next trigger's own
index before the outer loop ever checks it, silently
skipping that stop-by's pause/cut entirely. Passed to the
pip call below as a hard ceiling so it never advances past
whatever comes next.

## Walker.__post_init__.self.smooth_total_km

remaining_km's own total (its value at frame 0, before any
distance has been walked) -- the SMOOTH path's cumulative
length, which is not necessarily equal to total_leg_km (the
RAW polyline's length): linearly resampling lon/lat between
sparse raw points cuts corners on any sharp turn or loop,
shortening (or occasionally lengthening) the smooth path
relative to the raw one. On a leg with a tight loop (like a
small-island stop-by circuit) that gap can be large enough
that subtracting a SMOOTH remaining-distance from the RAW
total below would land on the wrong raw point entirely --
exactly where bisect crosses the loop's densely-packed raw
points, a small km error jumps `n_pts` by a visible chunk,
reading as the blue trail blinking ahead of (or behind) the
walker dot right at the loop.

## Walker.__post_init__.(line 124: `if self.banner_stop_items and self.stopby_frames_o`)

The frame where the walker is nearest each stop-by (never before the one ahead of it): the banner
moves on to the next stretch from there. [] = no switching.

## Walker.__post_init__.(line 131: `for lm in self.landmarks or []:`)

{frame: places with nothing to tell the walker is nearest there}; one popping up without a walk
to it rings as its card does (leg_followers.py).

## Walker.draw_frame

Draws/writes exactly one walking frame at `index` and
returns its PNG bytes, or None if ffmpeg crashed (sets
`state.crashed` too). Its own method so a pip popup's own
advance-while-showing-the-card beat (see
`_play_stopby_photo_pause`) can call this too, instead of
freezing the walker.

## Walker.draw_frame.traveled_frac

Trail must end exactly where the walker dot actually is
-- picking raw points by ANIMATION-FRAME fraction (the
old `index / total_frames` approach) assumes frames and
raw route points advance in lockstep, which they don't
(smooth_df is a separately time-based resampling), so
the blue trail could visibly run ahead of or behind the
dot. Selecting raw points by actual DISTANCE traveled
so far, then appending the dot's own real position as
the trail's final vertex, keeps the two in exact sync --
but only once that traveled distance is expressed as a
FRACTION of the smooth path's own total and rescaled
onto the raw path's total (see smooth_total_km above),
rather than mixed directly across the two different
length scales.

## Walker._stop_at.wait_s

Arrived early: the walker stands here, with the small
photo card up, until this piece's narration is done;
then the card grows to fullscreen.
(the small photo card is up while it waits)

## Walker._stop_at.(line 276: `await self._hop_to_next_stretch(index)`)

Glide to the NEXT segment's framing for the new clip.
(the piece's opening - photo beat and hop - is measured
below, once the hop is done, as this piece's voice delay)

## Walker.run.(line 356: `if index % 5 == 0 or index == frame_total - 1:`)

Throttled (every 5 frames, not every single one) so
the CLI's live status line actually moves DURING a
leg's render instead of sitting frozen on whatever
static "rendering leg N" text route2vdo.py's own
per-leg tracker call left it on for the whole
multi-minute walk.

## Walker.run.next_trigger

Unconnected landmark: no camera hop, and no leg cut unless it is a stop-by with a
narration piece of its own (a street photo is "passing" and never cuts) --
the walker keeps moving under the pip card itself
(see `_play_stopby_photo_pause`'s pip_only branch),
so it hands back whichever frame index it actually
got to instead of the one it started on. Capped at
the NEXT trigger's own index (see
`all_trigger_indices`) so a nearby stop-by right
after this pip never gets walked straight past.

## Walker.run.(line 412: `if frame_state["cuts"] > cuts_before:`)

It cut: this new piece needs its own voice delay, or the one beside it stays whatever
an earlier render left there (a stale sidecar made that piece's narration start late).
