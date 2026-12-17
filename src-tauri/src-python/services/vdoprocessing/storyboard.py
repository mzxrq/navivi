# Notes: .agents/pymap/services/vdoprocessing/storyboard.md
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, Mapping, Optional, Tuple

from services import addons
from services.logger.logger import setup_logger

logger = setup_logger(__name__)

_DIR = Path(__file__).parent / "storyboards"
_BUILTIN_STYLES = Path(addons.__file__).parent / "builtin"
STYLE_NAMES = ("walk", "map", "course")  # the built-in ones; a "storyboard" add-on adds or replaces by its id


@dataclass(frozen=True)
class Storyboard:
    name: str
    passby_stopbys: bool
    passby_closed: bool
    cards_stay: bool
    big_stop_card: bool
    one_card_at_a_time: bool
    leg_cards: bool
    ending_zoom_after_summary: bool
    traced_route: bool
    course_brief_legs: bool
    arrival_slow_seconds: Optional[float]
    course_frame: bool
    script_intro_in_key: bool
    visit_all_stopbys: bool
    timings: Mapping[str, float]
    ending_pin_shape: str
    sub_course_slot: str
    cluster_zoom: bool
    cluster_min_stops: int
    # walk / map: true = a passed stop's card grows big, then shrinks; false = it pops up at its own size, name inside
    stop_card_spotlight: bool = True


def _read(path: Path) -> Storyboard:
    data: Dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    # Read-only: the loaded storyboard is cached and shared.
    return Storyboard(**{**data, "timings": MappingProxyType(data["timings"])})


@lru_cache(maxsize=None)
def _builtin(style: str) -> Storyboard:
    return _read(_BUILTIN_STYLES / style / "storyboard.json")


@lru_cache(maxsize=None)
def _from_addon(path: Path, mtime_ns: int, size: int) -> Optional[Storyboard]:
    try:
        return _read(path)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        logger.warning("Storyboard %s cannot be used (%s); using the built-in one.", path, error)
        return None


def _addon_file(style: str) -> Optional[Path]:
    folder = addons.data_folders("storyboard").get(style)
    if folder is None or folder.parent == addons.BUILTIN_DIR:  # a built-in is read once (_builtin), not stat-ed per card
        return None
    path = folder / "storyboard.json"
    return path if path and path.is_file() else None


def names() -> Tuple[str, ...]:
    """Every storyboard there is: the built-in styles, then the ids of "storyboard" add-ons."""
    return (*STYLE_NAMES, *(i for i in addons.data_folders("storyboard") if i not in STYLE_NAMES))


def of(style: Optional[str]) -> Storyboard:
    """A style's storyboard: its add-on's file if there is one that works, else the built-in; unknown is walk."""
    if style in names():
        path = _addon_file(style)
        if path is not None:
            stat = path.stat()
            found = _from_addon(path, stat.st_mtime_ns, stat.st_size)
            if found is not None:
                return found
        if style in STYLE_NAMES:
            return _builtin(style)
    return _builtin("walk")


def for_config(config: Dict[str, Any]) -> Storyboard:
    return of(config.get("overview_style"))


@dataclass(frozen=True)
class FinaleBoard:
    name: str
    pin_shape: str
    card_style: str
    shrink_without_voice: bool
    hud: str
    include_stopby_waypoint: bool
    include_closed_waypoint: bool


_FINALE_CHOICES = {"pin_shape": ("teardrop", "dot"), "card_style": ("pill", "popup"),
                   "shrink_without_voice": (True, False), "hud": ("overview", "summary"),
                   "include_stopby_waypoint": (True, False), "include_closed_waypoint": (True, False)}


def finale(settings: Optional[Dict[str, Any]] = None) -> FinaleBoard:
    """The finale's storyboard; a project setting finale_<key> with a known value wins over the file."""
    data: Dict[str, Any] = {"name": "finale", "pin_shape": "teardrop", "card_style": "pill",
                            "shrink_without_voice": True, "hud": "overview",
                            "include_stopby_waypoint": False, "include_closed_waypoint": False}
    data.update(json.loads((_DIR / "finale.json").read_text(encoding="utf-8")))
    for key, allowed in _FINALE_CHOICES.items():
        value = (settings or {}).get(f"finale_{key}")
        if type(value) is type(allowed[0]) and value in allowed:
            data[key] = value
    return FinaleBoard(**data)


@dataclass(frozen=True)
class OutroBoard:
    name: str
    include_stopby_waypoint: bool
    include_closed_waypoint: bool
    title_top: str = "location"
    title_center: str = "title"
    title_bottom: str = "subtitle"


@dataclass(frozen=True)
class LegBoard:
    name: str
    include_previous_route: bool
    include_previous_pin: bool
    include_previous_name: bool


def leg() -> LegBoard:
    data: Dict[str, Any] = {"name": "leg", "include_previous_route": True, "include_previous_pin": True,
                            "include_previous_name": True}
    found = json.loads((_DIR / "leg.json").read_text(encoding="utf-8"))
    data.update({k: v for k, v in found.items() if k in data and type(v) is type(data[k])})
    return LegBoard(**data)


def outro() -> OutroBoard:
    data: Dict[str, Any] = {"name": "outro", "include_stopby_waypoint": True, "include_closed_waypoint": True,
                            "title_top": "location", "title_center": "title", "title_bottom": "subtitle"}
    found = json.loads((_DIR / "outro.json").read_text(encoding="utf-8"))
    data.update({k: v for k, v in found.items() if k in data and type(v) is type(data[k])})
    return OutroBoard(**data)
