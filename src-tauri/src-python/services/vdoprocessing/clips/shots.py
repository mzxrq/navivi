"""Wan shots from the photo (settings "shots"), or the 3D photo ("parallax" / when shot building fails)."""

from __future__ import annotations

from typing import Optional

from services import tuning
from services.logger.logger import setup_logger
from services.vdoprocessing.clips import parallax

logger = setup_logger(__name__)


def handles(request) -> bool:
    return tuning.ATTRACTION_GENERATOR in ("shots", "parallax")


def render(request) -> Optional[str]:
    if tuning.ATTRACTION_GENERATOR == "shots":
        from services.vdoprocessing.shot_builder import build_shots

        try:
            return build_shots(request.photo, request.out, request.seconds, request.preset)
        except Exception as exc:
            logger.warning(
                "Shot building failed for %s (%s: %s) - parallax only.",
                request.photo, type(exc).__name__, exc,
            )
    return parallax.make(request.photo, request.out, request.seconds, request.preset)
