# services/render_estimate.py

How long a render takes: the pieces it makes (`render_pieces.py`) times this PC's own speed for each kind (`render_timings.py`).

## estimate

`stages` and `total_seconds` are the next render; `full_…` is one that makes everything again ("Make everything again", "Make
cards editable"). A piece whose kind and size this PC has made before counts as measured, so low = high; for the rest
`REFERENCE_RATES` gives a middle value and `_LOW`/`_HIGH` the range around it.

## REFERENCE_RATES

Measured on the development PC (12 cores, no graphics card). `stage|…` is what a stage does around its pieces. A photo clip has a rate per effect
(`clip|still`, `clip|parallax` …): the 3D photo takes about ten times as long as a still. One with no rate here uses `clip`, the 3D photo's.

## Speed
The same for one part of the editor's timeline. `stage|job:<kind>` is what `make <kind>` does around its pieces: starting
Python (about 2 s), reading the project, joining, and listing the timeline again. `measured` turns false when something that
is still to be made was never timed here, so the app can say the time is a rough guess. An export size never made goes by the
nearest one that was, by its pixels.

## _voice_seconds

The engine formulas give one narration; loading the model is a piece of its own (`voice_start`), so their startup is taken off.
