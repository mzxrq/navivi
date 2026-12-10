"""Zoom In / Zoom Out in the "dolly" style: a 3D photo move from the upscaled photo. (Named after the removed jump cut
style; the dispatch goldens record this name.)"""

from __future__ import annotations

from typing import Optional

from services import tuning
from services.vdoprocessing.clips import parallax


def handles(request) -> bool:
    return request.normalized in tuning.ATTRACTION_JUMP_CUT_PRESETS


def render(request) -> Optional[str]:
    from services.vdoprocessing.jump_cut import upscaled_photo

    photo = upscaled_photo(request.photo, request.config_path)
    return parallax.make(photo, request.out, request.seconds, request.preset)


def key_bytes(preset: str) -> Optional[bytes]:
    if preset not in tuning.ATTRACTION_JUMP_CUT_PRESETS:
        return None
    return (f"|dolly|{tuning.PARALLAX_ZOOM}|{tuning.PARALLAX_ARC}|{tuning.PARALLAX_FAR_WEIGHT}"  # switching style rebuilds the kept clips
            f"|{tuning.PARALLAX_LAYERS}").encode("utf-8")
