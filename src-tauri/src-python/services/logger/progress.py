"""Shared live-status tracker for the CLI and rendering engines.

Both main.py's CLI wrapper functions AND the actual production pipeline
(services.vdoprocessing.videopipeline, route2vdo.py, the spatial_renderer's
per-leg route rendering) import the same `tracker` singleton here, so a
waypoint being processed deep inside the real render engine shows up with
the exact same "[mm:ss] [n/N] ..." status line as running main.py's test_*
commands directly — one live-updating line per process, not a separate
progress mechanism per module.
"""

import json
import sys
import time
from typing import Callable, Optional


STAGES_PREFIX = "NAVIVI_STAGES"


def warn_user(code: str, detail: str = "") -> None:
    """Something was left out of a video that still gets made: one `NAVIVI_WARNING {"code", "detail"}` line on
    stderr, shown on the app's review and finish screens (code: "voice", "music", "subtitles" or "logo")."""
    tracker.clear()
    sys.stderr.write(f"NAVIVI_WARNING {json.dumps({'code': code, 'detail': detail}, ensure_ascii=False)}\n")
    sys.stderr.flush()


class StepTracker:
    """Shows what the pipeline is doing right now as a single in-place
    terminal line — no persistent step log, just "what's happening at this
    moment" (e.g. which waypoint is currently being processed), overwritten
    in place and erased once that work is done rather than piling up one
    line per step/item. Every line is stamped with elapsed time since the
    process started, and — for a multi-stage run (see `stage`) — an overall
    "[n/N]" counter, so a long run still reads as "how far along am I"
    rather than just "what's happening right this second".

    Deliberately silent unless stderr is a live terminal — when Tauri spawns
    this script, stderr is a pipe (not a tty), so this never emits ANSI
    control codes into the render-error stream or JSON parsed from stdout."""

    def __init__(self) -> None:
        # [NOTE] [Core] stderr is a pipe (not a tty) when Tauri spawns this script, so ANSI control codes are only emitted in an interactive terminal.
        self._live = sys.stderr.isatty()
        self._open = False
        self._start = time.monotonic()
        self._stage_num = 0
        self._stage_total = 0
        self._substep_total = 0
        self._substep_start = 0.0
        self.on_stage: Optional[Callable[[int], None]] = None

    def elapsed(self) -> str:
        secs = int(time.monotonic() - self._start)
        return f"{secs // 60:02d}:{secs % 60:02d}"

    def announce(self, stages: list) -> None:
        """Tells the app the whole stage list before the first stage: one line `NAVIVI_STAGES [{"id", "label"}, ...]`
        on stderr (the app reads it in utils/pipelineLog.ts and names stage n after the n-th entry, so it never
        matches titles). It also sets the "[n/N]" total. Every later stage() call is the next entry."""
        import json

        self._stage_total = len(stages)
        self.clear()
        sys.stderr.write(f"{STAGES_PREFIX} {json.dumps(stages, ensure_ascii=False)}\n")
        sys.stderr.flush()

    def stage(self, name: str, total: Optional[int] = None) -> None:
        """Marks the start of a new top-level pipeline stage. `total` (the
        overall stage count) only needs to be passed once, by whichever
        caller knows it up front — every show() call after this, including
        ones made deep inside a per-waypoint loop in a totally different
        module, then carries this stage's "[n/N]" until the next stage()
        call, since the tracker is a single shared instance for the whole
        process."""
        if total is not None:
            self._stage_total = total
        self._stage_num += 1
        if self.on_stage:
            self.on_stage(self._stage_num)
        self.show(name)

    def begin_substeps(self, total: int) -> None:
        """Marks the start of a loop of roughly-uniform-cost items (e.g. one
        map tile fetch per waypoint leg, one TTS call per line) so
        `show_item()` can append a live ETA — average time-per-item so far
        in THIS loop, times the items still remaining. Call once right
        before the loop starts; `total` doesn't need to match the stage's
        own [n/N] counter (a stage can run several substep loops back to
        back, e.g. TTS generation then subtitle burning)."""
        self._substep_total = total
        self._substep_start = time.monotonic()

    def show_item(self, index: int, text: str) -> None:
        """Like show(), but for the Nth (1-based) item of the loop started
        by begin_substeps() — appends an "ETA ~mm:ss" estimate once at
        least one prior item's duration is known to average from. Silent
        (no ETA suffix) on the very first item, since there's nothing yet
        to average."""
        eta_suffix = ""
        if self._substep_total and index > 1:
            elapsed = time.monotonic() - self._substep_start
            avg_per_item = elapsed / (index - 1)
            remaining_items = max(0, self._substep_total - (index - 1))
            eta_secs = int(avg_per_item * remaining_items)
            eta_suffix = f" — ETA ~{eta_secs // 60:02d}:{eta_secs % 60:02d}"
        self.show(f"{text}{eta_suffix}")

    def show(self, text: str) -> None:
        prefix = f"[{self.elapsed()}]"
        if self._stage_total:
            prefix += f" [{self._stage_num}/{self._stage_total}]"
        line = f"{prefix} {text}"
        if self._live:
            if self._open:
                sys.stderr.write("\r\x1b[2K")
            sys.stderr.write(line)
            self._open = True
        else:
            sys.stderr.write(f"{line}\n")
        sys.stderr.flush()

    def note(self, text: str) -> None:
        """A persistent line (e.g. a skipped item) printed above the live status line."""
        self.clear()
        sys.stderr.write(f"[{self.elapsed()}] {text}\n")
        sys.stderr.flush()

    def clear(self) -> None:
        if self._live and self._open:
            sys.stderr.write("\r\x1b[2K")
            sys.stderr.flush()
        self._open = False


# [NOTE] [Core] One shared instance per process — imported by main.py and by the
# production render engine (videopipeline/*, route2vdo.py, spatial_renderer)
# alike, so all of them report progress on the same live status line.
tracker = StepTracker()
