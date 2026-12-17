# services/vdoprocessing/overview_settings.py

Notes moved out of `services/vdoprocessing/overview_settings.py`, by the name they explain (first line numbers as of the move).

## module

What the map renderer reads from a run's config, by name, with each setting's default.

A view, not a copy: the pipeline adds cue times, totals and paths to the same dict after the renderer is built, so
every property reads the dict as it is at that moment. Values keep the form the renderer has always used them in.
