# services/vdoprocessing/videopipeline/pipeline.py

Notes moved out of `services/vdoprocessing/videopipeline/pipeline.py`, by the name they explain (first line numbers as of the move).

## STAGES

The stages in the order run_full_pipeline announces them; sent to the app first (tracker.announce) so it names stage n
from this list, not from the stage's title. A skipped stage still announces itself. The labels are English, for an
app that has no translation of an id.

## _generate_voice.(line 132: `set_route_only_legs(run.attractions_on)`)

The script's own timing cues ({start}/{arrive}/{end}) tell the video where
the voice is: the walker has to have arrived by {arrive}. They are never
spoken. settings.use_narration_cues=false ignores them; a script without
any uses the "at most 3 s early" rule. Scripts that have none get default
cues (stored beside job_config.json): on by default
(tuning.DEFAULT_AUTO_NARRATION_CUES), settings.auto_narration_cues=false
turns it off.
With attraction videos on, each attraction clip speaks its waypoint's
attraction text, so a leg speaks only its route (arriving) text -
otherwise the same attraction text played twice, leg then clip.

## _generate_voice.(line 135: `set_visit_all_stopbys(storyboard_of(overview_style`)

"Whole route first" (overview_style "course"): every stop-by with a photo
is visited - narrated, a fullscreen photo in its leg, its own clip.

## _generate_voice.(line 145: `add_overview_cues(config_path)`)

{n} / {go} for a hand-written overview script, so the overview stops at
each waypoint while it is described (on by default:
tuning.DEFAULT_AUTO_OVERVIEW_CUES; settings.auto_overview_cues=false turns it off).

## _generate_voice.(line 156: `tracker.show("Stopping TTS server...")`)

[NOTE] [TTS] Force-stop the TTS server now instead of leaving it to its
idle timeout — otherwise it stays loaded in VRAM while the attraction
step's ComfyUI/Wan pipeline and the renderer below start competing for
the same VRAM right after, which can overcommit a tight GPU budget.

## _generate_subtitles

Stage 2b: the subtitle files, carrying the same cue-free text the audio speaks.

`waypoints` is a copy, so nothing added here leaks into job_config's own waypoints.

## _upscale_photos

Stage 2c: small waypoint photos get an upscaled copy; JobConfigManager then hands
every later step those paths (job_config.json keeps the originals).
Off with settings.upscale_popup_images=false, and always under skip_rich_media.

## _upscale_photos.(line 209: `if not run.attractions_on or tuning.ATTRACTION_CLI`)

Clip workers start their own server: one owned here couldn't be
restarted by them between LTXV sampling and decoding.

## _generate_attraction_clips

Stage 3: an attraction video per stop photo (ComfyUI/Wan2.2, or the local fallback).

Opt-out per project via job_config.json's settings.enable_attraction_videos
(default True — unset/existing projects keep generating them as before).
Off skips the whole ComfyUI/Wan2.2 (or local pan/zoom fallback) step
entirely — the slowest, most GPU-heavy stage in the pipeline — for a
project that only wants the route/overview video.

## _generate_attraction_clips.(line 241: `from services.vdoprocessing.comfyui_i2v_client imp`)

Same VRAM-contention reasoning as the TTS server above — the
attraction step's ComfyUI/Wan pipeline would otherwise stay loaded
into the renderer below via its own idle timeout.

## _generate_attraction_clips.(line 249: `tracker.show("Cooling down GPU before video render`)

[NOTE] [GPU] See tuning.GPU_STAGE_COOLDOWN_SECONDS — a brief pause
here before the Chromium/WebGL render stage starts, giving the GPU
a moment to release VRAM/thermal load from the diffusion stage
above instead of jumping straight into another sustained GPU
workload.

## _narration

What the scenes make their finished clips from (`timeline_step.legs_clips`). Made once, after the voice is placed;
the legs scene adds the leg narration splits and the finish adds the intro and outro texts.

## _render_route_stage

Stage 4: the intro, the overview and every leg, then the sub course.

Returns (overview voice placement, the narration the clips were made from, {scene id: its finished clips}, sub course
timeline). The overview and the legs are made with that narration, so their clips are complete (runner.py).

## _finish_timeline

Stage 5b: the intro, outro and finale clips, then timeline.json: the scenes' clips in the scene list's order
(runner.py). Returns (the clips' files in play order, timeline path).

## run_full_pipeline

Executes all steps sequentially, reporting progress on the same
"[mm:ss] [n/N] ..." live status line main.py's CLI test commands use
(see services.logger.progress) — each step function below (gps_step,
audio_step, attraction_step, render_step, subtitle_step) calls
`tracker.show(...)` itself for its own per-waypoint work, so this
function only needs to mark where each top-level stage begins.

## run_full_pipeline.route_video_dir

Route (overview/residential) and attraction outputs get their own
subfolders under output_video_dir instead of sharing one flat folder —
see helpers.project_route_video_dir/project_attraction_video_dir.

## run_full_pipeline.recorder

[NOTE] [Core] total (the "[n/N]" denominator) is only set on this first stage() call — later stage() calls rely on the tracker remembering it rather than re-declaring it each time.
Every path below makes exactly PIPELINE_STAGES stage() calls (a skipped
stage still announces itself), so the frontend's progress bar and stage
list never see "[9/8]". Sub-work inside a stage uses tracker.show().

## recover_narration_paths

Re-links narration to its clip for a timeline.json the editor saved without per-clip audio_path.

The editor keeps each narration as its own audio clip that starts with its video clip (ui_state.clips);
the exporter only reads video_tracks[].audio_path. Returns how many clips were re-linked.

## move_timed_narration

A track whose narration has its own timeline time (audio_start: the
overview voice starting on the intro) is exported like the editor's
unlinked narration: mixed in at that time, not muxed onto its clip.
