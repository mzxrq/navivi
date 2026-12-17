# services/vdoprocessing/videopipeline/render_step.py

Notes moved out of `services/vdoprocessing/videopipeline/render_step.py`, by the name they explain (first line numbers as of the move).

## module

Step 4: Render the visual map animation, synced to audio timing.

Its parts live beside it: leg_sequence.py (each leg's render entry and the
stops' pop-up data), animator_config.py (the renderer's config),
render_look.py (pin glyphs/colors, look options), render_checkpoint.py (the
render manifest) and overview_framing.py (overview padding, bands, bounding
box).

## _FALLBACK_CAR_SPEED_KMH

Fallback real-world speed (km/h) used when a leg's own mode has no
configured speed AND there's no configured "car" speed to fall back to
either (see mode_speed_kmh.get(mode) or mode_speed_kmh.get("car", ...)
below).

## _OVERVIEW_MIN_DURATION_SECONDS

Overview animation pacing bounds/rates — see the "Pace the overview off
the route itself" comment further down for the full rationale.

## _speed_tables

(mode_speed_kmh, animation_speed_kmh).

mode_speed_kmh is the real-world REPORTED speed per mode (the summary card's duration estimate);
animation_speed_kmh only weights each residential leg's ON-SCREEN duration. Every mode shares one
pace except walking and ferry (tuning.py's WALKING/FERRY_ANIMATION_SPEED_FACTOR, applied the same
way by SpatialRendererBase for the overview render).

## _mode_totals

(km per mode, seconds per mode, total km).

Time is distance / configured mode speed, not GPS timestamps: a recorded track often has pauses
(a lunch break while "walking") baked in that would inflate the summary card's duration.

## _leg_stats

leg_stats[i] is the leg leaving waypoints[i] (arriving at i + 1), on raw GPS timestamps since
these show per-arrival right after the recorded leg.

## _leg_modes

One travel mode per leg (the waypoint's own routeMode, else the GPS-derived mode at the leg's
start), so on-screen time is weighted by speed: a long fast ferry must not outweigh a short walk.

## _overview_duration

The overview's length is paced off the route (a baseline per leg plus time per km, clamped,
divided by settings.overview_speed_multiplier) and stretched to cover its narration plus a short
tail, since the later `-shortest` mux would otherwise cut the voice's end.
("duration_seconds" is the per-stop hold, never the overview's length.)

## _load_project_config

(project_config, config_path, job_config_mgr).

Loaded through JobConfigManager (not json.load) so every path in the file is normalized to
absolute: a hand-edited/copied project's RELATIVE image path would otherwise be resolved against
the process CWD and its popup card silently never render.

## _fetch_overview.fetcher

The job_config is passed explicitly so the tile cache lands under THIS project's directory_path
even when this runs as its own process without process_gps having initialized the singleton.

## _build_res_sequence

(the residential leg sequence, each leg's on-screen seconds). `audio_and_mode` is
(audio_durations, audio_pauses, render_mode, leg_index).

## render_route_video

Generates the visual map animation using synced audio timing.

Checkpointing: a manifest of the output paths of the last successful render plus a content hash
of its inputs (_render_checkpoint_key) is written to `.render_manifest.json` in output_video_dir.
If every listed path is still a valid file and the inputs hash the same, the render is skipped
and those paths returned; any of those failing re-renders, same as `force`.

The manifest is only READ and WRITTEN when render_mode == "both" (run_full_pipeline's call). A
standalone "overview"/"residential" call (the editor's "recreate this video" actions) always
regenerates, and must not write a manifest listing only half the outputs that a later
full_pipeline run would wrongly trust.

render_mode: "overview" skips the residential leg sequence entirely; "residential" still fetches
the overview tile (route_points/img_w/img_h are shared) but skips the overview animation; "both"
renders everything.

`overview_audio_duration`: the overview narration's synthesized length, used only to size the
overview render so it is never shorter than its voice. Every clip produced here stays silent;
narration is muxed only at final export (VideoExporter.concat_from_timeline) so the NLE editor
can edit video and audio independently.

`leg_index`: renders only that ONE leg of the residential sequence (0-indexed in travel order);
no effect on the overview. None renders every leg. `leg_file`: every leg is worked out
(neighbours: street views, the walk going on) but only that file's leg is rendered.

## render_route_video.(line 500: `tracker.clear()`)

[NOTE] [Editor] Narration is deliberately never muxed into these clips: timeline.json carries
video and audio as independent tracks, muxed once at final export (concat_from_timeline).

## _render_project.overview_bounding_box

The bbox/extent the overview background was fetched with, for the pydeck zoom-in intro and
for re-projecting a stop-by pin from its own lat/lng onto this exact image.

## _sub_overview_frame

The sub course on the overview's own image: its track and stops in pixels, plus its summary card's numbers:
the main course from its start to the branch stop, then the sub course (what someone taking it walks).
