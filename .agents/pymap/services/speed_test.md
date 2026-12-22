# services/speed_test.py

Run once per PC (the app asks when `estimate` says `needs_speed_test`), about 14 s with the browser's start.

## REFERENCE

Seconds of each part on the PC that `render_estimate.REFERENCE_RATES` were measured on. Change the two together: `scale` is only the
ratio between this PC and that one. Changing a part's work (`_PAGE`, `_SHOTS`, the encoder settings) needs a new value here.

## run

A part that fails is saved as null and scales nothing, and counts as done: it would fail the same way on every start.
