# services/vdoprocessing/videopipeline/upscale_step.py

Notes moved out of `services/vdoprocessing/videopipeline/upscale_step.py`, by the name they explain (first line numbers as of the move).

## module

Step 2c: upscales waypoint photos smaller than the video frame, so the
fullscreen pop-ups and Wan's input aren't soft.

ESRGAN in the bundled ComfyUI, one photo per job. Kept inside 8 GB of VRAM:
the input is shrunk to IMAGE_UPSCALE_MAX_SIDE / scale first, the node tiles
at 512 px and assembles its output on the CPU, and a photo goes to a CPU
Lanczos resize instead when free VRAM is under IMAGE_UPSCALE_MIN_FREE_VRAM_MB
or the model can't be had (tuning.IMAGE_UPSCALE_MODEL, downloaded on first
use from tuning.IMAGE_UPSCALE_MODELS). Results are cached by content under
assets/image/upscaled/ and listed in map.json; the originals are untouched
(services/config/upscaled_images.py swaps the paths on load).

## ensure_model

The upscale model's path, downloading it first if it's missing.
None when it can't be had (unknown name, offline, bad checksum).

## _upscale_photo

Upscales one photo into `out`: on the GPU (ComfyUI) when it can, else on the CPU. Counts how it went
in `result`; a photo that cannot be upscaled keeps its original.

## upscale_waypoint_images

Writes upscaled copies of the project's small waypoint photos and
map.json. Returns counts plus the original -> upscaled map.

## upscale_waypoint_images.(line 243: `if force or any(not output_is_valid(cached_path(pr`)

Only when a photo really goes to ComfyUI: an all-cached run used to
interrupt another process's job on the shared server.
