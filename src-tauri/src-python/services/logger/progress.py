# Notes: .agents/pymap/services/logger/progress.md

import json
import sys
import time
from typing import Callable, Optional


STAGES_PREFIX = "NAVIVI_STAGES"


def warn_user(code: str, detail: str = "") -> None:
    tracker.clear()
    sys.stderr.write(f"NAVIVI_WARNING {json.dumps({'code': code, 'detail': detail}, ensure_ascii=False)}\n")
    sys.stderr.flush()


class StepTracker:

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
        import json

        self._stage_total = len(stages)
        self.clear()
        sys.stderr.write(f"{STAGES_PREFIX} {json.dumps(stages, ensure_ascii=False)}\n")
        sys.stderr.flush()

    def stage(self, name: str, total: Optional[int] = None) -> None:
        if total is not None:
            self._stage_total = total
        self._stage_num += 1
        if self.on_stage:
            self.on_stage(self._stage_num)
        self.show(name)

    def begin_substeps(self, total: int) -> None:
        self._substep_total = total
        self._substep_start = time.monotonic()

    def show_item(self, index: int, text: str) -> None:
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


tracker = StepTracker()
