"""The ways one photo becomes an attraction clip, one module each (docs/ADDON_PLAN.md Phase 2.3).

An effect module has `handles(request) -> bool` and `render(request) -> Optional[str]` (the clip's path, None on
failure). `EFFECTS` is tried in order and the first that handles the request makes the clip; the last, Wan, handles
everything. A module may also have `key_bytes(preset) -> Optional[bytes]`: what its effect adds to the raw clip's cache
key for a preset it makes, or None. A kept clip is found again by that key, so the bytes must not change for an
existing effect: a changed key re-renders every project's clips on the GPU (`tests/test_clip_characterization.py`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional

from services import tuning
from services.vdoprocessing.camera_pan import normalize_camera_pan


@dataclass(frozen=True)
class Request:
    photo: str
    out: str
    seconds: float
    preset: Any  # the editor's camera hint as given ("pan-right", ["zoom-in"]); `normalized` is the key form
    place: Optional[str] = None
    # True when the project, or this photo's tick, wants the CPU 3D photo for every preset. Asked only by effects that
    # come after the still one, as the "None" preset never needed the project's settings.
    wants_cpu: Callable[[], bool] = lambda: False
    config_path: Any = None

    @property
    def normalized(self) -> str:
        return normalize_camera_pan(self.preset)


def effects() -> list:
    """The effects in the order they are tried. Imported here so importing the package costs nothing."""
    from services.vdoprocessing.clips import addon, jump_cut, ltx, parallax, shots, still, wan

    return [still, addon, parallax, jump_cut, ltx, shots, wan]


def package_missing(preset: str) -> bool:
    """Whether `preset` (normalized) is an AI move whose add-on is not installed and on. The photo then counts as
    CPU-only: same fallback and its own clip key, so installing the add-on later makes the AI clip."""
    from services.addons import packaged
    from services.vdoprocessing.camera_pan import STILL_PRESET, is_addon

    if preset in (STILL_PRESET, *tuning.ATTRACTION_JUMP_CUT_PRESETS) or is_addon(preset):
        return False
    return packaged.installed("ltx" if preset in tuning.ATTRACTION_LTX_PRESETS else "wan") is None


def render(request: Request) -> Optional[str]:
    for effect in effects():
        if effect.handles(request):
            return effect.render(request)
    raise AssertionError("the last effect handles every request")  # wan does


def key_bytes(preset: str) -> bytes:
    """What the clip key takes from the effect that makes `preset`, then from the generator setting."""
    from services.vdoprocessing.clips import addon, jump_cut, ltx

    for effect in (addon, jump_cut, ltx):
        part = effect.key_bytes(preset)
        if part is not None:
            return part
    if tuning.ATTRACTION_GENERATOR != "chain":
        return b"|" + tuning.ATTRACTION_GENERATOR.encode("utf-8")
    return b""
