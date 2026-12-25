# Notes: .agents/pymap/services/speed_test.md
"""About ten seconds of the work a render does, to compare this PC with the one the reference rates come from."""

import asyncio
import os
import platform
import subprocess
import tempfile
import time
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, Optional

from services import render_timings, tuning
from services.logger.logger import setup_logger

logger = setup_logger("SpeedTest")

# Seconds on the PC that REFERENCE_RATES (render_estimate.py) come from.
REFERENCE: Dict[str, float] = {"draw": 4.8, "encode": 1.9, "cpu": 1.28}
_KINDS = {"draw": ("overview", "leg", "ending"), "encode": ("clip", "intro", "outro", "export"),
          "cpu": ("voice", "voice_start", "photo", "live")}
_SIZE = (1920, 1080)
_SHOTS = 40

_PAGE = """<!doctype html><body style="margin:0"><canvas id="c" width="1920" height="1080" style="display:block"></canvas>
<script>
const gl = document.getElementById("c").getContext("webgl", {preserveDrawingBuffer: true});
const part = (type, text) => { const s = gl.createShader(type); gl.shaderSource(s, text); gl.compileShader(s); return s; };
const program = gl.createProgram();
gl.attachShader(program, part(gl.VERTEX_SHADER, "attribute vec2 p; void main() { gl_Position = vec4(p, 0.0, 1.0); }"));
gl.attachShader(program, part(gl.FRAGMENT_SHADER, `precision highp float; uniform float t; void main() {
  vec2 p = gl_FragCoord.xy / 300.0; float v = 0.0;
  for (int i = 0; i < 12; i++) { p += sin(p.yx * 1.7 + t + float(i)); v += cos(p.x + p.y); }
  gl_FragColor = vec4(0.5 + 0.5 * sin(v + vec3(0.0, 2.0, 4.0)), 1.0); }`));
gl.linkProgram(program); gl.useProgram(program);
gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
gl.enableVertexAttribArray(0); gl.bindAttribLocation(program, 0, "p"); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
const time = gl.getUniformLocation(program, "t");
window.draw = (t) => { gl.uniform1f(time, t); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.finish(); };
window.draw(0);
</script>"""


def _draw() -> float:
    """Full-size pictures of a drawn page, as the legs and the overview are recorded."""
    from services.vdoprocessing.pydeckrecorder.browser import open_page

    async def shots(folder: str) -> float:
        page_path = Path(folder) / "speed.html"
        page_path.write_text(_PAGE, encoding="utf-8")
        async with open_page(str(page_path), folder, _SIZE) as (page, _port):
            start = time.monotonic()
            for i in range(_SHOTS):
                await page.evaluate("t => window.draw(t)", i / 10)
                await page.screenshot(type="jpeg", quality=95)
            return time.monotonic() - start

    with tempfile.TemporaryDirectory() as folder:
        return asyncio.run(shots(folder))


def _encode() -> float:
    start = time.monotonic()
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=size={_SIZE[0]}x{_SIZE[1]}:rate=30:duration=5",
         "-c:v", "libx264", *tuning.ffmpeg_thread_args(), "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p", "-f", "null", "-"],
        check=True, capture_output=True, timeout=60)
    return time.monotonic() - start


def _cpu() -> float:
    import numpy as np

    a = np.random.default_rng(0).random((1500, 1500), dtype=np.float32)
    start = time.monotonic()
    for _ in range(20):
        a = a @ a
        a /= a.max()
    return time.monotonic() - start


_PARTS: Dict[str, Callable[[], float]] = {"draw": _draw, "encode": _encode, "cpu": _cpu}


@lru_cache(maxsize=1)
def pc_id() -> str:
    from services.render_estimate import hardware_profile

    return f"{platform.processor()} | {os.cpu_count()} | {hardware_profile()['gpu'] or 'no NVIDIA card'}"


def _result() -> dict:
    saved = render_timings.load()["pc"]
    return saved if saved.get("id") == pc_id() else {}


def is_done() -> bool:
    return bool(_result())


def scale(kind: str) -> float:
    """How many times longer this PC takes than the reference one; 1.0 when that is not known."""
    part = next((p for p, kinds in _KINDS.items() if kind in kinds), None)
    seconds = _result().get(part) if part else None
    return seconds / REFERENCE[part] if isinstance(seconds, (int, float)) and seconds > 0 else 1.0


def run() -> dict:
    result: Dict[str, Optional[float]] = {}
    for name, part in _PARTS.items():
        try:
            result[name] = round(part(), 3)
        except Exception as exc:
            logger.warning("Speed test: the %s part failed (%s).", name, exc)
            result[name] = None
    # Read again only now: a render may have saved its times meanwhile.
    render_timings.save({**render_timings.load(), "pc": {"id": pc_id(), **result}})
    return {"success": True, **result}
