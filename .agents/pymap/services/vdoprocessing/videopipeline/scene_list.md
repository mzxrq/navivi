# services/vdoprocessing/videopipeline/scene_list.py

Notes moved out of `services/vdoprocessing/videopipeline/scene_list.py`, by the name they explain (first line numbers as of the move).

## module

Which scenes make up a video, in what order (docs/ADDON_PLAN.md 4.5).

A project may carry `"scenes": [{"use": "navivi.intro"}, ...]` in job_config.json. Without it the list is built from
the settings so that it is exactly today's video: intro, overview, legs (each with its attraction clips), finale,
outro, then the sub course. The settings still switch a scene off (`enable_outro: false` makes no outro, whatever the
list says); the list says what is part of the video at all.

The order of the list is the order of the video: the timeline places each scene's clips in it (`timeline_step`). Two
rules stay until narration may start in an earlier scene (`ScenePlan.narration_starts_in_previous`): the intro, if
listed with the overview, comes right before it (the overview's voice starts on it), and the sub course, if listed, is last
(it is merged in before the outro).
shortcut: only the built-in scenes can be listed. Scene add-ons join in Phase 4.
