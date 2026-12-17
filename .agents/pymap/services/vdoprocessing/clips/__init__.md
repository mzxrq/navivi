# services/vdoprocessing/clips/__init__.py

Notes moved out of `services/vdoprocessing/clips/__init__.py`, by the name they explain (first line numbers as of the move).

## module

The ways one photo becomes an attraction clip, one module each (docs/ADDON_PLAN.md Phase 2.3).

An effect module has `handles(request) -> bool` and `render(request) -> Optional[str]` (the clip's path, None on
failure). `EFFECTS` is tried in order and the first that handles the request makes the clip; the last, Wan, handles
everything. A module may also have `key_bytes(preset) -> Optional[bytes]`: what its effect adds to the raw clip's cache
key for a preset it makes, or None. A kept clip is found again by that key, so the bytes must not change for an
existing effect: a changed key re-renders every project's clips on the GPU (`tests/test_clip_characterization.py`).

## Request.wants_cpu

True when the project, or this photo's tick, wants the CPU 3D photo for every preset. Asked only by effects that
come after the still one, as the "None" preset never needed the project's settings.

## package_missing

Whether `preset` (normalized) is an AI move whose add-on is not installed and on. The photo then counts as
CPU-only: same fallback and its own clip key, so installing the add-on later makes the AI clip.
