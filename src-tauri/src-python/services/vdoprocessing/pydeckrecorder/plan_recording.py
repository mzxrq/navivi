# Notes: .agents/pymap/services/vdoprocessing/pydeckrecorder/plan_recording.md
"""Films a walk from its live plan: the same instructions and frames, shared out over several pages."""

import asyncio
import json
import re
from bisect import bisect_left
from pathlib import Path
from typing import Any, Dict, List

from services import tuning

from .browser import open_stepped_page
from .frame_sink import FrameSink
from .live_plan import FILES
from .ripple import ripple_frame
from .stopby_pause import _FRAME_SHOT

# Runs instructions one after another in one go, each as the recorder's page.evaluate / add_style_tag would.
_RUN_JS = """async (calls) => {
    for (const { js, arg, css } of calls) {
        if (css !== undefined) {
            const style = document.createElement('style');
            style.textContent = css;
            document.head.append(style);
            continue;
        }
        const made = (0, eval)(js);
        await (typeof made === 'function' ? made(arg) : made);
    }
}"""
_MOVE_COST = 3
_VIEW = re.compile(r"viewState:\s*\{[^}]*\}")


def _view_of(calls: List[Dict[str, Any]], before: Any) -> Any:
    """Where these instructions leave the camera: `before` when they do not say."""
    for call in reversed(calls):
        if views := _VIEW.findall(call.get("js") or ""):
            return views[-1], json.dumps(call.get("arg"))
    return before


def _camera_moves(calls: List[Dict[str, Any]], shots: List[int]) -> List[bool]:
    """For each picture, whether the camera moved since the one before."""
    moves, done, view = [], 0, None
    for count in shots:
        before, view = view, _view_of(calls[done:count], view)
        moves.append(view != before)
        done = count
    return moves


def _shares(moves: List[bool], pages: int) -> List[slice]:
    """Pictures for each page that take about as long: the map is drawn anew where the camera moves."""
    cost = [0]
    for moved in moves:
        cost.append(cost[-1] + (_MOVE_COST if moved else 1))
    ends = [bisect_left(cost, cost[-1] * i / pages) for i in range(pages + 1)]
    return [slice(a, b) for a, b in zip(ends, ends[1:])]


async def _film(
    folder: Path, key: str, size, text: str, shots: List[int], moves: List[bool], pictures: Dict[int, asyncio.Future],
) -> None:
    """Pictures of the page after `shots[i]` instructions, into `pictures`."""
    async with open_stepped_page(f"{folder / 'leg.html'}#{key}", str(folder), size, bypass_csp=True) as (page, port):
        calls = json.loads(text.replace(FILES, f"http://127.0.0.1:{port}/"))
        done = 0
        for i, count in enumerate(shots):
            todo, done = calls[done:count], count
            if todo:
                await page.evaluate(_RUN_JS, todo)
            if i == 0 or moves[i]:
                await page.wait_for_map()
            pictures[count].set_result(await page.screenshot(**_FRAME_SHOT))


async def _record(folder: Path, output_path: str, key: str, pages: int) -> List[str]:
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    text = json.dumps(plan["calls"])
    shots = sorted(set(plan["frames"]))
    pictures = {count: asyncio.get_running_loop().create_future() for count in shots}
    cuts = {clip["start"] for clip in plan["clips"][1:]}
    rings = [(r["at"], r["x"], r["y"], tuple(r["color"][::-1])) for r in plan["rings"]]
    moves = _camera_moves(plan["calls"], shots)
    shares = _shares(moves, max(1, min(pages, len(shots) // 40)))

    async def write() -> List[str]:
        sink = await FrameSink.open(output_path, plan["fps"])
        try:
            for n, count in enumerate(plan["frames"]):
                if n and count != plan["frames"][n - 1]:
                    del pictures[plan["frames"][n - 1]]  # a long walk's pictures would take a GB
                if n in cuts:
                    await sink.cut()
                await sink.write(ripple_frame(await pictures[count], rings, n, plan["fps"]))
        except BaseException:
            await sink.abort()
            raise
        await sink.finalize()
        return sink.produced_paths

    async with asyncio.TaskGroup() as group:
        for share in shares:
            group.create_task(_film(
                folder, key, plan["size"], text, shots[share], moves[share], pictures))
        written = group.create_task(write())
    return written.result()


def record_plan(folder: Path, output_path: str, mapbox_key: str) -> List[str]:
    return asyncio.run(_record(Path(folder), output_path, mapbox_key, tuning.WALK_PAGES_AT_ONCE))
