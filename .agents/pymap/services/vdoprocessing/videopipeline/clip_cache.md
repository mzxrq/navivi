# services/vdoprocessing/videopipeline/clip_cache.py

Notes moved out of `services/vdoprocessing/videopipeline/clip_cache.py`, by the name they explain (first line numbers as of the move).

## module

Reuse of the intro/outro clips: each one is rebuilt only when what it is made from changed.

The fingerprint covers the inputs passed in, the size and mtime of every file they name (photos,
route clips) and of the code that draws the clip, so a code or tuning change rebuilds it too.
Stored in <project>/.navivi/clip_inputs.json, one entry per clip filename.
