# services/vdoprocessing/spatial_renderer/overview_timing.py

Notes moved out of `services/vdoprocessing/spatial_renderer/overview_timing.py`, by the name they explain (first line numbers as of the move).

## module

Cue timing for the overview animation.

The overview narration's {start} / {n} / {end} cue tags (see localization/cues.py)
are turned into seconds from the real audio (audio_step), and the animation is
retimed here so the traveler is at stop n when the voice reaches {n}. Only the
cues drive it - nothing is sped up to fit the length of the voice.

Pure functions, no rendering: overview.py applies them.

## intro_card_hold_frames

Frames the start/end cards stay fully shown: at least
OVERVIEW_INTRO_CARD_MIN_SECONDS, and when the {start} cue comes later, long
enough that they finish sliding out on it (the walk sets off on the cue).

## intro_frame_count

Frames the intro (clean beat, cards sliding in, hold, sliding out) takes:
mirrors the writes at the top of render_overview.

## MIN_SECONDS_AFTER_LAST_CUE

The walk runs at least this long after the last cued stop: what is left of
the route (stops nobody talks about, the way back) still has to be travelled.

## animation_frames

How many frames the walk needs at least so the cued stops fit: it ends
at the {end} cue, or a little after the last {n} cue. `start_frames` is the
video's length before the walk starts. 0 when the cues say nothing.

## MAX_WALK_SPEEDUP

The walk between two stops is never made more than this many times faster
than its natural pace to meet a cue. Raised from 1.5 - too low a cap meant
a short-real-distance leg with a tight way-line budget landed the walker
late relative to its own {n} cue (the voice already naming the stop before
it visually arrives) more often than it should.

## stop_targets

Frame (within the walk) each numbered stop has to be reached at.

`natural` is the frame each stop is reached at with no retiming, by stop
number. A stop whose {n} cue exists is pinned to its time; the others keep
their place relative to their neighbours. Targets are strictly increasing
and stay inside the walk. `holds`: frames the popups/stop-by batches shown
before a stop add to the video ahead of it (they are not part of the walk),
taken off its cue so the stop is reached at the cue in the finished video.
`min_leg_frames`: no leg is walked faster than this, however short it is
(a few hundred metres between stops would otherwise flash past, their
cards piling up at once) - the stop is reached late rather than rushed.

## stop_targets.value

must never win against the speed floor above: that would rush
the walker past MAX_WALK_SPEEDUP just to fit the cap, the exact
"rushed" look slowest_allowed exists to prevent. When the two
conflict (a short cap on a leg cues demand be walked slowly),
the speed floor wins and the stop is reached late instead.

## stop_targets.ceiling

Squeezed against the end of the walk: pull earlier stops back so every
one still fits before the last frame. Kept at least MIN_STOP_GAP_FRAMES
apart even while squeezing (not just 1 frame) - this pass runs
unconstrained by slowest_allowed above, so without this floor it could
cram several stops on top of each other whenever the walk is too short
for every cue to fit, instead of spreading the squeeze evenly back.

## warp_controls

(target frames, natural frames) control points, from the walk's start to
its end through every retimed stop; both strictly increasing. The walk is
`total` frames long afterwards, out of `source_total` (default: the same).

## warp_path

Resamples the walk so frame xs[i] shows what frame ys[i] showed: the
traveler speeds up or slows down between stops, the route shape is kept.
`out_len` frames come out (default: as many as went in).

## cap_segments

Shortens every leg longer than `cap_frames` (the frames between two
consecutive waypoint `marks`, which start at frame 0 and end at the last)
down to the cap by playing it faster; shorter legs are untouched.

## MIN_SUMMARY_HOLD_SECONDS

After the walk the overview plays its ending: the recap (every card, held for
the end popup's freeze_seconds), the summary card fading in and held, the
highlight on the start point (a lead-in push, a wait, the start photo's hold)
and a last pause. The narration's closing line plays over it. The summary
hold and the last pause stretch or shrink so the video ends with the voice;
they never go below these, so the ending stays readable.

## AUDIO_MATCH_TOLERANCE_SECONDS

The video may run this far past the voice (or stop this far short of it -
the mux then holds its last frame) and still count as matching.

## fit_ending

(summary hold, last pause) so the rest of the ending - `fixed` seconds
that cannot change, plus these two - lasts `remaining_audio` seconds (the
closing line still to be spoken). Shrinks the summary hold first, then the
pause, never below their minimums; a longer line stretches the summary hold.
