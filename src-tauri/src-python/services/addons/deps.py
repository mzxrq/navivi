"""Installs what an add-on's manifest asks for (`python_deps`, `requires_browser`) into the pipeline's own Python.
The manifest check already limits each dependency to a plain requirement; this runs only after the user confirmed a code add-on."""

from __future__ import annotations

import subprocess
import sys

from services import install_progress, runtime_paths
from services.addons.manifest import Manifest, ManifestError


def _run(cmd: list[str], what: str) -> None:
    install_progress.step(what)
    done = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise ManifestError(f"{what} failed:\n{(done.stderr or done.stdout)[-600:]}")


def browser_installed() -> bool:
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            from pathlib import Path
            return Path(p.chromium.executable_path).exists()
    except Exception:  # no playwright, or no browser build: both mean "install it"
        return False


def install_requirements(manifest: Manifest) -> None:
    """Installs the add-on's packages, and the headless browser once when it needs one; a failure is a ManifestError."""
    if manifest.python_deps:
        uv = runtime_paths.uv_exe()
        if uv is None:
            raise ManifestError(f"{manifest.id}: uv was not found, so its packages cannot be installed")
        _run([uv, "pip", "install", "--python", sys.executable, *manifest.python_deps], "Installing the add-on's packages")
    if manifest.requires_browser and not browser_installed():
        # Every launch is headless, which uses the shell build (same as the first-run setup in runtime.rs).
        _run([sys.executable, "-m", "playwright", "install", "--only-shell", "chromium"], "Downloading the browser")
