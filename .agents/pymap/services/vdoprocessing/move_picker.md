# services/vdoprocessing/move_picker.py

Notes moved out of `services/vdoprocessing/move_picker.py`, by the name they explain (first line numbers as of the move).

## module

Picks an attraction photo's second shot from what the photo shows, instead
of at random (ATTRACTION_SECOND_SHOT = "auto").

CPU only: the Depth-Anything map the 3D photo already uses, plus edge
density. Each candidate move is scored from a few measurements; near-ties
are broken by a seed from the photo, so a rerun picks the same move.

## measure.centre

Interest: what stands out (spectral-residual saliency), weighted to the
middle (where people frame the subject); the nearest things are usually
ground or a cut-off foreground branch.

## measure.far

Path: in the central half, a far opening that isn't sky, with near
ground climbing into it - a street, a corridor, steps, a gate.
