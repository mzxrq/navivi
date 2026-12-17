# services/vdoprocessing/stopby_visits.py

Notes moved out of `services/vdoprocessing/stopby_visits.py`, by the name they explain (first line numbers as of the move).

## module

Whether the walk visits a stop-by.

A connected stop-by (connectToRoute) is always visited: the leg pauses there
on a fullscreen photo, it has its own narration and attraction clip. An
unconnected one is only passed. The "course" overview type (settings.
overview_style) visits every stop-by that has a photo, connected or not: the
leg pauses at the nearest point of the route. The pipeline sets this once per
run (set_visit_all_stopbys), the same way audio_step.set_route_only_legs works.

## visits_stopby

A stop-by the walk stops at (see the module docstring); False for any
other waypoint and for one skipped in video export.
