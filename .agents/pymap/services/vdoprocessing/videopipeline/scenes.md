# services/vdoprocessing/videopipeline/scenes.py

Notes moved out of `services/vdoprocessing/videopipeline/scenes.py`, by the name they explain (first line numbers as of the move).

## module

The intro, the outro and the finale as `Scene`s (docs/ADDON_PLAN.md Phase 3.2).

Each wraps the step that already makes the clip and answers in `Clip`s, so the pipeline runs them the way a scene
runner will (3.3). The steps keep their own on/off checks (`enable_intro`, `enable_outro`, `enable_finale`) and never
raise: a scene that could not be made returns no clips and the video goes on without it.

## _made

The scene's clip: finished (narration, captions, texts) when the earlier stages left their result on the note board
as `ctx.shared["narration"]` (see `timeline_step.legs_clips`), else bare, as the pipeline still hands the timeline's
name-based adapter only paths (the runner, docs/superpowers/plans/2026-12-09-clip-runner.md).

## _route_paths

The overview and every leg come out of ONE render (`render_route_video`: the route geometry, the map tile and the
checkpoint are shared), made by whichever of the two scenes runs first and kept on the note board for the other.
`ctx.shared["route"]` holds that render's arguments.

## LegsScene

Every leg piece in travel order with the attraction clips beside the legs that arrive at them.

`ctx.shared["narration"]` (what the earlier stages made, see `timeline_step.legs_clips`) makes the clips complete:
their narration, captions, texts and the dissolves between legs. Without it they are bare, as the pipeline still
hands the timeline's name-based adapter only paths (the runner, docs/superpowers/plans/2026-12-09-clip-runner.md).

## LegsScene.render.narration

A leg cut into pieces by a stop-by gets each piece's own target narration (leg_pieces.py), padding the piece
first where that narration runs longer; the clips are then made from the padded files.

## AttractionsScene

A video per stop photo (ComfyUI/Wan2.2 or the CPU move), made before the route is rendered because the intro and
the legs read them. They are placed beside the legs that arrive at them, so this scene is not an entry of the
project's scene list. `ctx.shared["attractions"]`: the narration lengths and paths of the attraction clips.

## SubCourseScene

The sub course: its own voice, clips and timeline, added after the main course. It returns no clips: its
`timeline.json` path goes on the note board as "sub_timeline" and `append_sub_course` merges it.
shortcut: until the runner places clips itself, the merge stays on the finished timeline file.

## builtin_scene

A scene that ships as a built-in add-on (`services/addons/builtin/<id>`), made through the registry the way a
user's would be. A missing or broken one stops the render before any work: the video would silently lack its legs.
