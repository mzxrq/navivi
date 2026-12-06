"""A stand-in browser and ffmpeg for the 3D leg recorder: everything the recorder tells the page and the clip is
logged, so a refactor can be checked without a graphics card, a map key or a real browser."""

import hashlib
import json
import re
from pathlib import Path
from typing import Any, List

from services.vdoprocessing.pydeckrecorder import frame_sink, pedestrian


def _plain(value: Any) -> Any:
    """Arguments as stable JSON: the local server's port and floating-point noise do not count."""
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, str):
        value = re.sub(r"127\.0\.0\.1:\d+", "127.0.0.1:PORT", value)
        return value if len(value) <= 200 else "sha:" + hashlib.sha1(value.encode()).hexdigest()[:12]
    if isinstance(value, bytes):
        return "bytes:" + hashlib.sha1(value).hexdigest()[:12]
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value if value is None or isinstance(value, (int, bool)) else float(round(float(value), 4))


class Trace:
    def __init__(self) -> None:
        self.events: List[str] = []

    def add(self, *event) -> None:
        self.events.append(json.dumps(_plain(list(event)), ensure_ascii=False, sort_keys=True))

    def summary(self) -> dict:
        kinds = [json.loads(e)[0] for e in self.events]
        return {
            "events": len(self.events),
            "frames": kinds.count("frame"),
            "clips": kinds.count("clip"),
            "sha": hashlib.sha1("\n".join(self.events).encode()).hexdigest(),
        }


class FakePage:
    def __init__(self, trace: Trace) -> None:
        self.trace = trace
        self.shots = 0

    def on(self, *_):
        pass

    async def goto(self, url):
        self.trace.add("goto", url.rsplit("/", 1)[-1])

    async def wait_for_load_state(self, *_, **__):
        pass

    async def wait_for_timeout(self, ms):
        self.trace.add("wait", ms)

    async def evaluate(self, script, arg=None):
        self.trace.add("js", hashlib.sha1(" ".join(script.split()).encode()).hexdigest()[:10], arg)  # indentation aside
        return []  # no on-screen props to keep clear of

    async def screenshot(self, **_):
        self.shots += 1
        return f"shot{self.shots}".encode()


class FakePlaywright:
    """`async with async_playwright() as p`: p.chromium.launch() -> browser -> context -> page."""

    def __init__(self, trace: Trace) -> None:
        self.page = FakePage(trace)
        self.chromium = self

    def __call__(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def launch(self, **_):
        return self

    async def new_context(self, **_):
        return self

    async def new_page(self):
        return self.page

    async def close(self):
        pass


def install(monkeypatch, trace: Trace) -> None:
    monkeypatch.setattr("playwright.async_api.async_playwright", FakePlaywright(trace))

    class _Stdin:
        def write(self, data):
            trace.add("frame", data)

        async def drain(self):
            pass

        def close(self):
            pass

    class _Proc:
        stdin = _Stdin()
        returncode = 0

        async def wait(self):
            return 0

        def kill(self):
            pass

    async def spawn(self, out_path):
        trace.add("clip", Path(out_path).name)
        temp = out_path + ".tmp"
        Path(temp).write_bytes(b"clip")
        return _Proc(), temp

    monkeypatch.setattr(frame_sink.FrameSink, "_spawn_ffmpeg", spawn)

    def ripple(frame, rings, count, fps):  # the fake screenshots are not pictures: log the rings, paint none
        if rings:
            trace.add("rings", rings)
        return frame

    monkeypatch.setattr(pedestrian, "ripple_frame", ripple)
