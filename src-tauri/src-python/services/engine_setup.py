"""What the engine installers (voices, video AI) share: finding `uv`, running a setup step and picking the PyTorch build."""

import shutil
import subprocess
from typing import List, Optional

from services import install_progress, runtime_paths
from services.logger.logger import setup_logger

logger = setup_logger("EngineSetup")

TORCH_INDEX = "https://download.pytorch.org/whl/cpu"


def find_uv() -> Optional[str]:
    return runtime_paths.uv_exe()


def _run(cmd: List[str], what: str) -> None:
    logger.info("Setup: %s", what)
    install_progress.step(what)
    result = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(f"{what} failed:\n{(result.stderr or result.stdout)[-600:]}")


def pick_backend() -> str:
    """The PyTorch extra to install: CUDA 12.8 with an NVIDIA GPU, else CPU."""
    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            if subprocess.run([smi, "-L"], capture_output=True, timeout=15).returncode == 0:
                return "cu128"
        except (OSError, subprocess.SubprocessError):
            pass
    return "cpu"
