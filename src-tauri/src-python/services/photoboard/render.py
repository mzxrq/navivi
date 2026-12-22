# Notes: .agents/pymap/services/photoboard/render.md
"""The photo board as an mp4: board.js's GSAP timeline sought frame by frame in headless Chromium (CPU only)."""
import contextlib
import io
from pathlib import Path

import numpy as np
from PIL import Image

from services.logger.logger import setup_logger

logger = setup_logger("PhotoBoard")

_ASSETS = Path(__file__).parents[2] / "assets" / "photoboard"
_TIMEOUT_MS = 60_000
_PAGE = "<!doctype html><meta charset='utf-8'><body style='margin:0;overflow:hidden'><div id='root'></div></body>"
_BUILD_JS = """async spec => {
    window.board = NaviviBoard.build(document.getElementById('root'), spec, gsap);
    const bg = new Image(); bg.src = spec.background;
    await Promise.all([bg, ...document.querySelectorAll('#root img')].map(i => i.decode()));
    return window.board.duration;
}"""
_SEEK_JS = "t => { window.board.timeline.time(t); return window.board.busy(t); }"


def _board_frames(spec: dict, fps: int):
    """uint8 RGB frames; a still stretch repeats the last picture instead of a new screenshot."""
    from playwright.sync_api import sync_playwright

    width, height = spec["size"]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--disable-gpu"])
        try:
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            page.set_default_timeout(_TIMEOUT_MS)
            page.set_content(_PAGE)
            page.add_script_tag(path=str(_ASSETS / "gsap-3.15.1.min.js"))
            page.add_script_tag(path=str(_ASSETS / "board.js"))
            duration = page.evaluate(_BUILD_JS, spec)
            frame, moving = None, True
            for i in range(round(duration * fps)):
                busy = page.evaluate(_SEEK_JS, i / fps)
                if busy or moving or frame is None:  # the frame after a move is shot too: it is the settled one
                    frame = np.asarray(Image.open(io.BytesIO(page.screenshot(type="jpeg", quality=95))).convert("RGB"))
                moving = busy
                yield frame
        finally:
            browser.close()


def write_photo_board(spec: dict, output_path: Path, fps: int, end_card=None) -> bool:
    """Centre `powered_by` (today's default) closes the clip with the logo doors over `end_card`; footer just ends."""
    from services.vdoprocessing import outrocard

    layer = spec["layers"]["powered_by"]
    size = tuple(spec["size"])

    def frames():
        last = None
        for last in _board_frames(spec, fps):
            yield last
        if end_card is not None and layer["place"] == "center" and not layer["hidden"] and last is not None:
            yield from outrocard._barn_door_frames(end_card, last.astype(np.float32), size[1], fps)

    try:
        with contextlib.closing(frames()) as gen:
            return outrocard._pipe_frames(gen, Path(output_path), fps, size)
    except Exception as exc:
        logger.error("Photo board render failed: %s", exc)
        return False
