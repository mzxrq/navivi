# services/vdoprocessing/spatial_renderer/course_themed.py

Notes moved out of `services/vdoprocessing/spatial_renderer/course_themed.py`, by the name they explain (first line numbers as of the move).

## module

The course overview's fixed furniture in a themed design: title, totals, travel modes, progress strip and the
app's stop-by banners, each where the project's layout puts it (services/hudtheme/layout.py).

## _track_rows

Per picture column, the row of the strip's route: where the two pictures differ, `middle` interpolated over
the columns where they don't (dashes, the chips over it).

## ThemedPanels.__init__.figures

The user's own banners for this clip ("ending" for the finale, else "overview"): still, with the whole
route's figures (their counters read the full trip).

## ThemedPanels.__init__.self.done

The strip with its route travelled, shown up to the traveller, and the route's row in it. bare: per
segment with a picture of its own (a ferry), both strips without it, for while the traveller is there.

## ThemedPanels._beckon

An outline pulsing out of the card at `box`, COURSE_BAR_PULSES times from `since` = 0: it draws the eye to
the figures being spoken while the map stands still.

## ThemedPanels.compose

The panels over `frame` at time `t`, the trace at `dist` travelling by `mode` (None: not yet moving).
The travel-mode bar takes `slide_seconds` to drop in.

## ThemedPanels._progress

The part of the strip already travelled, in its walked picture along the route's own shape (a style
without one: a see-through band), and the traveller at its head until it has arrived (it would hide the E).
