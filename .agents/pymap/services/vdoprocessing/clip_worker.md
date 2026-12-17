# services/vdoprocessing/clip_worker.py

Notes moved out of `services/vdoprocessing/clip_worker.py`, by the name they explain (first line numbers as of the move).

## module

Attraction work for one photo in a short-lived child process.

Everything a photo loads (depth and LaMa for 3D keyframes or the fallback,
RapidOCR for sign lock, whole clips of frames for the walk checks) stays held
by a Python process until it exits - in the pipeline it grew to 7.6 GB and
starved the next LTXV shot (2026-10-07). One child per job hands it all back to
Windows. The child stops if the pipeline that started it goes away (cancel),
and stops the ComfyUI server it started, so nothing keeps running on the GPU.

## run

Runs `job` ({"kind": "clip" | "signlock", ...}) in a child and returns
its result. Raises when the child fails or leaves no result.
