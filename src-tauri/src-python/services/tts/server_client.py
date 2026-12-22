# Notes: .agents/pymap/services/tts/server_client.md

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, ClassVar, Dict, Optional
from urllib.parse import urlsplit

import httpx

from services import render_timings
from services.logger.logger import setup_logger
from services.processes import kill_process_tree as _kill_process_tree, pidfile_pid

logger = setup_logger("TTSEngine")

DEFAULT_SERVER_PORT = 8088
HEALTH_TIMEOUT_SECONDS = 3.0
PID_LOOKUP_TIMEOUT_SECONDS = 5
PID_COMMAND_LINE_TIMEOUT_SECONDS = 15


def _detached_popen_kwargs() -> Dict[str, Any]:
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


class _LocalServerClient:

    _SERVER_DIR: ClassVar[Path]
    _SERVER_VENV_PYTHON: ClassVar[Path]
    _ACTIVITY_FILE: ClassVar[Path]
    _PIDFILE: ClassVar[Path]
    # What the server's command line contains, to tell it from an unrelated process that reused a stale pidfile's PID.
    _PROCESS_MARKER: ClassVar[str]
    _SERVER_NAME: ClassVar[str]

    _SERVER_START_TIMEOUT_SECONDS: ClassVar[float] = 600.0
    _SERVER_POLL_INTERVAL_SECONDS: ClassVar[float] = 1.0

    _IDLE_TIMEOUT_SECONDS: ClassVar[float] = 600.0

    _server_process: Optional[subprocess.Popen] = None

    base_url: str

    def _spawn_server(self, port: int, popen_kwargs: Dict[str, Any]) -> subprocess.Popen:
        raise NotImplementedError

    def _missing_server_message(self) -> str:
        raise NotImplementedError

    def _health_url(self) -> str:
        parts = urlsplit(self.base_url)
        return f"{parts.scheme}://{parts.netloc}/health"

    async def _is_server_up(self) -> bool:
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(self._health_url(), timeout=HEALTH_TIMEOUT_SECONDS)
                return response.status_code == 200
        except httpx.HTTPError:
            return False

    @staticmethod
    def _pid_is_alive(pid: int) -> bool:
        if os.name == "nt":
            try:
                result = subprocess.run(
                    ["tasklist", "/FI", f"PID eq {pid}"],
                    capture_output=True, text=True, timeout=PID_LOOKUP_TIMEOUT_SECONDS,
                )
                return str(pid) in result.stdout
            except Exception:
                return False
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False

    @classmethod
    def _pidfile_pid(cls) -> Optional[int]:
        return pidfile_pid(cls._PIDFILE)

    @staticmethod
    def _pid_command_line(pid: int) -> Optional[str]:
        """The command line of a running process, or None when it cannot be read (no PowerShell, a timeout, no /proc)."""
        try:
            if os.name == "nt":
                return subprocess.run(
                    ["powershell", "-NoProfile", "-Command",
                     f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine"],
                    capture_output=True, text=True, timeout=PID_COMMAND_LINE_TIMEOUT_SECONDS,
                ).stdout
            return Path(f"/proc/{pid}/cmdline").read_bytes().decode(errors="replace")
        except Exception:
            return None

    @classmethod
    def _pid_is_server(cls, pid: int) -> bool:
        """Guards against a stale pidfile whose PID now belongs to something else."""
        return cls._PROCESS_MARKER in (cls._pid_command_line(pid) or "")

    @classmethod
    def _other_process_is_starting_server(cls) -> bool:
        pid = cls._pidfile_pid()
        if pid is None or not cls._pid_is_alive(pid):
            return False
        command_line = cls._pid_command_line(pid)
        if command_line is None or cls._PROCESS_MARKER in command_line:
            return True
        logger.info("%s pidfile names PID %s, which is another program now; ignoring it.", cls._SERVER_NAME, pid)
        cls._PIDFILE.unlink(missing_ok=True)
        return False

    @classmethod
    def _own_server_alive(cls) -> bool:
        process = cls._server_process
        return process is not None and process.poll() is None

    def _touch_activity(self) -> None:
        try:
            self._ACTIVITY_FILE.touch()
        except OSError:
            pass

    def _start_idle_watchdog(self, server_pid: int) -> None:
        watchdog_script = Path(__file__).resolve().parent / "idle_watchdog.py"
        subprocess.Popen(
            [
                sys.executable, str(watchdog_script),
                str(server_pid), str(self._ACTIVITY_FILE),
                str(self._IDLE_TIMEOUT_SECONDS),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **_detached_popen_kwargs(),
        )

    def _start_server(self) -> None:
        """Spawns the server, records its pid for other processes, and starts the idle watchdog."""
        logger.info(
            "Irodori TTS server not reachable at %s — starting it as a "
            "subprocess (this can take a while on first run while it "
            "downloads/loads the model)...",
            self.base_url,
        )
        port = urlsplit(self.base_url).port or DEFAULT_SERVER_PORT
        type(self)._server_process = self._spawn_server(port, _detached_popen_kwargs())
        self._PIDFILE.write_text(str(type(self)._server_process.pid))
        self._touch_activity()
        self._start_idle_watchdog(type(self)._server_process.pid)

    async def _wait_until_healthy(self) -> None:
        """Polls /health until the server answers; raises if it dies while starting or never comes up."""
        deadline = time.monotonic() + self._SERVER_START_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            if await self._is_server_up():
                logger.info("Irodori TTS server is up at %s.", self.base_url)
                return
            process = type(self)._server_process
            if process is not None and process.poll() is not None:
                raise RuntimeError(
                    "Irodori TTS server subprocess exited while starting up — "
                    f"see {self._SERVER_DIR / 'server.log'} for details."
                )
            if process is None:
                other = self._pidfile_pid()
                if other is not None and not self._pid_is_alive(other):
                    raise RuntimeError(
                        f"The {self._SERVER_NAME} server another process was starting stopped before it was ready — "
                        f"see {self._SERVER_DIR / 'server.log'} for details."
                    )
            await asyncio.sleep(self._SERVER_POLL_INTERVAL_SECONDS)

        raise RuntimeError(
            f"Irodori TTS server did not become healthy within "
            f"{self._SERVER_START_TIMEOUT_SECONDS:.0f}s of starting."
        )

    async def _ensure_server_running(self) -> None:
        if await self._is_server_up():
            logger.info("Irodori TTS server already up at %s.", self.base_url)
            return

        if not self._SERVER_VENV_PYTHON.exists():
            raise RuntimeError(self._missing_server_message())

        with render_timings.piece("voice_start", self._ENGINE or "irodori") as start:
            await self._bring_server_up()
            start.units = 1

    async def _bring_server_up(self) -> None:
        if not self._own_server_alive():
            if self._other_process_is_starting_server():
                logger.info(
                    "Another process is already starting the Irodori TTS "
                    "server — waiting for it instead of starting a second copy."
                )
            else:
                self._start_server()

        await self._wait_until_healthy()

    @classmethod
    def stop_server(cls) -> None:
        if cls._server_process is not None and cls._server_process.poll() is None:
            logger.info("Stopping Irodori TTS server (%s) to free its resources for the next step.", cls._server_process.pid)
            _kill_process_tree(cls._server_process.pid)
            cls._server_process = None
            cls._PIDFILE.unlink(missing_ok=True)
            return
        # Started by another process (e.g. a voice preview): stop it via the pidfile.
        try:
            pid = int(cls._PIDFILE.read_text().strip())
        except (OSError, ValueError):
            return
        if cls._pid_is_server(pid):
            logger.info("Stopping Irodori TTS server (%s) started by another process.", pid)
            _kill_process_tree(pid)
        cls._PIDFILE.unlink(missing_ok=True)
