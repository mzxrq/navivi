# services/cli/attraction_commands.py

Notes moved out of `services/cli/attraction_commands.py`, by the name they explain (first line numbers as of the move).

## module

Isolated CLI commands for pipeline Step 3 (attraction/pan-zoom video
generation from waypoint popup images) — thin wrappers over
services/vdoprocessing/videopipeline/attraction_step.py, the attraction
domain's core module.

## _load_waypoints

The waypoints the way the pipeline sees them: JobConfigManager makes every photo and video path absolute.
Read raw, a project saved by the app (relative `assets/image/...` paths) found no photo and the clip failed.

## _resolve_attraction_audio

Looks up the waypoint's already-generated attraction-only TTS audio
(attraction_audio_filename's own "04_attraction_" namespace, NOT
waypoint_audio_filename's "02_waypoint_" combined arrival+attraction
audio - see helpers.attraction_audio_filename) and its duration, for the
CLI's single-waypoint attraction test where a full audio_durations/
audio_paths list from the TTS step isn't available. Using the combined
file here used to size the clip to the wrong (shorter, arrival-only)
duration whenever route-only legs are on (audio_step.set_route_only_legs).

## test_attraction_video.(line 69: `_, waypoints = _load_waypoints(job_config_path)`)

See attraction_step.render_attraction_videos's identical call for why:
a killed/restarted invocation otherwise leaves its job running
server-side, queuing every retry further behind instead of starting fresh.

## test_attraction_finalize

Retries the combine for a waypoint whose photo clips were made but
not joined (a failed combine leaves a pending manifest). Several photos
are combined automatically by the pipeline and by test_attraction_video
(no approval step; tests/test_attraction_multi_image.py), so this is a
recovery tool and nothing in the app needs to call it.
