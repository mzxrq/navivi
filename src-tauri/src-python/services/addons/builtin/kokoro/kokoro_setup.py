# Notes: .agents/pymap/services/addons/builtin/kokoro/kokoro_setup.md

import hashlib
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from typing import Any, Dict

from services import install_progress, system_runtime, tuning
from services.engine_setup import TORCH_INDEX, _run, find_uv
from services.logger.logger import setup_logger
from services.tts.ttsengine import KokoroTTSClient

logger = setup_logger("KokoroSetup")

PYTHON_VERSION = "3.10"
PACKAGES = [
    "kokoro", "transformers<5", "huggingface_hub<1", "numpy<2",
    "jaconv", "mojimoji", "fugashi", "unidic-lite", "pyopenjtalk-prebuilt", "soundfile",
]
MODEL_FILES = ["config.json", "kokoro-v1_0.pth"]
ENGLISH_DATA_URL = "https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
ENGLISH_DATA_SHA256 = "1932429db727d4bff3deed6b34cfc05df17794f4a52eeb26cf8928f7c1a0fb85"


def _imports_work(python: Path) -> bool:
    check = subprocess.run(
        [str(python), "-c", "import torch, kokoro, pyopenjtalk, soundfile"], capture_output=True, encoding="utf-8", errors="replace"
    )
    return check.returncode == 0


def _english_data_installed(python: Path) -> bool:
    check = subprocess.run(
        [str(python), "-c", "import spacy, sys; sys.exit(0 if spacy.util.is_package('en_core_web_sm') else 1)"], capture_output=True, encoding="utf-8", errors="replace"
    )
    return check.returncode == 0


def _download_english_data(folder: Path) -> Path:
    install_progress.step("downloading the English language data")
    target = folder / ENGLISH_DATA_URL.rsplit("/", 1)[-1]
    try:
        with urllib.request.urlopen(ENGLISH_DATA_URL, timeout=120) as response:
            data = response.read()
    except OSError as exc:
        raise RuntimeError(f"downloading the English language data failed: {exc}") from exc
    if hashlib.sha256(data).hexdigest() != ENGLISH_DATA_SHA256:
        raise RuntimeError("The English language data did not match its checksum and was not installed.")
    target.write_bytes(data)
    return target


def _install_english_data(python: Path, uv: str) -> None:
    if _english_data_installed(python):
        return
    with tempfile.TemporaryDirectory() as tmp:
        wheel = _download_english_data(Path(tmp))
        _run([uv, "pip", "install", "--no-deps", "--python", str(python), str(wheel)], "installing the English language data")
    if not _english_data_installed(python):
        raise RuntimeError("The English language data was installed but cannot be loaded.")


def install_kokoro() -> Dict[str, Any]:
    needed = system_runtime.missing_runtime_message("The fast voice")
    if needed:
        return {"success": False, "error": needed}
    directory, python = KokoroTTSClient._SERVER_DIR, KokoroTTSClient._SERVER_VENV_PYTHON
    directory.mkdir(parents=True, exist_ok=True)
    install_progress.begin(6)
    try:
        if not (python.exists() and _imports_work(python)):
            uv = find_uv()
            if not uv:
                raise RuntimeError("Setting up the fast voice needs uv (https://docs.astral.sh/uv/). Install it, then try again.")
            if not python.exists():
                _run([uv, "venv", "--python", PYTHON_VERSION, str(directory / ".venv")], "creating the environment")
            _run([uv, "pip", "install", "--python", str(python), "--index-url", TORCH_INDEX, "torch", "numpy<2"], "installing torch (CPU)")
            _run([uv, "pip", "install", "--python", str(python), *PACKAGES], "installing Kokoro and the Japanese text tools")
            if not _imports_work(python):
                raise RuntimeError(system_runtime.import_failure(python, "import torch, kokoro, pyopenjtalk, soundfile", "Kokoro"))
        files = MODEL_FILES + [f"voices/{name}.pt" for name in tuning.KOKORO_VOICES]
        _run(
            [str(python), "-c",
             "from huggingface_hub import hf_hub_download as d\n"
             f"for f in {files!r}: d('hexgrad/Kokoro-82M', f)"],
            "downloading the model and the voices",
        )
        KokoroTTSClient._READY_FILE.write_text("ok", encoding="utf-8")
        uv = find_uv()
        if not uv:
            raise RuntimeError("Adding the English voices needs uv (https://docs.astral.sh/uv/). Install it, then try again.")
        _install_english_data(python, uv)
        KokoroTTSClient._ENGLISH_READY_FILE.write_text("ok", encoding="utf-8")
    except RuntimeError as exc:
        return {"success": False, "error": str(exc)}
    return {"success": True, "ready": True}
