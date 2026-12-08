"""Zoom In / Zoom Out as a jump cut (or, in the "dolly" style, a 3D photo move)."""

from __future__ import annotations

from typing import Optional

from services import tuning
from services.vdoprocessing.clips import parallax


def handles(request) -> bool:
    return request.normalized in tuning.ATTRACTION_JUMP_CUT_PRESETS


def render(request) -> Optional[str]:
    from services.vdoprocessing.jump_cut import generate_jump_cut, upscaled_photo

    photo = upscaled_photo(request.photo, request.config_path)
    if tuning.ATTRACTION_ZOOM_STYLE == "dolly":
        return parallax.make(photo, request.out, request.seconds, request.preset)
    return generate_jump_cut(photo, request.out, request.seconds, request.normalized)


def key_bytes(preset: str) -> Optional[bytes]:
    if preset not in tuning.ATTRACTION_JUMP_CUT_PRESETS:
        return None
    if tuning.ATTRACTION_ZOOM_STYLE == "dolly":  # switching generator rebuilds the kept clips
        return (f"|dolly|{tuning.PARALLAX_ZOOM}|{tuning.PARALLAX_ARC}|{tuning.PARALLAX_FAR_WEIGHT}"
                f"|{tuning.PARALLAX_LAYERS}").encode("utf-8")
    return (f"|jumpcut|{tuning.ATTRACTION_JUMP_CUT_TIGHT}|{tuning.ATTRACTION_JUMP_CUT_AT}"
            f"|{tuning.ATTRACTION_AI_SURROUNDINGS}|{tuning.ATTRACTION_JUMP_CUT_AI_STRENGTH}").encode("utf-8")
