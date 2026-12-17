# services/vdoprocessing/shot_builder.py

Notes moved out of `services/vdoprocessing/shot_builder.py`, by the name they explain (first line numbers as of the move).

## module

An attraction clip as a few short Wan shots, each started from the original
photo with a different camera move (tuning.ATTRACTION_SHOT_MOVES), each cut
where clip_qc finds it stops being the photo, easing to a stop before a hard
cut. Whatever narration is left is a depth-parallax move over the photo.

Every shot starts from the photo, so nothing drifts from shot to shot the way
last-frame chaining did.

## settle

frames whose last ATTRACTION_SHOT_SETTLE_SECONDS play over twice as
long, slowing to a stop (frames blended), then a short hold. Trimmed from
the end first if the result would exceed max_frames.

## _write.err

[NOTE] ffmpeg's messages go to a file, not a pipe nobody reads while frames are being written: a flood of warnings
would fill the pipe and hang both processes.

## build_shots

Writes the clip to output_path (1920x1080, tuning.COMFYUI_FPS) lasting
duration_sec. Raises only if nothing at all could be made.
