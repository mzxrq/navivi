# main.py

Notes moved out of `main.py`, by the name they explain (first line numbers as of the move).

## module

main.py
---------------------------------------------------------------------------
CLI entry point for the GPS-to-navigation-video pipeline.

Every isolated pipeline command (GPS parsing, TTS, attraction videos,
subtitles, video rendering/concat) lives in services/cli/ —
this file is just the argv dispatch on top of them, plus the two
whole-pipeline commands (full_pipeline, render_timeline) that live in
services/vdoprocessing/videopipeline/.
---------------------------------------------------------------------------

## split_mode_payload

run_python_blueprint hands over ONE payload argument, so the app sends "tts 3 --force" as a single
string: split it back into arguments. Only a stage call (argv[1] is a job_config.json path) is split;
every named command (get_furigana, import_gps_track, install_google_font, the voice and image actions,
full_pipeline, ...) keeps its payload whole, so a new command needs no entry here. A JSON payload is
never split either.

## force_arg

[NOTE] [Core] --force can appear anywhere on the command line (it's a
flag, not a positional arg) — strip it out before any positional
parsing below so waypoint_index/output_dir parsing is unaffected.

## line 127: `if command_arg == "get_furigana":`

[NOTE] [Furigana] Lightweight utility action: given a JSON array of
kanji strings (argv[2]), returns a JSON object mapping each word to
its pykakasi-derived hiragana reading.  Used by the frontend
Pronunciation Dictionary to auto-fill readings for detected kanji.

## line 136: `if command_arg == "import_gps_track":`

Reads a GPS file for the import dialog: track points, named waypoints, and the places it stayed at.
argv[2] is JSON: {"path", "radius_m"?, "min_stay_sec"?}.

## line 146: `if command_arg == "extract_words":`

Words with kanji in a script (whole words, not single kanji), each with its reading.
argv[2] is the script text itself.

## line 154: `if command_arg == "extract_place_words":`

Place names in the scripts with their readings, for the automatic furigana.
argv[2] is JSON: {"text": all scripts, "names": the project's place names}.

## line 169: `if command_arg == "overview_length":`

How long a typed overview script is when spoken, from the project's own voice speed and route.
argv[2] is JSON: {"config": job_config.json path, "text": the script}. Read-only, no model.

## line 208: `from services.cli.voice_commands import VOICE_ACTI`

Voice library (list/add/delete/preview): argv[2] is a JSON payload,
stdout is one JSON object. See services/cli/voice_commands.py.

## line 223: `from services.cli.addon_commands import ADDON_ACTI`

Add-ons: list, install a .nvaddon, remove one. argv[2] is a JSON payload, stdout one JSON object; a failure
is {"success": false, "error"} with exit 1. See services/cli/addon_commands.py.

## line 246: `from services.cli.image_commands import IMAGE_ACTI`

Photo import (HEIC to JPEG): argv[2] is a JSON payload, stdout one JSON object.
See services/cli/image_commands.py.

## route_dir_arg

Route (overview/residential) and attraction outputs get their
own subfolders under output_dir_arg instead of sharing one
flat folder — see helpers.project_route_video_dir/
project_attraction_video_dir.

## line 290: `_set_stopby_visits(job_config_arg)`

The single-stop modes see stop-bys the way the full pipeline does
(the "course" overview type visits every stop-by with a photo).

## line 297: `if mode_arg == "gps":`

[NOTE] [Core] Each branch below is one isolated pipeline step
(see services/cli/'s own module docstrings / test_*
docstrings) — run individually so a change scoped to one
stage doesn't require re-running the whole pipeline just to
check it.

## waypoint_index_arg

[NOTE] [TTS] Generates narration audio for ONE waypoint (index from argv[3], default 0).
None (not output_dir_arg, which is assets/video) so test_tts
falls back to its own project_audio_dir default (assets/
audio) -- passing output_dir_arg here used to put TTS test
output in the video folder instead of the audio one.

## result

[NOTE] [TTS] Generates only the overview narration audio.
--retake=intro|overview[:2,5]: that file (or those of its sentences) gets a new take even when its words are unchanged.

## line 361: `elif mode_arg == "intro":`

[NOTE] [Core] intro/outro are on-demand CLI test hooks mirroring the
pipeline's own render_intro_clip/render_outro_clip steps.

## OPENBLAS_NUM_THREADS

OpenBLAS (inside numpy and scipy) reserves memory per CPU thread as it loads: 835 MB of commit on a 12-thread PC, 127 MB
with one thread (2026-12-22). Nothing here does big matrix math, so one thread costs no speed. It must be set before numpy
is first imported; the voice servers and other Python helpers inherit it. `setdefault`, so an own value still wins.
