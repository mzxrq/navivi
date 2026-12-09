"""A Wan2.2 clip from ComfyUI, its colors matched back to the photo; the 3D photo when ComfyUI fails. The last
effect: it handles whatever the others did not."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from services.logger.logger import setup_logger
from services.vdoprocessing.clips import parallax

logger = setup_logger(__name__)


def handles(request) -> bool:
    return True


def render(request) -> Optional[str]:
    from services.gpu_cooldown import wait_for_gpu_cooldown
    from services.vdoprocessing.comfyui_i2v_client import ComfyUII2VClient

    # Wan runs the GPU flat out; a hot GPU gets a short breather first.
    wait_for_gpu_cooldown(f"Wan clip for {Path(request.photo).name}")
    try:
        ComfyUII2VClient().generate_clip(
            image_path=request.photo,
            output_path=request.out,
            duration_sec=request.seconds,
            camera_pan_hint=request.preset,
        )
    except Exception as exc:
        logger.warning(
            "ComfyUI clip generation failed for %s (%s: %s) — falling back "
            "to local pan/zoom generator.",
            request.photo, type(exc).__name__, exc,
        )
    else:
        # Wan grades its output (contrast, saturation, brightness jumps
        # between segments); put the photo's own colours back.
        from services.vdoprocessing.color_match import match_clip_to_photo

        match_clip_to_photo(request.out, request.photo)
        return request.out

    return parallax.make(request.photo, request.out, request.seconds, request.preset)
