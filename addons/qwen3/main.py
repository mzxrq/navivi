"""The balanced voice (Qwen3-TTS 0.6B Base): its client and its setup. The server script beside this file runs in the
engine's own venv under bin/Qwen3-TTS (`qwen-tts` wants Python 3.12 and its own transformers). Setup needs `uv`; idempotent."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path
from typing import Any, ClassVar, Dict, Final, Optional

from services import install_progress, runtime_paths, system_runtime, tuning
from services.engine_setup import TORCH_INDEX, _run, find_uv, pick_backend
from services.gpu_cooldown import wait_for_gpu_cooldown
from services.logger.logger import setup_logger
from services.tts import phrase_cache
from services.tts.audio_processor import DEFAULT_OUTPUT_DIR
from services.tts.clients import VenvVoiceClient, qwen3_device, qwen3_language
from services.tts.ffmpeg_tools import apply_speed
from services.tts.tts_config import TTSConfig

logger = setup_logger("Qwen3")

PYTHON_VERSION = "3.12"
QWEN3_IMPORT = "import torch, qwen_tts, soundfile"
PACKAGES = ["qwen-tts", "soundfile"]
CUDA_TORCH_INDEX = "https://download.pytorch.org/whl/cu128"


class Qwen3TTSClient(VenvVoiceClient):
    """The middle engine: Qwen3-TTS 0.6B, clones a voice from a recording (the same library as Irodori) at about a third of Irodori's time."""

    _SERVER_DIR: Final[Path] = runtime_paths.engine_dir("Qwen3-TTS")
    _SERVER_VENV_PYTHON: Final[Path] = runtime_paths.venv_python(_SERVER_DIR)
    _ACTIVITY_FILE: Final[Path] = _SERVER_DIR / ".last_active"
    _PIDFILE: Final[Path] = _SERVER_DIR / ".server.pid"
    _READY_FILE: Final[Path] = _SERVER_DIR / ".ready"
    _PROCESS_MARKER: ClassVar[str] = "qwen3_server"
    _SERVER_NAME: ClassVar[str] = "Qwen3 TTS"
    _SERVER_SCRIPT: ClassVar[str] = "qwen3_server.py"
    _ENGINE: ClassVar[str] = "qwen3"
    _SERVER_PORT: ClassVar[int] = tuning.QWEN3_PORT
    _SETUP_HINT: ClassVar[str] = "The balanced voice (Qwen3-TTS) is not set up yet. Open Settings > Voice and press Set up balanced voice."
    _server_process: Optional[subprocess.Popen] = None

    def __init__(
        self,
        output_dir: Path = DEFAULT_OUTPUT_DIR,
        base_url: str = f"http://127.0.0.1:{tuning.QWEN3_PORT}/v1/audio/speech",
        config: Optional[TTSConfig] = None,
        settings: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(output_dir=output_dir, base_url=base_url, config=config or TTSConfig(engine="qwen3", model="qwen3", caption=None))

    def _reference(self) -> Path:
        from services.tts import voices

        path = voices.voice_file(self.config.voice)
        if path is None:
            raise FileNotFoundError(
                f"The balanced voice clones a recording, and voice '{self.config.voice}' has none. Choose a voice in Settings > Voice."
            )
        return path

    @classmethod
    def install(cls) -> Dict[str, Any]:
        return install_qwen3()

    @classmethod
    def server_script(cls) -> Path:
        return Path(__file__).with_name(cls._SERVER_SCRIPT)

    def _server_env(self) -> Dict[str, str]:
        env = {
            "QWEN3_DEVICE": qwen3_device(),
            "QWEN3_VRAM_FRACTION": str(tuning.QWEN3_VRAM_FRACTION),
            "QWEN3_MAX_ATTEMPTS": str(tuning.QWEN3_MAX_ATTEMPTS),
        }
        if tuning.QWEN3_CPU_THREADS:
            env["QWEN3_THREADS"] = str(tuning.QWEN3_CPU_THREADS)
        return env

    async def call_api(self, text: str) -> bytes:
        reference = self._reference()
        if tuning.QWEN3_SPELL_OUT_KANJI:
            from services.localization.japanese_words import spoken_kana

            text = spoken_kana(text)
        language = qwen3_language(text)
        # Japanese lines keep their old key (cached before the language was sent).
        key = phrase_cache.cache_key(
            {"engine": "qwen3", "input": text, "speed": self.config.speed, **({"language": language} if language != "Japanese" else {})},
            self._voice_sha256(),
        )
        cached = self._cached_line(key)
        if cached is not None:
            logger.info("TTS line served from the cache (%d characters).", len(text))
            return cached
        if qwen3_device() == "cuda":
            await asyncio.to_thread(wait_for_gpu_cooldown, "the next TTS line")
        audio = await self._post_starting_the_server(
            {"input": text, "ref_audio": str(reference), "language": language}
        )
        audio = await asyncio.to_thread(apply_speed, audio, self.config.speed)
        phrase_cache.put(key, audio)
        return audio


# --- setup -----------------------------------------------------------------


def _imports_work(python) -> bool:
    import subprocess

    check = subprocess.run([str(python), "-c", QWEN3_IMPORT], capture_output=True, encoding="utf-8", errors="replace")
    return check.returncode == 0


def _has_cuda_torch(python) -> bool:
    import subprocess

    check = subprocess.run([str(python), "-c", "import torch; print(torch.version.cuda or '')"], capture_output=True, encoding="utf-8", errors="replace")
    return check.returncode == 0 and bool(check.stdout.strip())


def install_qwen3() -> Dict[str, Any]:
    needed = system_runtime.missing_runtime_message("The balanced voice")
    if needed:
        return {"success": False, "error": needed}
    directory, python = Qwen3TTSClient._SERVER_DIR, Qwen3TTSClient._SERVER_VENV_PYTHON
    directory.mkdir(parents=True, exist_ok=True)
    gpu = pick_backend() == "cu128" and tuning.QWEN3_DEVICE != "cpu"
    install_progress.begin(4)
    try:
        if not (python.exists() and _imports_work(python)):
            uv = find_uv()
            if not uv:
                raise RuntimeError("Setting up the balanced voice needs uv (https://docs.astral.sh/uv/). Install it, then try again.")
            if not python.exists():
                _run([uv, "venv", "--python", PYTHON_VERSION, str(directory / ".venv")], "creating the environment")
            if gpu:
                _run([uv, "pip", "install", "--python", str(python), "--index-url", CUDA_TORCH_INDEX, "torch", "torchaudio"], "installing torch (GPU)")
            else:
                _run([uv, "pip", "install", "--python", str(python), "--index-url", TORCH_INDEX, "torch"], "installing torch (CPU)")
            _run([uv, "pip", "install", "--python", str(python), *PACKAGES], "installing Qwen3-TTS")
            if not _imports_work(python):
                raise RuntimeError(system_runtime.import_failure(python, QWEN3_IMPORT, "Qwen3-TTS"))
        if gpu and not _has_cuda_torch(python):  # an older CPU setup, or qwen-tts pulled the CPU-only PyPI torch
            uv = find_uv()
            if not uv:
                raise RuntimeError("Switching the balanced voice to the GPU needs uv (https://docs.astral.sh/uv/). Install it, then try again.")
            _run([uv, "pip", "install", "--python", str(python), "--reinstall-package", "torch", "--reinstall-package", "torchaudio", "--index-url", CUDA_TORCH_INDEX, "torch", "torchaudio"], "installing torch (GPU)")
            if not _imports_work(python):
                raise RuntimeError(system_runtime.import_failure(python, QWEN3_IMPORT, "Qwen3-TTS (GPU build)"))
        _run(
            [str(python), "-c", f"from huggingface_hub import snapshot_download as d; d({tuning.QWEN3_MODEL!r})"],
            "downloading the model (about 2.5 GB)",
        )
        Qwen3TTSClient._READY_FILE.write_text("ok", encoding="utf-8")
    except RuntimeError as exc:
        return {"success": False, "error": str(exc)}
    return {"success": True, "ready": True}
