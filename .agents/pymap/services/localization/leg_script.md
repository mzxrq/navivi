# services/localization/leg_script.py

Notes moved out of `services/localization/leg_script.py`, by the name they explain (first line numbers as of the move).

## module

Turn-by-turn leg scripts for the "course" style (the user's reference, see
.agents/scratch/course-type/reference_scripts.md): each stop's arriving script
gives the way from the previous stop, read off the leg's own line; its
attraction script opens by naming the place.

## SIMPLIFY_STEPS_M

Douglas-Peucker tolerances tried in turn until the leg has at most MAX_TURNS
turns: GPS wiggles and a road's gentle curves are not turns.

## leg_turns

The leg's turns, each with the heading it leaves on and how far it runs:
{"heading": first heading, "first_run": metres, "turns": [{"angle",
"heading", "run", "to_end"}], "length": metres}.

## BRIEF_STARTS

The brief arriving script: 2-5 sentences (start, a long straight, at most two
real turns or one summary of many, arrival), worded differently at each stop.

## BRIEF_MANY_TURNS

Many turns, told as one line; the first sentence already gave the heading. Varied per stop: one line repeated at
every leg sounded mechanical (2026-10-23).

## brief_directions

The way to go in 2-5 sentences: the heading, how far it feels, the
main turns only and, off foot, how it is travelled.

## _arrivals

{id(waypoint): arriving text}. An unconnected stop-by is told from the
previous stop to where the leg passes nearest it; when the walk pauses
there (stopby_visits: the course style, with a photo), the next stop is
told from the stop-by, as after a connected one.

## build_leg_scripts

[{"id", "name", "arriving", "attraction"}] for every waypoint: the
suggested text, None where nothing should change. Nothing is written.
