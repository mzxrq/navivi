"""Helpers for the local server processes (TTS engines, ComfyUI)."""

import os
import subprocess
from pathlib import Path
from typing import Optional


def kill_process_tree(pid: int) -> None:
    """/T also takes down the children a server process spawned. idle_watchdog.py runs as a script and keeps its own."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        import signal

        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def pidfile_pid(path: Path) -> Optional[int]:
    try:
        return int(path.read_text().strip())
    except (OSError, ValueError):
        return None
