# services/vdoprocessing/videopipeline/attraction_step.py

Notes moved out of `services/vdoprocessing/videopipeline/attraction_step.py`, by the name they explain (first line numbers as of the move).

## module

Step 3: Generate AI videos for individual attractions (ComfyUI/Wan2.2
image-to-video, falling back to local outpaint+pan on failure).

This is the attraction domain's core module — services/cli/attraction_commands.py
is a thin wrapper around generate_waypoint_attraction_video() below, rather
than reimplementing prompt resolution and filename conventions on its own.

## _resolve_attraction_prompt

The editor's pan per photo (imagePans, one per image, "panright" where
unset - "none", a still photo, for a stop-by; camera_pans in projects
saved before it), else a label prompt.

## _resolve_attraction_ai

The editor's per-photo "AI clip" ticks (imageAi, one per image), or None when the project never set them -
then the project-wide "AI photo clips" setting decides, as it always did.

## needs_wan

Whether any of these waypoints' attraction clips will run on ComfyUI
(a photo with a moving preset); stills and the user's own videos don't.

## generate_waypoint_attraction_video

Generates (or reuses/leaves-pending per generator's own checkpointing)
one waypoint's attraction video. Returns a dict with a `status` of
"generated" / "pending" / "failed" / "skipped_no_image", plus whatever
path/clip data is relevant to that status.

## _skips_attraction

Whether the stop gets no attraction video (logged): a place the walker only passes, a return stop,
or a stop with no photo or footage to make a clip from.

## _skips_attraction.(line 166: `if no_attraction(wp):`)

A place the walker only passes (an unconnected stop-by, or a
waypoint skipped in video export) gets no attraction video (and
timeline_step never uses one).

## _skips_attraction.(line 184: `if not has_attraction_media(wp):`)

Check upfront, before ever showing "Generating..." or touching
ComfyUI/the local fallback — a waypoint with no popup image has
nothing to generate a clip from, so skip it outright.

## _log_attraction_result.(line 199: `logger.info(`)

Shouldn't normally hit this now that we pre-check above —
kept as a safety net for any other validation inside
generate_waypoint_attraction_video.

## render_attraction_videos.(line 239: `"""Step 3: Generates AI videos for individual attr`)

[NOTE] [Core] `audio_durations`/`audio_paths` are each waypoint's own
ATTRACTION-only narration (audio_data's "attraction_audio_durations"/
"attraction_audio_paths" — see audio_step.py's
generate_attraction_audio_for_waypoint), NOT the combined arrival+
attraction audio used for the residential leg's own narration.
Reusing that combined audio here used to replay the arrival
narration onto the attraction clip too, and — when attractionNarration
was blank — give the attraction clip 100% arrival-narration audio/
subtitles instead of staying silent, which is what it should do.

## render_attraction_videos

Step 3: Generates AI videos for individual attractions via the
bundled ComfyUI server (Wan2.2 image-to-video), falling back to the
local outpaint+pan generator per-clip on failure.

## render_attraction_videos.waypoints

A killed/restarted pipeline run otherwise leaves its in-flight
ComfyUI job running server-side — the next run's submissions just
queue up behind it (and behind each other, across repeated restarts)
instead of ever starting fresh. Clear the slate before this run's
first submission. Only when this run uses Wan: an all-stills run would
otherwise kill another process's job on the shared server.

## render_attraction_videos.(line 278: `from services import tuning`)

ComfyUI/Wan holds a lot of RAM: with little left, restart its server
(it reloads on the next call) before piling another clip onto it.

## render_attraction_videos.(line 304: `generated_videos.append(result["video_path"])`)

Narration audio is deliberately NOT muxed in here — this clip
stays silent, same as every other clip the pipeline produces
(see render_step.py's own note). Its narration audio (already
generated above, result["audio_path"]) is wired into
timeline.json as a separate track by pipeline.py's own
attraction_audio_paths, and only muxed at final export.
