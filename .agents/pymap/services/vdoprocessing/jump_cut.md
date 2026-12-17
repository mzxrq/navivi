# services/vdoprocessing/jump_cut.py

Notes moved out of `services/vdoprocessing/jump_cut.py`, by the name they explain (first line numbers as of the move).

## module

A photo's AI wide frame: the photo in the middle with SDXL-outpainted surroundings (ATTRACTION_AI_SURROUNDINGS),
used by the LTXV moves; and the upscaled copy of a small photo. (Named after the removed jump cut style.)

## upscaled_photo

The photo's upscaled copy, upscaling it first if it hasn't been yet.
The photo itself when it is big enough, upscale is off, or it fails.

## outpaint_wide

out_w x out_h: the photo (cover-framed) at JUMP_CUT_TIGHT in the middle,
SDXL fills the ring, then the real photo is pasted back over the middle.
Raises on any failure.

## _run_outpaint

In a child process: SDXL's RAM only comes back to Windows when it exits
(in-process, 7.5 GB stayed held and starved the LTXV walk after it).

## ai_wide

The photo's outpainted wide frame at out_w x out_h, None when off or on
any failure. Kept once per photo at LTXV size (a rerun skips SDXL); other
sizes are scaled from it with the real photo pasted back sharp.
