"""Waits for the browser to paint the frame just set up (two animation frames)."""


PAINT_JS = "() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"


async def _wait_for_paint(page) -> None:
    await page.evaluate(PAINT_JS)
