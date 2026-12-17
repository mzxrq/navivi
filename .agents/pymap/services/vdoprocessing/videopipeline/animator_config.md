# services/vdoprocessing/videopipeline/animator_config.py

Notes moved out of `services/vdoprocessing/videopipeline/animator_config.py`, by the name they explain (first line numbers as of the move).

## _run_options.(line 27: `"checkpoint_enabled": is_full_pipeline_render and `)

Gates the per-leg/per-clip "file already exists, skip it" checks in overview.py/route2vdo.py/
waypoints.py — only a real run_full_pipeline render (render_mode == "both") may resume from partial
output. A standalone render_mode="overview"/"residential" call (the map editor's "recreate this
video" actions) exists so a user can force ONE piece to redo; leftover files there would silently
no-op it. --force redoes every clip, so no "already exists" skipping either.

## _run_options.(line 34: `"arrival_photo_hold_seconds": 0.0,`)

The at-arrival picture grows to fullscreen and the clip ends right
there - no hold: the attraction clip that follows starts on that same picture.

## _run_options.(line 41: `"overview_cue_seconds": dict(overview_cue_times or`)

Where the narration's cues fall: the overview reaches each cued stop
then (spatial_renderer/overview.py).

## _run_options.(line 44: `"overview_audio_seconds": float(overview_audio_dur`)

The narration's length: with cues, the overview's ending is fitted
so the video ends with the voice.

## _run_options.(line 48: `"overview_cue_wait_tags": tags_at_sentence_start(`)

A cue at the start of a sentence: the voice starts talking about that
stop at the cue, so the walker waits there a moment (this many seconds)
to stay in step with it.

## _color_options

Colors: authored RGB in job_config.json, drawn BGR — see _project_color. The defaults passed here are
already BGR. Pin colors by role: unset keys fall through to the defaults on SpatialRendererBase
(start/end/drawn/stop-by), so a project only names the ones it wants to change.

## build_animator_config.(line 160: `"mode_speeds_kmh": settings.get("mode_speeds_kmh",`)

Real-world average speed (km/h) per travel mode — how much faster a car/ferry/etc. leg animates on
screen relative to a walking one is derived from these ratios (SpatialRenderer's
_DEFAULT_MODE_SPEED_KMH holds the fallbacks), e.g. {"walking": 3, "car": 70, "ferry": 36}.

## build_animator_config.(line 166: `"summary_card_style": summary_card_style(settings)`)

Summary-card template ("glass" default, or "taskbar", see cards.py's render_summary_card) and
per-project label overrides (cards.py's merge_summary_card_labels). They must be forwarded through
THIS dict: self.config in RouteAnimator is this whole dict, not the raw settings.
shortcut: legs draw their card from this too; give them their own when a second theme exists.
