"""One headless browser on a local page, for the leg recorder and the overview's map captures."""

import os
from contextlib import asynccontextmanager

from .common import logger
from .httpserver import start_local_server

SETTLE_MS = 2500  # basemap tiles stream in after load: without this a first shot catches them mid-fade


@asynccontextmanager
async def open_page(html_path: str, html_dir: str, output_size, **context_options):
    """Serves `html_dir`, opens `html_path` at `output_size` and lets the map settle. Yields (page, server port);
    the browser and the server are closed on the way out, error or not."""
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
