# services/vdoprocessing/video_frames.py

Notes moved out of `services/vdoprocessing/video_frames.py`, by the name they explain (first line numbers as of the move).

## module

Reading a clip's frames and the ffmpeg command that encodes raw frames: what the per-frame clip filters share
(colour match, sign lock, slow move, the 3D photo move).

## clip_end_frames

(first frame, last frame) of a clip as PNGs in `out_dir`, or None when either cannot be read.

Each file is named after its own picture, so a remade clip gives new names and the legs showing it re-render.

`<clip>.json` beside them notes the clip's size and time, so an unchanged clip is not opened again: planning one walk
looks at every walk's neighbours, 1.1 s a clip.
