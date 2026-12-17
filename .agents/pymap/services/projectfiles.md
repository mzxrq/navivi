# services/projectfiles.py

Notes moved out of `services/projectfiles.py`, by the name they explain (first line numbers as of the move).

## module

Where a project keeps the files the app and the pipeline generate for it.

A project folder holds the user's own work at the top (job_config.json, timeline.json, thumbnail.png,
raw_track.gpx, assets/); everything generated for bookkeeping lives in `.navivi/`. Files used to sit in
the root (`.routecache.json`, `.narration_cues.json`, ...): readers fall back to those names so a project
that has not been tidied yet still works, writers always use the new place.

## write_atomic

`data` written beside `path` first, then swapped in: a cancel or crash mid-write leaves the old
file (or none), never a cut-off one that is trusted later. Retries the swap briefly while another
process (the app reading it) has the file open, which Windows refuses.

## output_is_valid

Checkpoint helper: True only if `path` exists and is at least `min_bytes`, so a zero-byte or truncated
file left by a killed process is not taken for a finished output.
