"""`python main.py addon_check <folder>`: an author's check of an add-on folder (docs/addons/README.md).

It reads addon.json, imports the add-on's class WITHOUT the add-on being enabled (`loader.load(check_enabled=False)`:
this runs the author's own code, so it is only for a folder they chose), checks the class against its protocol, runs
the folder's own `tests/` and makes one real sample (a voice line, a one-second photo clip). Prints one JSON object."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any, Dict, List

TEST_TIMEOUT_SECONDS = 120
_Checks = List[Dict[str, Any]]


def _add(checks: _Checks, name: str, ok: bool, detail: str = "") -> bool:
    checks.append({"name": name, "ok": ok, "detail": detail})
    return ok


class _Progress:
    def show(self, text: str) -> None:
        pass


class _Context:
    def __init__(self, work_dir: Path, settings: dict):
        self.work_dir, self.settings, self.progress = work_dir, settings, _Progress()

    def cancelled(self) -> bool:
        return False


def check(folder: Path) -> Dict[str, Any]:
    from services.addons.loader import load
    from services.addons.manifest import ManifestError, read_manifest, settings_for

    checks: _Checks = []
    try:
        manifest = read_manifest(folder)
    except ManifestError as error:
        _add(checks, "manifest", False, str(error))
        return {"success": False, "checks": checks}
    _add(checks, "manifest", True, f"{manifest.id} {manifest.version} ({manifest.kind})")
    values = settings_for(manifest, None)
    if manifest.runs_code:
        _add_code(checks, manifest, values, load)
    if (folder / "tests").is_dir():
        _run_tests(checks, folder)
    return {"success": all(c["ok"] for c in checks), "checks": checks}


def _add_code(checks: _Checks, manifest, values: dict, load) -> bool:
    module = f"navivi_addon_{manifest.id}."
    try:
        cls = load(manifest, check_enabled=False)
    except Exception as error:
        return _add(checks, "load", False, str(error))
    finally:
        for name in [n for n in sys.modules if n.startswith(module)]:
            del sys.modules[name]  # the next run of the check reads the files again
    _add(checks, "load", True, f"{cls.__name__} imported")
    with tempfile.TemporaryDirectory(prefix="addon-check-") as temp:
        work = Path(temp)
        try:
            if manifest.kind == "voice":
                return _voice(checks, cls, work, values)
            if manifest.kind == "clip-effect":
                return _effect(checks, cls, work, values)
            if manifest.kind == "scene":
                return _scene(checks, cls)
        except Exception as error:  # the add-on's code: whatever it raises is a failed check, not a crash
            return _add(checks, "sample", False, f"{type(error).__name__}: {error}")
    return _add(checks, "protocol", True, f"no automatic check for kind {manifest.kind}")


def _voice(checks: _Checks, cls, work: Path, values: dict) -> bool:
    from services.addon_sdk import VoiceEngine

    engine = cls(output_dir=work, settings=values)
    if not _add(checks, "protocol", isinstance(engine, VoiceEngine),
                "VoiceEngine: generate_speech, stop_server, bypass_cache"):
        return False
    try:
        path = Path(asyncio.run(engine.generate_speech("Hello from Navivi.", "check.wav")))
        ok = path.is_file() and path.stat().st_size > 0
        detail = str(path.name)
        if ok:
            try:
                with wave.open(str(path)) as wav:
                    detail = f"{path.name}, {wav.getnframes() / wav.getframerate():.2f} s"
            except (wave.Error, EOFError):
                ok, detail = False, "the file is not a WAV"
        return _add(checks, "sample line", ok, detail if ok else detail or "no file was written")
    finally:
        engine.stop_server()


def _effect(checks: _Checks, cls, work: Path, values: dict) -> bool:
    from services.addon_sdk import ClipEffect

    effect = cls()
    if not _add(checks, "protocol", isinstance(effect, ClipEffect), "ClipEffect: render(photo, seconds, out, ctx)"):
        return False
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return _add(checks, "sample clip", True, "skipped: ffmpeg is not on PATH")
    photo = work / "photo.jpg"
    made = subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x480:d=1",
                           "-frames:v", "1", str(photo)], capture_output=True, encoding="utf-8", errors="replace")
    if made.returncode != 0:
        return _add(checks, "sample clip", False, f"the test photo could not be made: {made.stderr.strip()[-200:]}")
    out = work / "clip.mp4"
    (work / "w").mkdir()
    result = effect.render(photo, 1.0, out, _Context(work / "w", values))
    ok = bool(result) and Path(result).is_file() and Path(result).stat().st_size > 0
    return _add(checks, "sample clip", ok, "1 s clip written" if ok else "render returned no file")


def _scene(checks: _Checks, cls) -> bool:
    scene = cls()
    missing = [n for n in ("plan", "render") if not callable(getattr(scene, n, None))]
    return _add(checks, "protocol", not missing,
                "Scene: plan, render" if not missing else f"missing: {', '.join(missing)}")


def _run_tests(checks: _Checks, folder: Path) -> None:
    try:
        done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"], cwd=folder,
                              capture_output=True, encoding="utf-8", errors="replace", timeout=TEST_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        _add(checks, "tests", False, f"timed out after {TEST_TIMEOUT_SECONDS} s")
        return
    tail = "\n".join((done.stdout + done.stderr).strip().splitlines()[-15:])[-1500:]
    _add(checks, "tests", done.returncode == 0, tail)


def run(argv: List[str]) -> Dict[str, Any]:
    if not argv:
        return {"success": False, "checks": [], "error": "usage: python main.py addon_check <folder>"}
    folder = Path(argv[0])
    if not folder.is_dir():
        return {"success": False, "checks": [], "error": f"{folder}: not a folder"}
    try:
        return check(folder)
    except Exception as error:
        return {"success": False, "checks": [], "error": f"{type(error).__name__}: {error}"}
