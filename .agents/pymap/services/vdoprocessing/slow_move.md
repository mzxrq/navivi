# services/vdoprocessing/slow_move.py

Notes moved out of `services/vdoprocessing/slow_move.py`, by the name they explain (first line numbers as of the move).

## module

Fills an attraction clip's gap before its narration ends with a slow camera
move over its own last frame, instead of freezing that frame.

A Wan clip covers only a few seconds (tuning.COMFYUI_MAX_FRAMES, times
COMFYUI_EXTEND_MAX_SEGMENTS); longer narration used to hold the last frame
still for the rest. Continuing the preset's direction as a plain 2D move on
that frame keeps the picture moving without generating anything new, so it
cannot drift or invent objects the way extra Wan segments do.

## _MOVING

The presets that get a slow tail (every editor move; "none" is a still).
The tail itself doesn't follow the preset: each clip picks a random gentle
drift (see _random_drift), always on a slow push-in, which keeps the frame
edges out of view while drifting. Zoom In/Out are jump cuts and hold instead.
Dollies too since they became LTXV (2026-10-07): a 4 s dolly-out then sat
frozen for 6.4 s of 西ノ庄駅's narration.

## _random_drift

(dx, dy, zoom per second): a random direction, a random share of the
push-in's margin (so it never shows an edge) and a random speed around
tuning.ATTRACTION_SLOW_MOVE_ZOOM_PER_SEC.

## _progress

Seconds' worth of movement done by time t of a gap-long move: full
speed from the join (so it carries straight on from the clip), slowing
linearly to a stop over the last `ease` seconds.

## zoom_out_scales

(the whole clip's starting zoom, [zoom of each tail frame]): the tail
eases from that zoom back to exactly 1.0 (the full picture) - full speed
from the join, slowing to a stop at the end (see _progress). The zoom is
tuning.ATTRACTION_SLOW_MOVE_ZOOM_PER_SEC's worth of the gap, at most
ATTRACTION_SLOW_MOVE_MAX_ZOOM_OUT.

## _extend_with_zoom_out

video_path shown slightly zoomed in, then a slow centred zoom-out over
its last frame back to the full picture, lasting `gap` seconds. The Wan
part and the tail go through the same scaling, so the join doesn't move
by even a pixel. One encode, no separate tail file.

## _extend_with_photo

video_path dissolving into the original photo (cover-framed to the clip),
held still for the remaining `gap` seconds.

## _extend_with_reverse

video_path followed by itself played backwards, then forwards again, and so on (a boomerang)
until `gap` more seconds have passed. Each join is the same frame, so nothing jumps; the repeated
frame at a join is dropped. One re-encode of the joined list.

## _write_push_in_tail.m

Sub-pixel affine (scale about the moving centre), so a very
slow move glides instead of stepping a whole pixel at a time.

## extend_with_slow_move

video_path followed by a slow move over its last frame (or, with style
"photo", the original photo held still), lasting until target_duration.
Returns output_path, or None when there is nothing to add, the preset
doesn't move, or anything fails (the caller then keeps the old last-frame
hold).
