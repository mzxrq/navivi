# services/cli/helpers.py

Notes moved out of `services/cli/helpers.py`, by the name they explain (first line numbers as of the move).

## module

Shared helpers for the CLI command modules: output-dir resolution,
filename sanitization, and job_config.json waypoint loading.

## _output_dir_from_config

Every job_config.json carries its own project folder as
"directory_path" (set once, at project creation) — so the video/audio/
subtitle output dirs never need to be passed on the command line
separately from the config path itself. Falls back to the config
file's own parent directory for a job_config.json that predates the
"directory_path" field.

## _apply_pipeline_settings

Sets the same per-project switches run_full_pipeline sets before its
stages, so a single CLI mode speaks, cues and renders like the app.
