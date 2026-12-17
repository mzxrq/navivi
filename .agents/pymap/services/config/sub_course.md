# services/config/sub_course.py

Notes moved out of `services/config/sub_course.py`, by the name they explain (first line numbers as of the move).

## module

The project's sub course as a small project of its own, so the per-stop steps (voice, subtitles, attraction clips,
legs) run on it unchanged: `<project>/.navivi/sub_course/job_config.json` (the app writes job_config's `sub_course`,
src/utils/courses.ts). Its waypoints are the branch stop, the sub stops and, when it rejoins the main course, the main
stop it ends at. Those two main stops are already shown in the main video: no photo clip, no attraction narration, and
the branch stop says nothing (the first leg speaks the stop it walks toward).

## sub_course_overview

What the main overview needs to play the sub course after the main course: its track [(lat, lon)], its
stops (anchors marked), the main stop it leaves from (`from_index`) and its title. None without one.
