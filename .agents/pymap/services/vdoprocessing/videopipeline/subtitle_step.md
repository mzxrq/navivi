# services/vdoprocessing/videopipeline/subtitle_step.py

Notes moved out of `services/vdoprocessing/videopipeline/subtitle_step.py`, by the name they explain (first line numbers as of the move).

## module

Subtitle domain core: builds .srt cue files from waypoint narration + TTS audio. They are burned once, onto
the whole video, at export (render_timeline). services/cli/subtitle_commands.py is a thin wrapper over
build_waypoint_subtitle()/build_subtitles() below.

## _write_srt

Times `script` against its audio and writes the .srt only when it changed. Always
rebuilt (milliseconds).

## build_waypoint_subtitle

Builds (or, if already present and not `force`, reuses) one
waypoint's .srt subtitle file from its narration text and matching TTS
audio's pause/duration analysis. Raises ValueError/FileNotFoundError if
this waypoint can't produce a subtitle — callers decide whether that
should abort (CLI, fail-fast) or be skipped-and-continued (the
pipeline's build_subtitles(), which needs to keep going past
un-narrated waypoints).

## build_overview_subtitle

Builds (or, if already present and not `force`, reuses) the .srt
subtitle for job_config.json's top-level "overview_narration" script
(`script`: the part this audio file speaks, when the opening has its own) —
the one clip that isn't a waypoint, so it needs its own entry point
rather than going through build_waypoint_subtitle. Returns None when
there's no narration text configured or no matching audio to time
cues against (mirrors build_waypoint_subtitle's own ValueError/
FileNotFoundError cases, just swallowed here since the pipeline has
nothing waypoint-shaped to skip-and-continue past for this one).

## build_subtitles

Step: builds .srt subtitle files for every narrated waypoint that
has matching TTS audio, keeping the returned list index-aligned with
`waypoints` (None for any waypoint that can't produce a subtitle).

## build_attraction_subtitles

Step: builds .srt subtitle files for each waypoint's ATTRACTION-only
narration (attractionNarration alone — see
audio_step._resolve_attraction_narration_script), matched against
`attraction_audio_paths` (audio_data's "attraction_audio_paths", NOT
the combined arrival+attraction `audio_paths` build_subtitles() above
uses). Kept as its own pass rather than folded into build_subtitles:
burning the COMBINED subtitle onto an attraction clip used to show the
arrival narration's text on a clip about looking around the place, and
showed text at all even when attractionNarration itself was blank.
