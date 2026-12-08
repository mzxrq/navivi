"""The editor's "None" preset: the photo itself, held still (the duration fit then holds it until the narration ends).
No ComfyUI. Cropped to fill the attraction frame, same size and fps as a Wan clip."""

from __future__ import annotations

import subprocess
from typing import Optional

from services import tuning
from services.logger.logger import setup_logger
from services.vdoprocessing.camera_pan import STILL_PRESET

logger = setup_logger(__name__)


def handles(request) -> bool:
    return request.normalized == STILL_PRESET


def render(request) -> Optional[str]:
    """None if ffmpeg fails."""
    from services.tts.ttsengine import FFmpegManager

    out_w, out_h = tuning.COMFYUI_WIDTH, tuning.COMFYUI_HEIGHT
    cmd = [
        FFmpegManager.resolve_ffmpeg_bin(), "-y", *tuning.ffmpeg_log_args(),
        "-loop", "1", "-i", request.photo, "-t", f"{max(1.0, request.seconds):.3f}",
        "-vf", (
            f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h},fps={tuning.COMFYUI_FPS},format=yuv420p"
        ),
        "-c:v", "libx264", *tuning.ffmpeg_thread_args(), "-crf", "18", "-preset", "fast",
        request.out,
    ]
    result = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        logger.error("Still clip failed for %s: %s", request.photo, result.stderr.strip())
        return None
    logger.info("Still clip (camera preset 'none') for %s", request.photo)
    return request.out
