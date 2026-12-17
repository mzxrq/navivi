# services/mapfetcher/mappacing.py

Notes moved out of `services/mapfetcher/mappacing.py`, by the name they explain (first line numbers as of the move).

## module

Route Pacing Service (map_pacing.py)
---------------------------------------------------------------------------
Handles route pacing and time interpolation for map rendering.
----------------------------------------------------------------------------

## RoutePacingProcessor.compute_segment_durations

Compute segment durations based on waypoints and route geometry.

Without seg_modes/mode_speeds_kmh, each leg's on-screen time is
purely proportional to its GPS distance — a long, fast ferry
crossing then gets allocated MORE time than a short walking leg,
the opposite of how it actually feels in real life. When both are
given, each leg is weighted by distance/speed (i.e. its real-world
travel time) instead of raw distance, so a fast leg is compressed
on screen relative to a slow one of similar length.

max_segment_seconds caps any single leg's on-screen time — the
proportional split above is relative to the OTHER legs in this
route, so one unusually long-distance leg (a multi-km walking
stretch, say) can still end up dragging on for a very long time
even after the mode weighting, simply because it's much longer
than its neighbors. The cap keeps navigation feeling brisk
regardless of how any one leg's distance compares to the rest.
