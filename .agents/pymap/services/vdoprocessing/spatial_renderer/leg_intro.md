# services/vdoprocessing/spatial_renderer/leg_intro.py

Notes moved out of `services/vdoprocessing/spatial_renderer/leg_intro.py`, by the name they explain (first line numbers as of the move).

## LegIntro._play_leg_wide_intro

Holds this leg's wide establishing shot, then crossfades (scale-
free — both tiles already share the same canvas size) into the
close/tight tile the rest of this leg's clip will animate on top
of. A no-op when this res_data has no wide tile (only a leg's
first chunk ever does — see mapfetcher.py's is_first_chunk_of_leg)
or the wide tile can't be read/doesn't match current_bg's size.

## LegIntro._play_leg_wide_intro.wide_bg

Both tiles are fetched at the same output_size, but
current_bg may have been snapped to even dimensions after
the wide tile was already saved — resize rather than skip
the whole intro over a 1px mismatch.

## LegIntro._play_intro_popups

Holds the departure and arrival pins (each with a leader-lined photo card) on the still map before the
route animates; returns the frame as the new preview base.

## LegIntro._play_intro_summary

Slides this leg's summary card up before the traveler moves, so the viewer knows where it is headed.

[NOTE] Only the entrance plays here; hold and exit are composited onto the real animation's first
frames (_composite_intro_card). The hold covers the whole animation, so the exit frames are reserved
but never reached: the arrival cuts to its own fresh summary.
