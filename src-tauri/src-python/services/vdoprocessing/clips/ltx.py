"""An LTXV camera move (the `ltx` add-on), tried again on a fresh server when it fails, then the 3D photo. The cache
key stays here, so a kept clip is found with or without the add-on."""

from __future__ import annotations

from typing import Optional

from services import tuning
from services.addons import packaged
from services.logger.logger import setup_logger
from services.vdoprocessing.clips import parallax

logger = setup_logger(__name__)


def handles(request) -> bool:
    return request.normalized in tuning.ATTRACTION_LTX_PRESETS


def render(request) -> Optional[str]:
    from services.vdoprocessing.comfyui_i2v_client import ComfyUII2VClient

    effect = packaged.installed("ltx")
    if effect is None:
        return parallax.make(request.photo, request.out, request.seconds, request.preset)
    for attempt in range(1, tuning.LTXV_CLIP_ATTEMPTS + 1):
        try:
            return effect.generate(request.photo, request.out, request.preset, request.seconds, request.place)
        except Exception as exc:
            last = attempt == tuning.LTXV_CLIP_ATTEMPTS
            logger.warning(
                "LTXV clip failed for %s (%s: %s) - %s.", request.photo, type(exc).__name__, exc,
                "3D photo instead" if last else f"trying again on a fresh server ({attempt}/{tuning.LTXV_CLIP_ATTEMPTS})",
                exc_info=last,
            )
            if not last:
                ComfyUII2VClient.stop_server()
    return parallax.make(request.photo, request.out, request.seconds, request.preset)


def key_bytes(pan: str) -> Optional[bytes]:
    if pan not in tuning.ATTRACTION_LTX_PRESETS:
        return None
    parts = [f"|ltxv13b-crops|{tuning.ATTRACTION_SECOND_SHOT}", f"|{tuning.LTXV_PROMPTS.get(pan, '')}"]
    if pan in tuning.LTXV_DEPTH_KEYFRAMES:
        parts.append(
            f"|depthkf|{tuning.LTXV_DEPTH_TRUCK}|{tuning.LTXV_DEPTH_PAN}|{tuning.LTXV_DEPTH_DOLLY}"
            f"|{tuning.PARALLAX_FAR_WEIGHT}|{tuning.LTXV_DEPTH_MID_GUIDES}|{tuning.LTXV_MID_GUIDE_STRENGTH}")
    parts.append(
        f"|{tuning.ATTRACTION_SECOND_SHOT_STYLE}|{','.join(tuning.ATTRACTION_SECOND_SHOT_MOVES)}"
        f"|{tuning.ATTRACTION_SECOND_SHOT_MIN_SOURCE_PX}|{tuning.LTXV_FREE_MOVE_FALLBACK}"
        f"|{tuning.LTXV_SMALL_PHOTO_WALK_FALLBACK}|{tuning.ATTRACTION_AI_SURROUNDINGS}")
    if pan == "walkin":
        # Frozen at the 2026-10-07 walk-in settings: the free walk's QC thresholds,
        # retries and unused walk variants must not throw away clips already made
        # (every tweak rebuilt all 7 walks). Add only settings that change the render.
        parts.append('|walkthrough,walkthroughleft,walkthroughright,walkin,walkai|parallax|0.6|1.8|0.008|0.006|0.5|True|1.6|0.5|0.5|0.03|2|0.2|20.0|walkqc3')
    return "".join(parts).encode("utf-8")
