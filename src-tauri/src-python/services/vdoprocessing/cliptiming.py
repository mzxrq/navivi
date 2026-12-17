# Notes: .agents/pymap/services/vdoprocessing/cliptiming.md

import json
import os
from typing import Optional

_DERIVATIVE_SUFFIXES = ("_subtitled", "_padded")


def timing_sidecar_path(clip_path: str) -> str:
    stem, _ = os.path.splitext(str(clip_path))
    stripped = True
    while stripped:
        stripped = False
        for suffix in _DERIVATIVE_SUFFIXES:
            if stem.endswith(suffix):
                stem = stem[: -len(suffix)]
                stripped = True
    return f"{stem}.timing.json"


def read_audio_offset(clip_path: Optional[str]) -> float:
    if not clip_path:
        return 0.0
    try:
        with open(timing_sidecar_path(clip_path), "r", encoding="utf-8") as f:
            value = float(json.load(f).get("audio_offset_seconds", 0.0))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return 0.0
    return value if value > 0 else 0.0


def write_audio_offset(clip_path: str, seconds: float) -> None:
    """Records how long the clip's narration must be delayed (see module docstring)."""
    try:
        with open(timing_sidecar_path(clip_path), "w", encoding="utf-8") as f:
            json.dump({"audio_offset_seconds": round(float(seconds), 3)}, f)
    except OSError:
        pass
