"""The natural voice (Irodori-TTS): its client and its setup. Everything shared with the other voices (chunking, retakes,
the phrase cache, server reuse) is the app's ServerVoiceClient.

Setup puts the upstream server's source (fetched as a zip, so git is not needed) under bin/Irodori-TTS-Server with its own
venv and model. Recorded voices in `voices/` are never overwritten. Idempotent, so it also repairs a half-finished setup."""

from __future__ import annotations

import asyncio
import io
import os
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import Any, ClassVar, Dict, Final, Optional

import httpx

from services import install_progress, runtime_paths, system_runtime, tuning
from services.engine_setup import _run, find_uv, pick_backend
from services.logger.logger import setup_logger
from services.runtime_paths import server_environ
from services.tts import phrase_cache
from services.tts.clients import ServerVoiceClient
from services.tts.errors import TTSNotReady

logger = setup_logger("Irodori")

IRODORI_CHECKPOINT = "Aratako/Irodori-TTS-v5-Small"
LATENT_ENCODE_TIMEOUT_SECONDS = 600
LATENT_HASH_CHARS = 12
# pinned: upstream's `main` changes the request fields and the checkpoint format without notice
SOURCE_COMMIT = "274f55f8db3b127b902387a76999efd7006f9f0d"
SOURCE_ZIP = f"https://github.com/Aratako/Irodori-TTS-Server/archive/{SOURCE_COMMIT}.zip"
SOURCE_STAMP = ".source_commit"  # written once the pinned source's packages are installed
PYTHON_VERSION = "3.12"  # the server's requires-python
KEEP = {"voices"}  # the user's own folder inside the project

_latent_failures: set = set()


def ensure_reference_latent(voice: str) -> Optional[Path]:
    """Encodes `voice`'s reference file into a latent next to the voices (once per file content) using the server's own Python."""
    from services.tts import voices

    path = voices.voice_file(voice)
    python = IrodoriTTSClient._SERVER_VENV_PYTHON
    if path is None or not python.exists() or voice in _latent_failures:
        return None
    out = voices.voices_dir() / ".latents" / f"{voice}-{voices._sha256(path)[:LATENT_HASH_CHARS]}.pt"
    if out.exists():
        return out
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        logger.info("Encoding the reference voice '%s' once (saves ~5 s on every narration line)...", voice)
        result = subprocess.run(
            [str(python), str(Path(__file__).with_name("make_latent.py")), str(path), str(out)],
            capture_output=True, encoding="utf-8", errors="replace", timeout=LATENT_ENCODE_TIMEOUT_SECONDS,
        )
        if result.returncode == 0 and out.exists():
            for stale in out.parent.glob(f"{voice}-*.pt"):  # latents of earlier versions of this recording
                if stale != out:
                    stale.unlink(missing_ok=True)
            return out
        logger.warning("Could not encode the reference voice, using the plain file: %s", result.stderr[-300:])
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("Could not encode the reference voice, using the plain file: %s", exc)
    _latent_failures.add(voice)
    return None


class IrodoriTTSClient(ServerVoiceClient):
    """Handles communication with the local Irodori TTS service."""

    _ENGINE: ClassVar[str] = "irodori"

    _SERVER_DIR: Final[Path] = runtime_paths.engine_dir("Irodori-TTS-Server")
    _SERVER_VENV_PYTHON: Final[Path] = runtime_paths.venv_python(_SERVER_DIR)
    _ACTIVITY_FILE: Final[Path] = _SERVER_DIR / ".last_active"

    # Written with the spawning process's PID right after Popen, so a
    # second, separate `main.py` invocation racing to start the server at
    # nearly the same moment (before either can see the other's server as
    # healthy) can detect "someone else is already starting it" and just
    # wait, instead of spawning its own second copy.
    _PIDFILE: Final[Path] = _SERVER_DIR / ".server.pid"

    _PROCESS_MARKER: ClassVar[str] = "irodori_openai_tts"
    _SERVER_NAME: ClassVar[str] = "Irodori TTS"

    _server_process: Optional[subprocess.Popen] = None

    def _spawn_server(self, port: int, popen_kwargs: Dict[str, Any]) -> subprocess.Popen:
        """Starts the server process in its own venv, with its model."""
        if not source_current(self._SERVER_DIR):
            raise TTSNotReady("The natural voice was updated. Open Settings > Voice and set up Irodori-TTS again.")
        log_path = self._SERVER_DIR / "server.log"
        log_file = open(log_path, "ab")
        # Base device from env or tuning.py
        device = os.environ.get("NAVIVI_TTS_DEVICE") or tuning.TTS_DEVICE

        # [Hardware Detection] Check frontend flag first, fallback to nvidia-smi
        if self.config.hardware_override == "low":
            has_nvidia = False
            logger.info("Hardware override set to 'low'. Forcing TTS to CPU mode.")
        elif self.config.hardware_override == "high":
            has_nvidia = True
            logger.info("Hardware override set to 'high'. Trusting GPU presence.")
        else:
            has_nvidia = shutil.which("nvidia-smi") is not None

        # Force CPU fallback for older PCs
        if not has_nvidia and device != "cpu":
            logger.warning("No NVIDIA GPU detected/reported. Forcing TTS device to 'cpu' and precision to 'fp32'.")
            device = "cpu"

        # bf16 requires a CUDA GPU, standard CPUs need fp32
        precision = "bf16" if device == "cuda" else "fp32"

        from services.tts.voices import voices_dir

        server_env = {
            **server_environ(),
            "IRODORI_MODEL_DEVICE": device,
            "IRODORI_CODEC_DEVICE": device,
            "IRODORI_HF_CHECKPOINT": IRODORI_CHECKPOINT,
            "IRODORI_MODEL_PRECISION": precision,
            "IRODORI_VOICES_DIR": str(voices_dir()),
        }
        logger.info("Irodori TTS server device: %s (Precision: %s).", device, precision)
        proc = subprocess.Popen(
            [
                str(self._SERVER_VENV_PYTHON), "-m", "irodori_openai_tts",
                "--host", "127.0.0.1", "--port", str(port),
            ],
            cwd=str(self._SERVER_DIR),
            env=server_env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            **popen_kwargs,
        )
        # The child holds its own copy of the handle; ours would stay open (and lock server.log) for as long as this process lives.
        log_file.close()
        return proc

    @classmethod
    def is_ready(cls) -> bool:
        return cls._SERVER_VENV_PYTHON.exists() and source_current(cls._SERVER_DIR)

    @classmethod
    def install(cls) -> Dict[str, Any]:
        return install_irodori()

    def _missing_server_message(self) -> str:
        return (
            f"Irodori TTS server isn't reachable at {self.base_url} and its "
            f"venv wasn't found at {self._SERVER_VENV_PYTHON} to auto-start it. "
            "Open Settings > Voice and press Set up natural voice, or start the server by hand."
        )

    async def call_api(self, text: str) -> bytes:
        """Makes an HTTP POST request to the local Irodori TTS API to generate speech.
        If the connection is refused/closed (server not running) OR the
        connection attempt just times out (server starting up too slowly to
        accept it yet — httpx.ConnectTimeout is a SEPARATE exception class
        from ConnectError, not a subclass, so both need to be caught here),
        starts/waits for it as a subprocess and retries once it's healthy."""
        payload = self.config.to_payload(tuning.TTS_IRODORI_LEAD_IN + text)

        # A line spoken before (in this or any project) is not synthesized again; ~40 s each on a CPU.
        key = phrase_cache.cache_key({**payload, "checkpoint": IRODORI_CHECKPOINT}, self._voice_sha256())
        cached = self._cached_line(key)
        if cached is not None:
            logger.info("TTS line served from the cache (%d characters).", len(text))
            return cached

        wire = await self._with_reference_latent(payload)
        try:
            audio = await self._post_speech(wire)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            await self._ensure_server_running()
            audio = await self._post_speech(wire)
        phrase_cache.put(key, audio)
        return audio

    async def _with_reference_latent(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """The payload with the voice's reference audio encoded once and reused.

        The server otherwise re-encodes the wav on every request (~5 s on a CPU).
        Anything that goes wrong falls back to the plain voice, which the server resolves itself.
        """
        latent = await asyncio.to_thread(ensure_reference_latent, self.config.voice)
        if latent is None:
            return payload
        return {**payload, "irodori": {**payload.get("irodori", {}), "ref_latent": str(latent)}}


# --- setup -----------------------------------------------------------------

def source_current(directory: Path) -> bool:
    stamp = directory / SOURCE_STAMP
    return stamp.exists() and stamp.read_text(encoding="utf-8").strip() == SOURCE_COMMIT


def fetch_zip(url: str = SOURCE_ZIP) -> bytes:
    logger.info("Irodori setup: downloading the server source")
    response = httpx.get(url, follow_redirects=True, timeout=120.0)
    response.raise_for_status()
    return response.content


def unpack_source(archive: bytes, directory: Path) -> None:
    """Extracts a GitHub source zip (one top folder) into `directory`, leaving anything already in `voices/` as it is."""
    directory.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        for info in zf.infolist():
            parts = Path(info.filename).parts[1:]  # drop the "<repo>-main/" prefix
            if not parts or info.is_dir():
                continue
            if any(p == ".." or ":" in p or p.startswith(("/", "\\")) for p in parts):
                raise ValueError(f"The download has a file outside its folder: {info.filename}")
            target = directory.joinpath(*parts)
            if parts[0] in KEEP and target.exists():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(info))


def _imports_work(python: Path) -> bool:
    check = subprocess.run(
        [str(python), "-c", "import irodori_openai_tts, torch"], capture_output=True, encoding="utf-8", errors="replace"
    )
    return check.returncode == 0


def install_irodori(fetch: Optional[Any] = None) -> Dict[str, Any]:
    directory, python = IrodoriTTSClient._SERVER_DIR, IrodoriTTSClient._SERVER_VENV_PYTHON
    needed = system_runtime.missing_runtime_message("The natural voice")
    if needed:
        return {"success": False, "error": needed}
    install_progress.begin(3)
    try:
        stale = not source_current(directory)
        if stale:
            install_progress.step("downloading the server source")
            unpack_source((fetch or fetch_zip)(), directory)
        if stale or not (python.exists() and _imports_work(python)):  # new source needs its own locked packages
            uv = find_uv()
            if not uv:
                raise RuntimeError("Setting up the natural voice needs uv (https://docs.astral.sh/uv/). Install it, then try again.")
            backend = pick_backend()
            _run(
                [uv, "sync", "--project", str(directory), "--python", PYTHON_VERSION, "--extra", backend],
                f"installing Irodori-TTS ({'GPU' if backend != 'cpu' else 'CPU'} build)",
            )
            if not _imports_work(python):
                raise RuntimeError(system_runtime.import_failure(python, "import irodori_openai_tts, torch", "Irodori-TTS"))
            (directory / SOURCE_STAMP).write_text(SOURCE_COMMIT, encoding="utf-8")
        _run(
            [str(python), "-c", f"from irodori_tts.checkpoint import download_hf_checkpoint as d; d({IRODORI_CHECKPOINT!r})"],
            "downloading the model",
        )
    except (RuntimeError, httpx.HTTPError, zipfile.BadZipFile, OSError) as exc:
        return {"success": False, "error": str(exc)}
    return {"success": True, "ready": True}
