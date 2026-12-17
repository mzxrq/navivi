# services/vdoprocessing/parallax_generator.py

Notes moved out of `services/vdoprocessing/parallax_generator.py`, by the name they explain (first line numbers as of the move).

## module

Cinematic 3D camera move over the real photo: nothing is generated, so
nothing can appear, move or warp, and signs stay sharp.

Depth-Anything-V2 (tuning.PARALLAX_DEPTH_MODEL) estimates depth once and the
photo is split into depth layers, far to near. Each layer keeps its own
per-pixel depth and has what nearer layers hid filled in (classical
inpainting), so a near object can slide past without stretching. Every frame
re-projects the layers through a camera that trucks/dollies (near things move
and grow more), with motion blur, a focus pull from the foreground onto the
subject, a light vignette and film grain. Prototype:
services/model/depth_parallax_pan.py.

## camera

(tx, ty, tz) at eased progress p: truck in frame widths/heights for a
depth weight of 1, dolly as extra scale for a depth weight of 1.

## walk_camera

(tx, ty, tz, roll degrees) at time share t of a POV walk: a steady dolly
forward, the view dipping on every step, swaying and rolling every two.

## _lama_model

The LaMa TorchScript model on the CPU, downloaded on first use; None
when it can't be had.

## _fill

image with `hole` (uint8 mask) filled from its surroundings. `learned`:
LaMa when available (photo texture); otherwise OpenCV's Telea at a
quarter size (fine for depth, smears on photos).

## build_layers

Far to near. Layer k shows everything at least as near as its range
(alpha), with anything nearer than its range filled in behind, so what a
nearer layer reveals as it moves is layer k's own surroundings.

## build_layers.ground

Split at the natural foreground/background break, so a pole or a
sign stays whole in one layer instead of being torn between two.
The sky (near 0) is left out, or the break found is sky vs scene.

## build_layers.pad

Generous fill margin: soft depth edges otherwise leave a ghost copy of
the near object in the layer behind it.

## _Projector

Per-clip constants: each output pixel's spot in the covered photo, and
each layer's depth weight there.

## _Projector.__init__

rigid: each layer moves as one flat card at its median depth, so a
sign spanning a depth gradient can't shear.

## _focus_depths

(start, end): the nearest things in view, then the subject - the
middle of the frame, where the main building or sign usually sits.

## render_views_to_files

render_views in a child process, each view saved as a PNG: depth and LaMa
RAM only goes back to Windows when the process exits (in the pipeline it
stayed held, 7.6 GB, and starved the next LTXV shot - 2026-10-07).
