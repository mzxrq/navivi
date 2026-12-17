# services/vdoprocessing/pydeckrecorder/frame_sink.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/frame_sink.py`, by the name they explain (first line numbers as of the move).

## module

Where a walking leg's frames go: an ffmpeg process fed JPEG screenshots, which a stop-by's photo pause can
cut into a further "_cont{n}" file mid-leg (the page keeps running, only the sink changes).

## FrameSink

`proc_ref` is the current clip ({"proc", "temp_path", "real_path"}), `produced_paths` every clip so far,
`frame_state` the frames written ({"count", "last", "cuts", "clip_start"}): the opening's length (see
start_cue_seconds) is measured from it, not predicted.

## FrameSink._spawn_ffmpeg.(line 40: `from services.vdoprocessing.vdoexporter import Vid`)

Encodes into a private temp file in out_path's own directory
(same convention as VideoExporter, which the overview/waypoints
renderers already use), not out_path itself -- see
`finalize`, the only place that ever touches out_path, so
a render killed mid-stream leaves only that throwaway temp file
behind instead of a half-written/corrupted final video.

## FrameSink.finalize

Closes the CURRENT clip's ffmpeg process and, only once it's
confirmed a clean exit, atomically renames its temp file onto its
real target path -- the one moment that real path is ever touched.
A crash/nonzero exit instead deletes the temp file, leaves whatever
was already at the real path untouched and raises: the caller must not
record that older file as this render's result.

## FrameSink.cut

Finalizes the current file and opens a fresh one for `write` -- see
`_play_stopby_photo_pause`, the only caller. The continuation keeps
this leg's "02_waypoint_{N:02d}_" prefix with a "_cont{n}" suffix, so
timeline_step.py's filename parse still resolves it to this leg.
