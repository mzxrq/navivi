# services/config/upscaled_images.py

Notes moved out of `services/config/upscaled_images.py`, by the name they explain (first line numbers as of the move).

## module

Points waypoint photo paths at their upscaled copies (see
videopipeline/upscale_step.py), in memory only. map.json lists original ->
upscaled; job_config.json itself always keeps the original paths.

## apply_upscaled_images

Swaps each waypoint photo for its upscaled copy where one exists.
Returns {upscaled: original} so the caller can undo it before saving.

## _here

`map.json` holds whole paths, so the list of a copied, moved or imported project named the old folder and matched nothing.
The first photo clip then wrote it anew, the photos' paths changed, and every walk made before that was out of date.
