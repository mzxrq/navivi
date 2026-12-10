"""What the app reads back from a finished AI camera move: where its first shot ends, and how many source pixels a
photo's close shot has. Core, so kept clips still fit when the LTX add-on is not installed."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np

from services import tuning
from services.logger.logger import setup_logger

logger = setup_logger("ShotMarks")


def source_size(photo_path: str) -> Tuple[int, int]:
    """(w, h) of the photo before upscale_step enlarged it (looked up in its
    upscaled/map.json), turned to the upscaled photo's orientation."""
    import json

    from PIL import Image

    path = Path(photo_path)
    original = path
    try:
        mapping = json.loads((path.parent / "map.json").read_text(encoding="utf-8"))
        original = next((Path(s) for s, u in mapping.items() if Path(u).name == path.name and Path(s).exists()), path)
    except (OSError, ValueError):
        pass
    with Image.open(path) as up, Image.open(original) as src:
        (uw, uh), (sw, sh) = up.size, src.size
    return (sh, sw) if (uw > uh) != (sw > sh) and sw != sh else (sw, sh)


def crop_source_px(photo_path: str, share: float) -> float:
    """Original-photo pixels across a crop of `share` of the widest window."""
    w, h = source_size(photo_path)
    return share * min(w, h * tuning.LTXV_WIDTH / tuning.LTXV_HEIGHT)


def close_crop_source_px(photo_path: str) -> float:
    """Original-photo pixels across the second shot's close crop."""
    return crop_source_px(photo_path, tuning.LTXV_CLOSE_WIDE)


def shots_sidecar(clip_path: str) -> Path:
    return Path(str(clip_path) + ".shots.json")


def _write_first_shot_end(clip_path: str, seconds: float) -> None:
    try:
        shots_sidecar(clip_path).write_text(json.dumps({"first_shot_end": round(seconds, 3)}), encoding="utf-8")
    except OSError as exc:
        logger.warning("Could not record the shots of %s: %s", clip_path, exc)


def first_shot_end(clip_path: str, photo_path: str) -> Optional[float]:
    """Where the clip's first shot ends (the dissolve into the close shot
    starts); None when it is one shot. Clips made before the sidecar: the close
    shot is the last LTXV_FRAMES, found by the picture change across its
    dissolve (2026-10-09 on project sdf: two-shot clips 1.17-2.53, walks alone <=0.98)."""
    from services.tts.ttsengine import FFmpegManager

    try:
        end = json.loads(shots_sidecar(clip_path).read_text(encoding="utf-8")).get("first_shot_end")
        duration = FFmpegManager.get_media_duration(clip_path)
        return float(end) if end and float(end) < duration - 0.05 else None
    except (OSError, ValueError):
        pass
    if not tuning.ATTRACTION_SECOND_SHOT:
        return None
    try:
        if close_crop_source_px(photo_path) < tuning.ATTRACTION_SECOND_SHOT_MIN_SOURCE_PX:
            return None
    except OSError:
        pass
    cap = cv2.VideoCapture(clip_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or tuning.LTXV_FPS
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (160, 90)).astype(np.float32))
    cap.release()
    fade = tuning.LTXV_CROSSFADE_SECONDS
    cut = len(frames) / fps - tuning.LTXV_FRAMES / tuning.LTXV_FPS
    if cut < 0.8:
        return None

    def at(t: float) -> np.ndarray:
        return frames[min(len(frames) - 1, max(0, int(round(t * fps))))]

    across = np.abs(at(cut - 0.04) - at(cut + fade + 0.04)).mean()
    within = max(np.abs(at(cut - 0.62) - at(cut - 0.04)).mean(), np.abs(at(cut + fade + 0.04) - at(cut + fade + 0.62)).mean())
    return cut if across / (within + 1e-3) > 1.1 else None
