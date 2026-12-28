# Notes: .agents/pymap/services/render_timings.md
"""How long each piece of a video took to make on this PC."""

import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, List, Optional, Sequence, Set, Tuple

from services.logger.logger import setup_logger

logger = setup_logger("RenderTimings")

KINDS = ("voice", "voice_start", "photo", "clip", "intro", "overview", "live", "leg", "ending", "outro", "export", "stage")
KEEP = 20

_clock = time.monotonic
_open: List["Piece"] = []
_made: Set[Tuple[str, str]] = set()
_prefix = ""


class Piece:
    """One piece being made; whoever makes it sets `units` (its size) once it is done."""

    def __init__(self, kind: str, variant: str, name: str):
        self.kind, self.variant, self.name = kind, variant, name
        self.units = 0.0
        self.inside = 0.0  # seconds of the pieces made within this one
        self.count = 0  # how many those were
        self.reused = False

    def video(self, path) -> None:
        """Takes the size from a finished clip: its seconds, and its frame size as the variant."""
        self.units, size = clip_info(path)
        self.variant = size or self.variant


def timings_path() -> Path:
    override = os.environ.get("NAVIVI_TIMINGS_FILE")
    return Path(override) if override else Path.home() / "Documents" / "Navivi" / "render_timings_v2.json"


def load() -> dict:
    try:
        data = json.loads(timings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    return {k: data[k] if isinstance(data.get(k), dict) else {} for k in ("pieces", "pc")}


def save(data: dict) -> None:
    from services.projectfiles import write_json_atomic

    try:
        timings_path().parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(timings_path(), data, indent=None)
    except OSError as exc:
        logger.info("Could not save the render times (%s).", exc)


def _samples(data: dict, kind: str, variant: str) -> list:
    rows = data["pieces"].get(f"{kind}|{variant}")
    return [r for r in rows if isinstance(r, dict) and r.get("units") and "seconds" in r] if isinstance(rows, list) else []


def rate(kind: str, variant: str = "", data: Optional[dict] = None) -> Tuple[float, int]:
    """(seconds per unit, how many pieces that comes from)."""
    rows = _samples(data or load(), kind, variant)
    units = sum(r["units"] for r in rows)
    return (sum(r["seconds"] for r in rows) / units, len(rows)) if units else (0.0, 0)


def clip_info(path) -> Tuple[float, str]:
    """(seconds, "WxH") of a video; (0, "") when it cannot be read."""
    from services.media_facts import remembered

    seconds, size = remembered("clip", path, lambda: _clip_info(path)) or (0.0, "")
    return seconds, size


def _clip_info(path) -> Optional[Tuple[float, str]]:
    import cv2

    cap = cv2.VideoCapture(str(path))
    try:
        fps, frames = cap.get(cv2.CAP_PROP_FPS), cap.get(cv2.CAP_PROP_FRAME_COUNT)
        w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    finally:
        cap.release()
    return (round(frames / fps, 3), f"{w}x{h}") if fps > 0 and frames > 0 and w and h else None


def begin_run() -> None:
    _made.clear()
    _open.clear()  # a run that failed inside a piece leaves it open


def made() -> Set[Tuple[str, str]]:
    """(kind, name) of every piece made since begin_run."""
    return set(_made)


def reused() -> None:
    """Says that the piece being timed was kept or copied from before, so its time is not this PC's speed."""
    if _open:
        _open[-1].reused = True


@contextmanager
def naming(prefix: str) -> Iterator[None]:
    """Pieces made inside carry `prefix` on their names (the sub course's legs are numbered from 1 again)."""
    global _prefix
    before, _prefix = _prefix, prefix
    try:
        yield
    finally:
        _prefix = before


@contextmanager
def piece(kind: str, variant: str = "", name: str = "") -> Iterator[Piece]:
    """Times one piece; one that fails, or whose `units` stay 0 (it was reused), is not recorded."""
    current = Piece(kind, variant, _prefix + name)
    parent = _open[-1] if _open else None
    _open.append(current)
    start, done = _clock(), False
    try:
        yield current
        done = True
    finally:
        if current in _open:
            _open.remove(current)
        seconds = _clock() - start
        if parent is not None:
            parent.inside += seconds
        if done and current.units > 0 and not current.reused:
            if parent is not None:
                parent.count += 1
            _record(current, seconds - current.inside)


def _record(current: Piece, seconds: float) -> None:
    if current.kind != "stage":
        _made.add((current.kind, current.name))
    from services.projectfiles import locked

    with locked(timings_path()):
        data, key = load(), f"{current.kind}|{current.variant}"
        rows = [*_samples(data, current.kind, current.variant), {"units": round(current.units, 3), "seconds": round(seconds, 2)}]
        data["pieces"][key] = rows[-KEEP:]
        save(data)


class StageRecorder:
    """Times what a stage does around its pieces (starting, waiting, joining), apart for stages that made nothing."""

    def __init__(self, stages: Sequence[str]):
        self._stages = stages
        self._context = None
        self._piece: Optional[Piece] = None

    def on_stage(self, number: int) -> None:
        self.finish()
        if 1 <= number <= len(self._stages):
            self._context = piece("stage", self._stages[number - 1])
            self._piece = self._context.__enter__()

    def finish(self) -> None:
        if self._context is None:
            return
        self._piece.units = 1
        self._piece.variant += ":made" if self._piece.count else ":idle"
        self._context.__exit__(None, None, None)
        self._context = self._piece = None
