# Notes: .agents/pymap/services/vdoprocessing/pydeckrecorder/live_plan.md
"""The leg recorder's instructions to its map page, kept so the video editor can play the walk without a video."""

import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from services import tuning
from services.projectfiles import read_json_object, write_json_atomic

from .common import logger
from .frame_sink import FrameSink
from .popupsequence import PAINT_JS

VERSION = 1
FILES = "live://"  # stands for the plan's own folder in its instructions
COLOR_PART = "kw.walker_color"  # the player recolors a plan, so a new color is no reason to make it again

# The page's own policy, and the loader that runs what the app (its parent, nobody else) sends.
_HEAD = (
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
    "script-src 'unsafe-inline' 'unsafe-eval' https: blob:; style-src 'unsafe-inline' https:; "
    "img-src https: data: blob: http://asset.localhost asset:; font-src https: data:; connect-src https: data: blob:; "
    'worker-src blob:">\n'
    '<script>addEventListener("message", (event) => {'
    " if (event.source === parent && event.data && event.data.script) (0, eval)(event.data.script); });</script>\n"
)


class Shot(bytes):
    """A picture of the page that knows how many instructions came before it."""

    calls = 0


class PlanSink(FrameSink):
    """Counts frames and clips like a recording, without pictures or FFmpeg."""

    async def _spawn_ffmpeg(self, out_path: str):
        return None, out_path

    async def _send(self, png_bytes: bytes) -> None:
        pass

    async def finalize(self) -> None:
        pass

    async def abort(self) -> None:
        pass


class LivePlan:
    def __init__(self, folder: Path, inputs: Dict[str, str], pictures: bool = True):
        self.folder, self.pictures = Path(folder), pictures
        self.inputs = {k: v for k, v in inputs.items() if k != COLOR_PART}
        self.color = inputs.get(COLOR_PART)
        self.calls: List[Dict[str, Any]] = []
        self.frames: List[int] = []
        self.port = 0

    def is_current(self) -> bool:
        """Whether the plan on disk is of these inputs, its color too, with what a recording leaves beside its clip."""
        noted = read_json_object(self.folder / "inputs.json")
        return (noted.get("version") == VERSION and noted.get("inputs") == self.inputs
                and noted.get("color") == self.color and noted.get("finished") is True and (self.folder / "plan.json").is_file())

    def finish(self) -> None:
        """Said last, once everything lies beside the plan: a job stopped before that leaves a plan nobody films."""
        path = self.folder / "inputs.json"
        if noted := read_json_object(path):
            write_json_atomic(path, {**noted, "finished": True}, indent=None)

    def watch(self, page, port: int) -> "_WatchedPage":
        self.port = port
        return _WatchedPage(page, self)

    def save(self, html_dir: str, sink: FrameSink, rings: list, key: Optional[str], **facts) -> None:
        try:
            self._save(Path(html_dir), sink, rings, key, facts)
        except (OSError, ValueError) as exc:
            if not self.pictures:
                raise
            logger.warning("The walk's live plan could not be saved; the editor plays its video. %s", exc)

    def _save(self, html_dir: Path, sink: FrameSink, rings: list, key: Optional[str], facts: Dict[str, Any]) -> None:
        clips = [{"file": Path(p).name, "start": s} for p, s in zip(sink.produced_paths, sink.clip_starts)]
        text = json.dumps({
            "fps": sink.fps, **facts, "calls": self.calls, "frames": self.frames, "clips": clips,
            "rings": [{"at": at, "x": x, "y": y, "color": list(color)[::-1]} for at, x, y, color in rings],
            "ring": {"count": tuning.LEG_RIPPLE_COUNT, "gap": tuning.LEG_RIPPLE_GAP_SECONDS,
                     "seconds": tuning.LEG_RIPPLE_SECONDS, "radius": tuning.LEG_RIPPLE_RADIUS_PX},
        }, ensure_ascii=False, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
        text = text.replace(f"http://127.0.0.1:{self.port}/", FILES)
        page = (html_dir / "leg.html").read_text(encoding="utf-8")
        page = page.replace("<head>", "<head>\n" + _HEAD, 1)
        if key:
            for quote in "'\"":
                page = page.replace(f"{quote}{key}{quote}", "decodeURIComponent(location.hash.slice(1))")
            if key in page or key in text:
                raise ValueError("The map key is where it was not expected.")
        part = self.folder.with_name(self.folder.name + ".part")
        shutil.rmtree(part, ignore_errors=True)
        try:
            shutil.copytree(html_dir, part, ignore=shutil.ignore_patterns("leg.html"))
            (part / "leg.html").write_text(page, encoding="utf-8")
            (part / "plan.json").write_text(text, encoding="utf-8")
            # Beside the plan, which can be 15 MB: services/live_walks.py reads this for every walk.
            (part / "inputs.json").write_text(json.dumps({
                "version": VERSION, "inputs": self.inputs, "color": self.color,
                "shape": {"fps": sink.fps, "size": facts.get("size"), "frames": len(self.frames), "clips": clips},
            }, ensure_ascii=False), encoding="utf-8")
            shutil.rmtree(self.folder, ignore_errors=True)
            part.rename(self.folder)
        finally:
            shutil.rmtree(part, ignore_errors=True)


class _WatchedPage:
    def __init__(self, page, plan: LivePlan):
        self._page, self._plan = page, plan

    def __getattr__(self, name):
        return getattr(self._page, name)

    async def evaluate(self, js: str, arg: Any = None):
        if js != PAINT_JS:
            self._plan.calls.append({"js": js, "arg": arg})
        elif not self._plan.pictures:
            return None
        return await self._page.evaluate(js, arg)

    async def add_style_tag(self, *, content: str):
        self._plan.calls.append({"css": content})
        return await self._page.add_style_tag(content=content)

    async def wait_for_timeout(self, ms: float) -> None:
        if self._plan.pictures:
            await self._page.wait_for_timeout(ms)

    async def screenshot(self, **options) -> Shot:
        shot = Shot(await self._page.screenshot(**options) if self._plan.pictures else b"-")
        shot.calls = len(self._plan.calls)
        return shot
