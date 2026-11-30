"""Rings sent out by a place with no attraction narration as a walking leg reaches it, so the quiet stretch still
moves. Drawn on the captured frame, so they run on the video's frames, whatever the screenshot took."""
from typing import List, Tuple

import cv2
import numpy as np

from services import tuning

Ring = Tuple[int, float, float, Tuple[int, int, int]]  # (first video frame, x, y, BGR)


def ring_seconds() -> float:
    return (tuning.LEG_RIPPLE_COUNT - 1) * tuning.LEG_RIPPLE_GAP_SECONDS + tuning.LEG_RIPPLE_SECONDS


def ripple_frame(jpeg: bytes, rings: List[Ring], count: int, fps: float) -> bytes:
    """`jpeg` (video frame number `count`) with every ring showing in it; unchanged when none is."""
    live = [r for r in rings if 0 <= (count - r[0]) / fps < ring_seconds()]
    if not live:
        return jpeg
    frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    k = frame.shape[0] / 1080.0
    for start, x, y, color in live:
        for n in range(tuning.LEG_RIPPLE_COUNT):
            u = ((count - start) / fps - n * tuning.LEG_RIPPLE_GAP_SECONDS) / tuning.LEG_RIPPLE_SECONDS
            if not 0 <= u < 1:
                continue
            r = int(k * (14 + (tuning.LEG_RIPPLE_RADIUS_PX - 14) * u * u * (3 - 2 * u)))
            ring = frame.copy()
            at = (int(x), int(y))
            cv2.circle(ring, at, r, (255, 255, 255), max(3, int(9 * k)), cv2.LINE_AA)
            cv2.circle(ring, at, r, color, max(2, int(4 * k)), cv2.LINE_AA)
            cv2.addWeighted(ring, 1.0 - u, frame, u, 0, dst=frame)
    ok, out = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, tuning.LEG_FRAME_JPEG_QUALITY])
    return out.tobytes() if ok else jpeg
