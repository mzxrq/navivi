# services/vdoprocessing/cliptiming.py

Notes moved out of `services/vdoprocessing/cliptiming.py`, by the name they explain (first line numbers as of the move).

## module

Per-clip timing sidecar shared by the render and export steps.

A residential leg clip opens with a silent lead-in (warm-up, start photo,
intro zoom) before the walker starts moving. pedestrian.py measures that
lead-in while rendering and writes it next to the clip; everything after
(leg padding, subtitle burn, timeline.json, final export) reads it back here
so the leg's narration — and its subtitles — start WITH the walk instead of
at the clip's first frame. Clips with no sidecar (overview, attraction,
intro/outro, 2D-fallback legs) read as offset 0; each piece of a cut leg writes its own.

Kept dependency-free on purpose: pedestrian.py can't import from
videopipeline (circular), and the export side shouldn't import pydeck.

## timing_sidecar_path

Sidecar path for a clip: next to it, named after its stem with any
"_padded"/"_subtitled" derivative suffix stripped, so a padded or
subtitle-burned copy finds the original render's sidecar.

## read_audio_offset

Seconds the clip's narration should be delayed by (0.0 if the clip
has no sidecar, or it's unreadable).
