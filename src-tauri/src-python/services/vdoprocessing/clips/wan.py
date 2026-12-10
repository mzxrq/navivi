"""A Wan2.2 clip (the `wan` add-on); the 3D photo when ComfyUI fails. The last
effect: it handles whatever the others did not."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from services.addons import packaged
from services.logger.logger import setup_logger
from services.vdoprocessing.clips import parallax

logger = setup_logger(__name__)


def handles(request) -> bool:
    return True


def render(request) -> Optional[str]:
    from services.gpu_cooldown import wait_for_gpu_cooldown

    effect = packaged.installed("wan")
    if effect is not None:
        # Wan runs the GPU flat out; a hot GPU gets a short breather first.
        wait_for_gpu_cooldown(f"Wan clip for {Path(request.photo).name}")
        try:
            effect.generate(request.photo, request.out, request.seconds, request.preset)
        except Exception as exc:
            logger.warning(
                "ComfyUI clip generation failed for %s (%s: %s) — falling back "
                "to local pan/zoom generator.",
                request.photo, type(exc).__name__, exc,
            )
        else:
            return request.out

    return parallax.make(request.photo, request.out, request.seconds, request.preset)
