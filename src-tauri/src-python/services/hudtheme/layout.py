"""Where each themed card goes, and in which style: built-in defaults, then the theme's "layout", then the
project's HUD data: settings.hud in job_config.json (older projects: a hud.json beside it; see docs/themed-card-styles.md).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Dict, NamedTuple, Optional, Tuple

from services import addons, paint, shapes
from services.hudtheme import components, model, styles
from services.logger.logger import setup_logger

logger = setup_logger(__name__)

FILE_NAME = "hud.json"
# Bump when the themed look changes, so themed projects render again.
RENDER_VERSION = 24  # 24: the place ahead's photo on what is left; 23: no picture on what is left; 22: course travel-mode figures top right; 21: bigger loop / one-way badge; 20: bigger totals figures; 19: bigger totals labels; 18: bigger bottom cards, walk / ferry at the bottom left; 17: white border on the title card, a photo as the picture; 16: course overview banners bigger, totals bottom right, no strip; 15: leg cards, no leg rail
MIN_SCALE, MAX_SCALE = 0.5, 2.0
MAX_DECOR = 100_000  # characters; it is saved inside the project's settings
_NOTICE_EDGE = (18 * 568 / 1080, 28 * 568 / 1080)  # where the app itself puts its banners
BOTH_AXES = [f"{v}-{h}" for v in ("top", "middle", "bottom") for h in ("left", "center", "right")]


class Entry(NamedTuple):
    anchor: str
    x: float  # artboard px from the anchored edge (from the middle for center / middle)
    y: float
    show: bool = True
    scale: float = 1.0
    style: str = styles.DEFAULT
    w: Optional[float] = None  # a card's own size in artboard px; None = what the card draws at (user-made banners)
    h: Optional[float] = None
    anim: str = "none"  # how it comes in
    items: tuple = ()  # what a user-made banner holds (see _items)
    on: str = "legs"  # where a user-made banner shows: "legs" (the walking legs), "stops" (the attraction clips) or "both"
    kinds: tuple = ()  # the kinds of stop it shows for (STOP_KINDS); empty = every kind
    shape: Optional[dict] = None  # a user-made banner's outline (services/shapes.py); None = rectangle
    paint: Optional[dict] = None  # a user-made banner's own fill, outline and shadow (services/paint.py)
    decor: Optional[str] = None  # a user's HTML drawn behind a banner's items (docs/themed-card-styles.md)


# Frame heights of the artboards the x / y numbers are in.
OVERVIEW_HEIGHT = 568
LEG_HEIGHT = 600
DEFAULTS: Dict[str, Entry] = {
    # the course overview
    # Bigger so the figures and labels read on a phone; the modes bar sits under the (taller) totals card.
    "title": Entry("top-left", 16, 14, scale=1.4),
    "totals": Entry("bottom-right", 16, 14, scale=1.45),
    "modes": Entry("bottom-left", 16, 14, scale=1.45),  # walk / ferry, one to a row
    "strip": Entry("top-left", 16, 124, show=False),  # the progress strip: its labels were too small for a phone
    "notices": Entry("bottom-left", *_NOTICE_EDGE),
    # the walking legs
    "next": Entry("top-left", 16, 14, scale=1.15),
    "leg_banner": Entry("bottom-right", 16, 14, scale=1.55),  # this leg's own figures
    "compass": Entry("top-right", 16, 122),
    "leg_rail": Entry("bottom-left", 16, 14, show=False),
    "remaining": Entry("top-right", 16, 14, scale=1.25),  # what is left of the whole route, with the picture
    # the attraction clips (on the walking legs' artboard)
    "place": Entry("top-left", 16, 14, scale=1.35),
}
CUSTOM_PREFIX = "custom"  # a user-made banner is any layout key starting with this
CUSTOM_BASE = Entry("top-left", 16, 14)
ANIMS = ("none", "fade", "slide")
STOP_KINDS = ("normal", "stopby", "closed")  # model.wp_kind
BANNER_ON = ("legs", "stops", "both", "overview", "ending", "all")
ITEM_TYPES = ("text", "stop_number", "mode_icon", "counter", "picture")
# A counter is a number that rolls over the clip: `source` is what it shows.
COUNTER_SOURCES = ("distance_walked", "distance_left", "time_left", "elevation", "stop_count",
                   "route_distance_left", "route_time_left",  # this leg and every later one
                   "leg_distance", "leg_time", "next_stop", "prev_stop", "time_elapsed", "progress", "heading", "heading_degrees",
                   "elevation_points")
# A text item may show a stop's own words instead of typed ones: `source` is which (cards.waypoint_texts); "mode_name" is
# the travel mode as a tag in its color (cards.custom_card).
TEXT_SOURCES = ("place_name", "recent_place", "route_script", "attraction_script", "description", "photo_credit", "mode_name")
_FIXED = {"notices": ("scale", "style")}  # the app draws its banners itself


def _kinds(value) -> Optional[tuple]:
    """`value` as a tuple of stop kinds, or None when it is not a list of them."""
    if value is None:
        return ()
    if isinstance(value, (list, tuple)) and all(k in STOP_KINDS for k in value):
        return tuple(dict.fromkeys(value))
    return None


def _number_in(value, low: float, high: float) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high


# An item's own look; src/features/page/pageModel.ts refuses the same values.
_STYLE = {
    "size": lambda v: _number_in(v, 0.5, 2),
    "weight": lambda v: _number_in(v, 700, 900) and v in (700, 900),
    "color": lambda v: isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) is not None,
    "fill": lambda v: paint.fill_problem(v) is None,
    "shape": lambda v: shapes.problem(v) is None,
}


def _style(name: str, value) -> dict:
    """The usable keys of an item's "style"; a bad one is dropped alone, with a warning."""
    if not isinstance(value, dict):
        logger.warning("%s: '%s' has an item style that is not an object; ignored.", FILE_NAME, name)
        return {}
    kept = {k: v for k, v in value.items() if k in _STYLE and _STYLE[k](v)}
    for key in value.keys() - kept.keys():
        logger.warning("%s: '%s' item style '%s' cannot be %r; ignored.", FILE_NAME, name, key, value[key])
    return kept


def _items(name: str, value) -> Optional[tuple]:
    """A banner's items, each {type, x, y, w, h} (fractions of the banner; counters also need a source), or None when
    `value` is not a list. A bad item is dropped with a warning, the rest stay."""
    if not isinstance(value, list):
        return None
    kept = []
    for item in value:
        ok = isinstance(item, dict) and (item.get("type") in ITEM_TYPES or components.is_component(item.get("type"))) and all(
            isinstance(item.get(k), (int, float)) and not isinstance(item.get(k), bool) and math.isfinite(item[k])
            for k in ("x", "y", "w", "h")) and item["w"] > 0 and item["h"] > 0
        if ok and item["type"] == "counter" and item.get("source") not in COUNTER_SOURCES:
            ok = False
        if ok and item["type"] == "text" and item.get("source") not in (None, *TEXT_SOURCES):
            ok = False
        if ok and item["type"] == "stop_number" and item.get("which") not in (None, "next", "prev"):
            ok = False
        if ok and _kinds(item.get("kinds")) is None:
            ok = False
        if ok and not isinstance(item.get("settings", {}), dict):
            ok = False
        if ok:
            found = dict(item)
            if "style" in found:
                style = _style(name, found.pop("style"))
                if style:
                    found["style"] = style
            kept.append(found)
        else:
            logger.warning("%s: '%s' has a bad item %r; dropped.", FILE_NAME, name, item)
    return tuple(kept)


def _field(name: str, key: str, value):
    """`value` checked for entry `name`'s field `key`, or None (with a warning) when it cannot be used."""
    if key not in Entry._fields or key in _FIXED.get(name, ()):
        logger.warning("%s: '%s' has no setting '%s'; ignored.", FILE_NAME, name, key)
        return None
    if key == "show" and isinstance(value, bool):
        return value
    if key == "anchor" and value in BOTH_AXES:
        return value
    if key == "style" and isinstance(value, str):
        return value
    if key == "anim" and value in ANIMS:
        return value
    if key == "on" and value in BANNER_ON:
        return value
    if key == "kinds" and _kinds(value) is not None:
        return _kinds(value)
    if key == "shape" and shapes.problem(value) is None:
        return value
    if key == "decor" and isinstance(value, str) and len(value) <= MAX_DECOR:
        return value
    if key == "paint" and paint.problem(value) is None:
        return value
    if key == "items":
        found = _items(name, value)
        if found is not None:
            return found
    if key in ("w", "h") and isinstance(value, (int, float)) and not isinstance(value, bool) \
            and math.isfinite(value) and value > 0:
        return float(value)
    if key in ("x", "y", "scale") and isinstance(value, (int, float)) and not isinstance(value, bool) \
            and math.isfinite(value):
        return min(MAX_SCALE, max(MIN_SCALE, float(value))) if key == "scale" else float(value)
    logger.warning("%s: '%s.%s' cannot be %r; using the default.", FILE_NAME, name, key, value)
    return None


def merge(*layouts) -> Dict[str, Entry]:
    """DEFAULTS with each of `layouts` ({card: {field: value}}) laid over them in turn."""
    out = dict(DEFAULTS)
    for layout in layouts:
        if not layout:
            continue
        if not isinstance(layout, dict):
            logger.warning("%s: \"layout\" must be an object; ignored.", FILE_NAME)
            continue
        for name, fields in layout.items():
            if name.startswith(CUSTOM_PREFIX) and name not in out and isinstance(fields, dict):
                out[name] = CUSTOM_BASE  # a user-made banner starts from the base and takes the fields below
            if name not in out or not isinstance(fields, dict):
                logger.warning("%s: unknown card or bad value '%s'; ignored.", FILE_NAME, name)
                continue
            checked = {key: _field(name, key, value) for key, value in fields.items()}
            out[name] = out[name]._replace(**{k: v for k, v in checked.items() if v is not None})
    return out


def custom_for(entries: Dict[str, Entry], where: str, kind: Optional[str] = None) -> Tuple[str, ...]:
    """The user-made banners shown on "legs", "stops", "overview" or "ending", in layout order. "both" is legs and
    stops; "all" is every one. `kind` (a stop's kind, model.wp_kind) drops those set for other kinds; None keeps all."""
    both = where in ("legs", "stops")
    return tuple(n for n, e in entries.items() if n.startswith(CUSTOM_PREFIX)
                 and (e.on in (where, "all") or e.on == "both" and both)
                 and (kind is None or not e.kinds or kind in e.kinds))


def place(entry: Entry, size: Tuple[float, float], frame: Tuple[float, float], unit: float) -> Tuple[float, float]:
    """Top-left corner, in video px, of a card `size` video px big on a `frame` that has `unit` video px per
    artboard px. Never off the frame."""
    vertical, horizontal = entry.anchor.split("-")
    dx, dy, (w, h), (width, height) = entry.x * unit, entry.y * unit, size, frame
    x = dx if horizontal == "left" else width - w - dx if horizontal == "right" else (width - w) / 2 + dx
    y = dy if vertical == "top" else height - h - dy if vertical == "bottom" else (height - h) / 2 + dy
    return max(0.0, min(x, width - w)), max(0.0, min(y, height - h))


def _stored(project_dir) -> Tuple[Optional[Dict], Optional[Path]]:
    """The project's HUD data and the old hud.json it came from (None when it came from the project's settings).
    job_config.json `settings.hud` wins; a project that has only a hud.json (made by an older version) still reads it."""
    try:
        settings = json.loads((Path(project_dir) / "job_config.json").read_text(encoding="utf-8-sig")).get("settings")
    except (OSError, ValueError, AttributeError):
        settings = None
    if isinstance(settings, dict) and isinstance(settings.get("hud"), dict):
        return settings["hud"], None
    path = Path(project_dir) / FILE_NAME
    if not path.is_file():
        return None, None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig")), path
    except (OSError, ValueError) as error:
        logger.warning("%s cannot be read (%s); using the classic look.", path, error)
        return None, None


def read(project_dir) -> Optional[Dict]:
    """The project's HUD data (settings.hud, else an old hud.json) as {"theme", "layout"}, plus "scene" (a picture) and
    "names" (the strip's labels) when set; None (the classic look) when there is none, or it names no theme."""
    data, path = _stored(project_dir)
    path = path or "settings.hud"
    if data is None:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("theme"), str) or data["theme"] == "classic":
        if not isinstance(data, dict) or data.get("theme") != "classic":
            logger.warning("%s names no theme; using the classic look.", path)
        return None
    if data["theme"] != "auto" and data["theme"] not in model.theme_ids():
        logger.warning("%s: no theme '%s' (have %s); using the classic look.", path, data["theme"],
                       ", ".join(model.theme_ids()))
        return None
    scene, names = data.get("scene"), data.get("names")
    if isinstance(scene, str) and scene.lower().endswith(model.PHOTO_SUFFIXES):
        # a photo: a full path, or a file in the project folder, or in Styles/scene
        found = next((p for p in (Path(project_dir) / scene, styles.user_dir() / "scene" / scene) if p.is_file()), None)
        scene = str(found) if found else scene
    return {"theme": data["theme"], "layout": data.get("layout") or {},
            **({"scene": scene} if isinstance(scene, str) else {}),
            **({"names": names} if isinstance(names, dict) else {}),
            **({"palette": data["palette"]} if isinstance(data.get("palette"), dict) else {})}


def fingerprint(project_dir) -> Optional[str]:
    """Changes whenever a themed video would look different: hud.json, any style or theme file. None when the
    project is not themed."""
    found = read(project_dir)
    if found is None:
        return None
    digest = hashlib.sha256(str(RENDER_VERSION).encode())
    data, old_file = _stored(project_dir)
    files = [old_file] if old_file else []  # an old hud.json hashes as it always did
    if not old_file:
        digest.update(json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    if str(found.get("scene", "")).lower().endswith(model.PHOTO_SUFFIXES):
        files.append(Path(found["scene"]))  # swapping the photo's contents changes the look too
    # The built-in card designs and themes are hashed in the order they always were, without their addon.json, so a
    # fingerprint made before they became add-on folders is the same one (tests/test_hud_fingerprint.py).
    built_in = model.builtin_theme_folders()
    add_ons = (*styles.addon_folders(), *(f for f in addons.data_folders("theme").values() if f not in built_in),
                *addons.data_folders("component").values())  # incl. addon.json
    for folder in (styles.BUILTIN_DIR, styles.user_dir(), *built_in, *add_ons):
        files += sorted(p for p in folder.rglob("*") if p.suffix in (".html", ".svg", ".css", ".json")
                        and p.parent.name != "outro"  # the outro is remade every render; its look is not a leg's
                        and not ((folder in built_in or folder == styles.BUILTIN_DIR) and p.name == "addon.json"))
    for path in files:
        try:
            digest.update(path.name.encode("utf-8") + path.read_bytes())
        except OSError:
            continue
    return digest.hexdigest()[:16]


def project_hud(project_dir, settings: Dict, title: str, subtitle: str = "") -> Optional[Dict]:
    """What the renderers need for a themed project, or None."""
    found = read(project_dir)
    if found is None:
        return None
    return {**found, "title": title, "subtitle": subtitle, "dark": model.is_dark(settings or {}),
            "fingerprint": fingerprint(project_dir)}
