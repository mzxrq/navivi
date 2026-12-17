# services/vdoprocessing/shot_marks.py

Notes moved out of `services/vdoprocessing/shot_marks.py`, by the name they explain (first line numbers as of the move).

## module

What the app reads back from a finished AI camera move: where its first shot ends, and how many source pixels a
photo's close shot has. Core, so kept clips still fit when the LTX add-on is not installed.

## source_size

(w, h) of the photo before upscale_step enlarged it (looked up in its
upscaled/map.json), turned to the upscaled photo's orientation.

## first_shot_end

Where the clip's first shot ends (the dissolve into the close shot
starts); None when it is one shot. Clips made before the sidecar: the close
shot is the last LTXV_FRAMES, found by the picture change across its
dissolve (2026-10-09 on project sdf: two-shot clips 1.17-2.53, walks alone <=0.98).
