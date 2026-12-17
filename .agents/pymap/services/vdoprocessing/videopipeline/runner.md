# services/vdoprocessing/videopipeline/runner.py

Notes moved out of `services/vdoprocessing/videopipeline/runner.py`, by the name they explain (first line numbers as of the move).

## module

Joins the scenes' finished clips into the video (docs/superpowers/plans/2026-12-09-clip-runner.md, slice 4).

The scenes make their clips (`timeline_step.scene_clips` / `legs_clips`); this only puts them in play order and sets the
dissolves between scenes from each clip's `scene` tag, then hands them to `build_timeline_from_clips`. It renders nothing.

## assemble

The clips in play order (the caller's order) with the dissolves between scenes set. Dissolves inside the legs
scene were set when its clips were made (`timeline_step._leg_dissolves`); these overwrite them where a scene ends.

## build

Writes timeline.json for the scenes' clips: `in_order`, `assemble`, `page_compose.compose` (only when the project
has layout sections), then `build_timeline_from_clips`.
