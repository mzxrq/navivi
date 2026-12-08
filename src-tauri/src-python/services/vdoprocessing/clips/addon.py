"""A photo-effect add-on (kind "clip-effect"): the preset "addon:<id>" in a photo's camera move."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from services import addons
from services.logger.logger import setup_logger
from services.vdoprocessing.camera_pan import ADDON_PREFIX, is_addon

logger = setup_logger(__name__)


def handles(request) -> bool:
    return is_addon(request.normalized)


def _manifest(preset: str):
    found = addons.found().addons.get(preset[len(ADDON_PREFIX):])
    return found if found is not None and found.kind == "clip-effect" else None


class _Progress:
    def show(self, text: str) -> None:
        logger.info("%s", text)


class _Context:
    def __init__(self, work_dir: Path, settings: dict):
        self.work_dir, self.settings, self.progress = work_dir, settings, _Progress()

    def cancelled(self) -> bool:
        return False  # shortcut: a render cancel kills the process, so nothing to poll; wire a flag when an effect runs long


def render(request) -> Optional[str]:
    """None (and a log line) when the add-on is missing, not enabled, or fails: the stop then has no clip, not another effect,
    as a different move than the one picked would be the wrong video."""
    from services.addon_sdk import ClipEffect
    from services.addons.loader import load
    from services.addons.manifest import settings_for

    manifest = _manifest(request.normalized)
    if manifest is None:
        logger.error("Photo effect %s is not installed.", request.normalized)
        return None
    out = Path(request.out)
    work = out.parent / f".{manifest.id}-work"
    work.mkdir(parents=True, exist_ok=True)
    try:
        effect = load(manifest)()
        if not isinstance(effect, ClipEffect):
            raise TypeError("it has no render method")
        # shortcut: settings are the manifest's defaults; per-project values come when an effect needs them
        made = effect.render(Path(request.photo), float(request.seconds), out, _Context(work, settings_for(manifest, None)))
    except Exception as error:  # someone else's code: it fails alone
        logger.error("Photo effect %s failed: %s: %s", manifest.id, type(error).__name__, error)
        return None
    finally:
        for left in work.glob("*"):
            left.unlink(missing_ok=True)
        try:
            work.rmdir()
        except OSError:
            pass
    return str(made) if made and Path(made).is_file() else None


def key_bytes(preset: str) -> Optional[bytes]:
    if not is_addon(preset):
        return None
    manifest = _manifest(preset)
    # A missing add-on keys on its id alone; its clip is never made, so nothing stale is kept either way.
    return f"|{manifest.id}@{manifest.render_version}".encode("utf-8") if manifest else b"|missing"
