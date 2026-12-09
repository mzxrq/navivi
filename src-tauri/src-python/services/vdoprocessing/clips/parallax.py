"""The depth-parallax move over the photo: CPU, nothing generated. What a project set to CPU clips makes for every
preset, and what the other effects fall back to when they fail."""

from __future__ import annotations

from typing import Optional

from services.logger.logger import setup_logger

logger = setup_logger(__name__)


def handles(request) -> bool:
    return request.wants_cpu()


def render(request) -> Optional[str]:
    return make(request.photo, request.out, request.seconds, request.preset)


def make(photo: str, out: str, seconds: float, preset) -> Optional[str]:
    """None on failure."""
    try:
        from services.vdoprocessing.parallax_generator import generate_parallax_clip

        return generate_parallax_clip(photo, out, seconds, preset)
    except Exception as exc:
        logger.error("Parallax clip failed for %s (%s: %s)", photo, type(exc).__name__, exc)
        return None
