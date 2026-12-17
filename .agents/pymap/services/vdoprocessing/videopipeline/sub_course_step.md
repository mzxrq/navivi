# services/vdoprocessing/videopipeline/sub_course_step.py

Notes moved out of `services/vdoprocessing/videopipeline/sub_course_step.py`, by the name they explain (first line numbers as of the move).

## module

The sub course's clips: the main pipeline's per-stop steps run again on its own small project
(services/config/sub_course.py), inside the route stage, then its clips go into timeline.json before the outro.

## render_sub_course

Makes the sub course's voice, subtitles, attraction clips and legs; returns its own timeline.json, or None
when the project has no sub course. The main project's config is active again afterwards.

## append_sub_course

Puts the sub course's clips into timeline.json after the main course (before the outro), the first one
carrying the sub course's name as a still title.
