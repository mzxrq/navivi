"""The map pictures of a zoom are taken as soon as the map is drawn, as JPEG."""

import asyncio
import socket
import time
from contextlib import asynccontextmanager

import httpx

from services.mapfetcher import pydeck_overview
from services.vdoprocessing.comfyui_i2v_client import ComfyUII2VClient


class _Page:
    def __init__(self):
        self.done = []

    async def evaluate(self, js, arg=None):
        self.done.append(("tiles", arg) if js == pydeck_overview._LOADED_JS else ("view" if arg else "paint", arg))

    async def wait_for_timeout(self, ms):
        self.done.append(("wait", ms))

    async def screenshot(self, **options):
        self.done.append(("picture", options))
        return b"jpg"


def test_each_view_waits_for_its_tiles_and_not_for_a_fixed_time(monkeypatch):
    page = _Page()

    @asynccontextmanager
    async def opened(*_args, **_options):
        yield page, 0

    monkeypatch.setattr(pydeck_overview, "open_page", opened)
    frames = []
    asyncio.run(pydeck_overview._capture_zoom_frames("x.html", ".", (1920, 1080), [(135.0, 33.0, 12.0), (135.1, 33.1, 12.5)], frames))
    assert frames == [b"jpg", b"jpg"]
    one = ["view", "paint", "tiles", "picture"]
    assert [name for name, _ in page.done] == one * 2
    assert page.done[2] == ("tiles", pydeck_overview._TILES_MS)
    assert page.done[3] == ("picture", {"type": "jpeg", "quality": 95})


def test_a_missing_comfyui_is_noticed_at_once():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    started = time.monotonic()
    assert ComfyUII2VClient(f"http://127.0.0.1:{port}")._is_server_up() is False
    assert time.monotonic() - started < 1.2


def test_a_busy_comfyui_still_has_three_seconds_to_answer(monkeypatch):
    asked = {}

    def get(self, url, timeout):
        asked["timeout"] = timeout
        raise httpx.ReadTimeout("busy")

    monkeypatch.setattr(httpx.Client, "get", get)
    assert ComfyUII2VClient("http://127.0.0.1:1")._is_server_up() is False
    assert (asked["timeout"].read, asked["timeout"].connect) == (3.0, 0.5)
