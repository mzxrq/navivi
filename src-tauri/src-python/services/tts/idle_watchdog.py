# Notes: .agents/pymap/services/tts/idle_watchdog.md

from __future__ import annotations

import os
import subprocess
import sys
import time
from typing import Optional

import psutil


def _started_at(pid: int) -> Optional[float]:
    try:
        return psutil.Process(pid).create_time()
    except psutil.Error:
        return None


# [HACK] [Util] Force-kills the process tree; taskkill /T/F is the Windows equivalent of a hard SIGTERM to a whole process group
def _kill(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        import signal

        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def main() -> None:
    pid = int(sys.argv[1])
    activity_file = sys.argv[2]
    idle_timeout = float(sys.argv[3])
    poll_interval = min(30.0, max(5.0, idle_timeout / 10))
    started = _started_at(pid)
    if started is None:
        return

    while True:
        time.sleep(poll_interval)

        if _started_at(pid) != started:
            return  # server already gone (crashed, or stopped by the pipeline), even if its PID is in use again

        try:
            last_active = os.path.getmtime(activity_file)
        except OSError:
            last_active = time.time()

        if time.time() - last_active >= idle_timeout:
            _kill(pid)
            return


if __name__ == "__main__":
    main()
