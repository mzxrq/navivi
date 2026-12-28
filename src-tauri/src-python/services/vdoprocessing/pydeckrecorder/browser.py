# Notes: .agents/pymap/services/vdoprocessing/pydeckrecorder/browser.md
"""One headless browser on a local page, for the leg recorder and the overview's map captures."""

import asyncio
import base64
import os
import time
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Tuple

from .common import logger
from .httpserver import start_local_server
from .popupsequence import PAINT_JS

SETTLE_MS = 2500  # basemap tiles stream in after load: without this a first shot catches them mid-fade

_STEPPED_ARGS = (
    "--disable-gpu", "--enable-begin-frame-control", "--run-all-compositor-stages-before-draw",
    "--disable-new-content-rendering-timeout", "--disable-threaded-animation", "--disable-threaded-scrolling",
    "--disable-checker-imaging",
)
_FRAME_MS = 1000 / 30
_FRAME_LIMIT_SECONDS = 30
_SCRIPT_SECONDS = 0.05  # a script that takes longer is taken to wait for the page to be drawn

_MAP_LIMIT_SECONDS = 10
_MAP_READY_JS = """() => {
    const map = window.deckgl && window.deckgl.getMapboxMap && window.deckgl.getMapboxMap();
    if (map) map._fadeDuration = 0;
    return !!map && map.loaded() && !map._placementDirty;
}"""


class SteppedPage:
    """A page that draws only when it is asked to, so nothing is drawn between two pictures."""

    def __init__(self, page, cdp):
        self._page, self._cdp = page, cdp
        self._ticks = time.time() * 1000
        self._last = b""

    def __getattr__(self, name):
        return getattr(self._page, name)

    async def draw(self, **options):
        self._ticks += _FRAME_MS
        return await asyncio.wait_for(self._cdp.send("HeadlessExperimental.beginFrame", {
            "frameTimeTicks": self._ticks, "interval": _FRAME_MS, **options}), _FRAME_LIMIT_SECONDS)

    async def evaluate(self, js, arg=None):
        if js == PAINT_JS:
            await self.draw()  # drawn when this returns, so once is enough
            return None
        run = asyncio.ensure_future(self._page.evaluate(js, arg))
        try:
            while not (await asyncio.wait([run], timeout=_SCRIPT_SECONDS))[0]:
                await self.draw()  # the script may wait for the page to be drawn
            return run.result()
        finally:
            run.cancel()

    async def wait_for_map(self) -> None:
        """Until the map shows its present view with all its tiles and labels."""
        late = time.monotonic() + _MAP_LIMIT_SECONDS
        while time.monotonic() < late:
            await self.draw()  # until then the map still answers for the view before
            if await self.evaluate(_MAP_READY_JS):
                return
            await asyncio.sleep(0.01)

    async def screenshot(self, type="png", quality=None) -> bytes:
        shot = {"format": type, "optimizeForSpeed": True, **({"quality": quality} if quality else {})}
        data = (await self.draw(screenshot=shot)).get("screenshotData")
        if data:  # none when the page is as it was
            self._last = base64.b64decode(data)
        if not self._last:
            raise RuntimeError("The browser gave no picture.")
        return self._last


@asynccontextmanager
async def open_stepped_page(html_path: str, html_dir: str, output_size, map_ready: bool = False, **context_options):
    """Like open_page, for a SteppedPage; `map_ready`: only once its map is drawn."""
    from playwright.async_api import async_playwright

    width, height = output_size
    scale = context_options.get("device_scale_factor", 1)  # a stepped picture takes it from the browser, not from the page
    server, port = start_local_server(html_dir)
    try:
        rel_path = os.path.relpath(html_path, html_dir).replace("\\", "/")
        async with async_playwright() as p:
            context = await p.chromium.launch_persistent_context(
                "", headless=True, args=[*_STEPPED_ARGS, f"--force-device-scale-factor={scale}"], viewport={"width": width, "height": height}, **context_options)
            try:
                first = await context.new_cdp_session(context.pages[0])
                async with context.expect_page(timeout=15000) as opened:
                    await first.send("Target.createTarget", {
                        "url": "about:blank", "width": width, "height": height, "enableBeginFrameControl": True})
                page = await opened.value
                page.on("pageerror", lambda exc: logger.error(f"  [PAGE ERROR] {exc}"))
                cdp = await context.new_cdp_session(page)
                await cdp.send("HeadlessExperimental.enable")
                await page.goto(f"http://127.0.0.1:{port}/{rel_path}")  # no frame may be asked for while it loads
                stepped = SteppedPage(page, cdp)
                if map_ready:
                    await stepped.wait_for_map()
                yield stepped, port
            finally:
                await context.close()
    finally:
        server.shutdown()
        server.server_close()


@asynccontextmanager
async def open_page(html_path: str, html_dir: str, output_size, **context_options):
    from playwright.async_api import async_playwright

    server, port = start_local_server(html_dir)
    try:
        rel_path = os.path.relpath(html_path, html_dir).replace("\\", "/")
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            try:
                context = await browser.new_context(
                    viewport={"width": output_size[0], "height": output_size[1]}, **context_options)
                page = await context.new_page()
                page.on("pageerror", lambda exc: logger.error(f"  [PAGE ERROR] {exc}"))
                await page.goto(f"http://127.0.0.1:{port}/{rel_path}")
                try:
                    await page.wait_for_load_state("load", timeout=5000)
                except Exception as exc:
                    logger.info("The page did not report loaded in time (%s).", exc)
                await page.wait_for_timeout(SETTLE_MS)
                yield page, port
            finally:
                await browser.close()
    finally:
        server.shutdown()
        server.server_close()


@asynccontextmanager
async def open_quick_page(html_path: str, html_dir: str, output_size: Tuple[int, int], map_ready: bool = False, **context_options):
    """A SteppedPage, or open_page's where this PC cannot start one."""
    async with AsyncExitStack() as stack:
        try:
            opened = await stack.enter_async_context(
                open_stepped_page(html_path, html_dir, output_size, map_ready=map_ready, **context_options))
        except Exception as exc:
            logger.warning("The quick browser did not start (%s); using the ordinary one.", exc)
            opened = await stack.enter_async_context(open_page(html_path, html_dir, output_size, **context_options))
        yield opened
