# Notes: .agents/pymap/services/vdoprocessing/clips/__init__.md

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
    from services.addons import packaged
    from services.vdoprocessing.camera_pan import STILL_PRESET, is_addon

    if preset in (STILL_PRESET, *tuning.ATTRACTION_JUMP_CUT_PRESETS) or is_addon(preset):
        return False
    return packaged.installed("ltx" if preset in tuning.ATTRACTION_LTX_PRESETS else "wan") is None


def slowest(photos: list) -> str:
    """The slowest effect among a clip's (camera hint, on the processor) photos: what its making is timed as."""
    order = effects()  # tried, and as it happens listed, from the quickest to the slowest
    picked = [next(i for i, e in enumerate(order) if e.handles(Request("", "", 0, preset, wants_cpu=lambda cpu=cpu: cpu)))
              for preset, cpu in photos]
    return order[max(picked)].__name__.rpartition(".")[2]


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
