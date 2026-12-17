# Notes: .agents/pymap/services/vdoprocessing/camera_pan.md

from typing import Any

STILL_PRESET = "none"


# A photo-effect add-on's preset is "addon:<id>" (ids are lower case with hyphens, so it is kept as it is).
ADDON_PREFIX = "addon:"


def is_addon(preset: str) -> bool:
    return preset.startswith(ADDON_PREFIX)


def normalize_camera_pan(hint: Any) -> str:
    if isinstance(hint, list):
        hint = hint[0] if hint else None
    if not hint:
        return ""
    text = str(hint).strip().lower()
    if is_addon(text):
        return text
    return text.replace("-", "").replace("_", "").replace(" ", "")
