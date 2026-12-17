# services/cli/tts_commands.py

Notes moved out of `services/cli/tts_commands.py`, by the name they explain (first line numbers as of the move).

## module

Isolated CLI commands for pipeline Step 2 (TTS narration generation) —
thin wrappers over services/vdoprocessing/videopipeline/audio_step.py, the
TTS domain's core module. Each one applies the pipeline's own switches
(route-only legs, default cues, pronunciation dictionary) first, so the
audio it makes is the audio run_full_pipeline would make and reuse.

## _prepare

Pipeline setup shared by every TTS mode: switches, default cues, the
cued waypoints and the TTS client/processor pair. `force` also makes the
client skip the shared phrase cache, so a redo is a new take.

## test_tts_all

The pipeline's whole Step 2: overview narration, every leg narration
and every attraction narration, then the cue times.

## test_overview_tts

Generate only the overview narration audio (00_overview_narration.wav). `retake`: "intro" or "overview",
optionally with the sentences to redo ("overview:2,5"); see generate_overview_audio.

## test_attraction_tts

Generate the attraction-only narration audio (the clip the attraction
video plays) for one waypoint. `retake`: see _retake_args.

## test_attraction_tts_all

Generate the attraction-only narration audio for every waypoint that
has one (stop-bys not connected to the route are skipped).
