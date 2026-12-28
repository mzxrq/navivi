# services/cli/gps_commands.py

Notes moved out of `services/cli/gps_commands.py`, by the name they explain (first line numbers as of the move).

## module

Isolated CLI commands for pipeline Step 1 (GPS parsing) and the
overview/residential video rendering steps.

## test_gps

Runs GPS parsing only (pipeline Step 1) — isolated so editing just
raw_track.gpx/job_config.json's GPS-related settings can be checked
without paying for TTS/attraction/video/subtitle stages. Every other
test_* function across services/cli/ is this same one-step-only shape
for its own pipeline step — together they cover all 5 of
run_full_pipeline's steps individually, so a change scoped to one
step/file doesn't require re-running the whole pipeline to check it.

## _existing_narration

Narration lengths / pauses / overview cues from the audio on disk, with
the per-waypoint cue times stored (no TTS). Cues are left out when the
project turns them off (settings.use_narration_cues=false).

## test_overview_video

Runs GPS parsing + route video rendering only, to sanity-check the
overview map animation without paying for TTS/attraction/subtitle
stages. render_mode="overview" also skips residential entirely (no
per-leg residential map tile fetches, no residential clips rendered) —
this really is overview-only now, not both bundled together.

## test_overview_video.audio

The overview follows its narration's cues: read the audio already made
(never generated here) so this stand-alone render matches the full pipeline.

## test_overview_map

Fetches just a map image of the overview's framing - the same bounding
box, padding (tuning.OVERVIEW_PADDING_BY_SPAN_KM) and crop the real
render uses - and saves it, without rendering any video. Raster tiles on
the CPU (the video itself uses the 3D map), so it takes seconds and is
the quick way to check how a padding change frames the route.
Defaults to <project>/assets/image/map/overview_map_preview.png (never the
pipeline's own map_background.png, so a preview can't clobber it).

## test_residential_video

`leg_file`: render only the leg whose clips are 02_waypoint_<NN>_* (the timeline's "Make again"), with every
other leg still worked out so it matches a full render.

Runs the per-waypoint leg-by-leg render only, to sanity-check the
residential animation without paying for the overview, TTS, or subtitle
stages. Always goes through render_route_video (render_mode=
"residential", so the overview animation itself is never rendered) and
lets RouteAnimator.render() pick the engine from job_config.json's
settings itself (use_pydeck_pedestrian, defaulting to the GeoJsonLayer
chase camera, else the flat 2D SpatialRenderer).
`fps`/`speed_kmh` are accepted for backwards compatibility with
existing callers but no longer used — render_route_video derives both
from job_config.json itself (settings.fps, per-leg mode speeds).
`leg_index`: render only that ONE leg (0-indexed, in travel order) —
see render_route_video's own docstring. Leave None to render every leg.

## _estimated_voices
A walk can be planned before its voice is made: it is then as long as the voice is expected to be.

## _estimated_voices

The plan of a walk and its recording must be given the same lengths, or the plan is never found up to date. So stop 0 gets no estimate
(no walk leads to it), and a missing length stays as it is.
