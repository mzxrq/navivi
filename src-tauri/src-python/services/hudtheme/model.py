"""Route data -> what the themed cards show. Pure functions, apart from reading the theme folders."""

from __future__ import annotations

import base64
import io
import json
import os
import re
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from PIL import Image, ImageOps

from services import addons, tuning
from services.addons.manifest import ManifestError, read_manifest
from services.hudtheme import styles
from services.logger.logger import setup_logger

logger = setup_logger(__name__)

MOUNTAIN_CLIMB_M = 300.0
_CLIMB_STEP_M = 3.0  # smaller rises are GPS jitter
_MIN_WALK_SHARE = 0.05  # a shorter walk with no numbered stop (pier to station) gets no segment of its own
_EVEN_SHARE = 0.5  # of the strip's width split evenly between segments, so a short one still fits its chip
_MIN_END_SHARE = 0.22  # a first or last segment with a chip: room between its name and the S or E beside it
_PIER_SHARE = 0.02  # of the route: a stop this close to a stretch counts as touching it

Stop = Tuple[float, str, str]  # (distance along the route, pin glyph, name)


class Segment(NamedTuple):
    mode: str
    start: float
    end: float
    glyphs: str  # the numbered stops on it, "1–3"
    place: str


def normalize_mode(mode: str) -> str:
    mode = str(mode or "walking").lower()
    return {"car": "driving"}.get(mode, mode)


def _theme_folders() -> Dict[str, Path]:
    """id -> folder of every "theme" add-on, the built-in ones (services/addons/builtin) first; a user add-on of the same
    id replaces the built-in one."""
    return {i: f for i, f in addons.data_folders("theme").items() if (f / "theme.json").is_file()}


def builtin_theme_folders() -> List[Path]:
    """The built-in themes' folders in id order, whether or not a user add-on replaces one: the render fingerprint hashes
    their files (layout.fingerprint)."""
    if not addons.BUILTIN_DIR.is_dir():
        return []
    found = []
    for folder in sorted(p for p in addons.BUILTIN_DIR.iterdir() if p.is_dir() and not p.name.startswith(".")):
        try:
            if read_manifest(folder).kind == "theme":
                found.append(folder)
        except ManifestError:
            continue
    return found


def theme_ids() -> List[str]:
    return sorted(_theme_folders())


def _hex(bgr: Sequence[int]) -> str:
    return "#%02X%02X%02X" % (bgr[2], bgr[1], bgr[0])


def wp_kind(wp: Dict) -> str:
    """A waypoint's kind for banners: "closed", "stopby" or "normal" (layout.STOP_KINDS)."""
    return "closed" if wp.get("inaccessible") else "stopby" if wp.get("isStopBy") else "normal"


def pin_color(theme: Dict, glyph) -> str:
    """The colour of the map pin showing this glyph: its number circle on a card wears the same."""
    glyph = str(glyph)
    kind = {"S": "start", "E": "end", "×": "closed"}.get(glyph, "stopby" if glyph[:1] in ("+", "・") else "stop")
    return theme["pins"][kind]


PHOTO_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")
_SCENE_SIZE = (110, 76)  # card px of the picture's canvas
_SCENE_SCALE = 6  # photo px per card px: the totals card is drawn at up to about 3x


def photo_scene(path: str) -> Optional[str]:
    """A photo as the card's picture: cropped from its middle to the canvas, carried inside the drawing."""
    try:
        with Image.open(path) as photo:
            fitted = ImageOps.fit(ImageOps.exif_transpose(photo).convert("RGB"),
                                  (_SCENE_SIZE[0] * _SCENE_SCALE, _SCENE_SIZE[1] * _SCENE_SCALE), Image.LANCZOS)
    except (OSError, ValueError) as error:
        logger.warning("Photo %s cannot be read (%s); leaving it out.", path, error)
        return None
    data = io.BytesIO()
    fitted.save(data, "JPEG", quality=90)
    return (f'<image href="data:image/jpeg;base64,{base64.b64encode(data.getvalue()).decode("ascii")}" '
            f'width="{_SCENE_SIZE[0]}" height="{_SCENE_SIZE[1]}" preserveAspectRatio="xMidYMid slice"/>')


def _named_scene(name: Optional[str]) -> Optional[str]:
    """The photo at `name`, or the picture `<name>.svg` from a scene folder (the user's, then ours), or None."""
    if not name:
        return None
    if name.lower().endswith(PHOTO_SUFFIXES):
        return photo_scene(name)
    path = styles.find("scene", name)
    try:
        if path is not None:
            return path.read_text(encoding="utf-8-sig")
    except (OSError, ValueError) as error:
        logger.warning("Picture %s cannot be read (%s); using the theme's own.", path, error)
        return None
    logger.warning("No picture '%s'; using the theme's own.", name)
    return None


def _scene_art(kind: str, scene: Optional[str]) -> Optional[str]:
    """The `kind` drawing that comes with the picture `scene`, or None: most pictures have none."""
    path = styles.find(kind, scene) if scene else None
    try:
        return path.read_text(encoding="utf-8-sig") if path else None
    except (OSError, ValueError) as error:
        logger.warning("%s cannot be read (%s); using the usual one.", path, error)
        return None


def _text_on(panel: str) -> str:
    """White on a dark banner panel, near-black on a light one: cards draw their words in this."""
    r, g, b = (int(panel[i:i + 2], 16) for i in (1, 3, 5))
    return "#FFFFFF" if 0.299 * r + 0.587 * g + 0.114 * b < 150 else "#1A1A1A"


def _on_panel(colors: Dict) -> Dict[str, str]:
    """What is drawn on the banner panel follows the panel, so a light or custom panel stays readable:
    edge is the words' color, line the icons' ink on their disc."""
    text = _text_on(colors["panel"])
    return {"edge": text, "line": colors["panel"]}


def _hexes(found) -> Dict[str, str]:
    """Only the "#rrggbb" entries: a palette comes from the project file, and a color lands in card CSS."""
    return {k: v for k, v in (found or {}).items()
            if isinstance(k, str) and isinstance(v, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", v)}


def _theme_font(folder: Path, name) -> str:
    """theme.json "font" as an absolute path: a .ttf / .otf inside the theme's folder, else ""."""
    if name is None:
        return ""
    if isinstance(name, str):
        path = (folder / name).resolve()
        if path.suffix.lower() in (".ttf", ".otf") and path.is_file() and path.is_relative_to(folder.resolve()):
            return str(path)
    logger.warning("theme.json in %s: font %r cannot be used; keeping the default.", folder, name)
    return ""


def load_theme(theme_id: str, dark: bool = False, scene: Optional[str] = None, palette: Optional[Dict] = None) -> Dict:
    """A theme's colors and artwork; `dark` lays its "dark" colors over them (the project's light/dark setting).
    `scene` names a picture to show instead of the theme's own, with its pattern and outro backdrop if it has them.
    `palette` ({"colors", "mode_colors"}: a custom theme, saved with the project) is laid over whatever results."""
    folder = _theme_folders().get(theme_id)
    if folder is None:
        raise FileNotFoundError(f"no theme '{theme_id}' (have {', '.join(theme_ids())})")
    data = json.loads((folder / "theme.json").read_text(encoding="utf-8"))
    layout = data.get("layout") or {}
    font = _theme_font(folder, data.get("font"))
    numbers = _theme_font(folder, data.get("number_font"))  # the figures of a theme's banners and counters
    if dark:
        night = data["dark"]
        data = {"colors": {**data["colors"], **night["colors"]}, "mode_colors": night["mode_colors"]}
    if isinstance(palette, dict):
        own = _hexes(palette.get("colors"))
        if "panel" in own and "gold" not in own:  # the small labels on a custom panel follow it
            own["gold"] = _text_on(own["panel"])
        data = {"colors": {**data["colors"], **own},
                "mode_colors": {**data["mode_colors"], **_hexes(palette.get("mode_colors"))}}
    # The map's own pins, whatever the theme; only a closed place's red is picked per theme, off its banner.
    pins = {"stop": _hex(tuning.DEFAULT_MARKER_COLOR), "stopby": _hex(tuning.STOPBY_PIN_COLOR),
            "start": _hex(tuning.START_PIN_COLOR), "end": _hex(tuning.END_PIN_COLOR),
            "closed": data["colors"]["closed"]}
    return {
        "id": f"{theme_id}-dark" if dark else theme_id, "dark": dark, **data["colors"], "text": _text_on(data["colors"]["panel"]), **_on_panel(data["colors"]),
        "mode_colors": data["mode_colors"], "pins": pins, "layout": layout, "font": font,
        "cards": str(folder / "cards") if (folder / "cards").is_dir() else "", "number_font": numbers,
        "scene": _named_scene(scene)
        or (folder / ("scene_dark.svg" if dark else "scene.svg")).read_text(encoding="utf-8"),
        "pattern": _scene_art("pattern", scene) or (folder / "pattern.svg").read_text(encoding="utf-8"),
        "backdrop": _scene_art("backdrop", scene) or "",
    }


def resolve_theme(setting: Optional[str], modes: Sequence[str], climb: float) -> Optional[str]:
    """settings.hud_theme -> a theme id, or None for the classic look (also for an unknown name)."""
    have = theme_ids()
    if setting != "auto":
        return setting if setting in have else None
    if any(normalize_mode(m) == "ferry" for m in modes):
        wanted = "sea"
    else:
        wanted = "mountain" if climb >= MOUNTAIN_CLIMB_M else "town"
    return wanted if wanted in have else "light"


def climb_m(elevations: Sequence[float]) -> float:
    total, low = 0.0, None
    for ele in elevations:
        if low is None or ele < low:
            low = ele
        elif ele - low >= _CLIMB_STEP_M:
            total += ele - low
            low = ele
    return total


def _is_numbered(glyph: str) -> bool:
    return str(glyph).isdigit()


def stopby_marks(counts: Sequence[int]) -> List[List[str]]:
    """How many stop-bys each leg has, in route order -> each leg's marks, "+1", "+2" … counted on through
    the whole route (a plus, so none reads as a numbered stop)."""
    out, last = [], 0
    for n in counts:
        out.append([f"+{i}" for i in range(last + 1, last + n + 1)])
        last += n
    return out


def is_dark(settings: Dict) -> bool:
    """The themed design is light unless the project picked dark (the classic look's own default is dark)."""
    return settings.get("theme") == "dark"


def notice_colors(theme: Dict) -> Optional[Tuple[Tuple[int, ...], Tuple[int, ...]]]:
    """(body, text) RGBA for the app's stop-by / closed banners (engine.hud.stopby_notice_colors); None in the light
    themes, which keep the app's white card."""
    if not theme["dark"]:
        return None
    body, text = (tuple(int(theme[k][i:i + 2], 16) for i in (1, 3, 5)) for k in ("paper", "ink"))
    return (*body, 245), (*text, 255)


def _place_name(names: Sequence[str]) -> str:
    """What the stops share ("友ヶ島"), else the first one's name."""
    if not names:
        return ""
    shared = os.path.commonprefix(list(names)).strip()
    return shared if len(names) > 1 and len(shared) >= 2 else names[0]


def rename(segments: Sequence[Segment], names: Dict) -> List[Segment]:
    """hud.json "names", stop numbers -> the name under them on the strip ("" for none); "1-3" means "1–3"."""
    found = {str(k).replace("-", "–"): v for k, v in names.items() if isinstance(v, str)}
    return [s._replace(place=found.get(s.glyphs, s.place)) for s in segments]


def route_segments(cum: Sequence[float], modes: Sequence[str], stops: Sequence[Stop]) -> List[Segment]:
    """The route as runs of one travel mode, each with its numbered stops. `cum` is the distance at each
    path point and `modes` that point's mode."""
    if not len(cum):
        return []
    total = float(cum[-1])
    runs: List[List] = []  # [mode, start, end]
    for d, mode in zip(cum, modes):
        mode = normalize_mode(mode)
        if runs and runs[-1][0] == mode:
            runs[-1][2] = float(d)
        else:
            runs.append([mode, runs[-1][2] if runs else 0.0, float(d)])
    inner = [s for s in stops if _is_numbered(s[1])]

    def on(run) -> List[Stop]:
        return [s for s in inner if run[1] < s[0] <= run[2]]

    merged: List[List] = []
    carry: Optional[float] = None  # a dropped first run: the next one starts where it did
    for run in runs:
        if len(runs) > 1 and run[0] == "walking" and not on(run) and run[2] - run[1] < total * _MIN_WALK_SHARE:
            if merged:
                merged[-1][2] = run[2]
            else:
                carry = run[1]
            continue
        if carry is not None:
            run[1], carry = carry, None
        if merged and merged[-1][0] == run[0]:
            merged[-1][2] = run[2]
        else:
            merged.append(run)

    # A stop where two runs meet (a pier) belongs to the one on foot, not the boat.
    owned: List[List[Stop]] = [[] for _ in merged]
    for stop in inner:
        # (A pier's own distance never falls exactly on the change of mode in real route data.)
        near = [i for i, r in enumerate(merged)
                if r[1] - total * _PIER_SHARE <= stop[0] <= r[2] + total * _PIER_SHARE]
        if not near:
            continue
        owned[next((i for i in near if merged[i][0] == "walking"), near[0])].append(stop)

    out = []
    for run, found in zip(merged, owned):
        glyphs = ""
        if found:  # lowest to highest: a return stop wears an earlier number again
            first, last = (pick((s[1] for s in found), key=int) for pick in (min, max))
            glyphs = first if first == last else f"{first}–{last}"
        out.append(Segment(run[0], run[1], run[2], glyphs, _place_name([s[2] for s in found])))
    return out


def strip_spans(segments: Sequence[Segment], x0: float, x1: float) -> List[Tuple[float, float]]:
    """Each segment's (left, right) on the progress strip."""
    n = len(segments)
    length = sum(s.end - s.start for s in segments) or 1.0
    shares = [_EVEN_SHARE / n + (1 - _EVEN_SHARE) * (s.end - s.start) / length for s in segments]
    short = [i for i in {0, n - 1} if n > 2 and segments[i].glyphs and shares[i] < _MIN_END_SHARE]
    if short:  # the others give up the room, each in proportion
        given = sum(_MIN_END_SHARE - shares[i] for i in short)
        rest = sum(v for i, v in enumerate(shares) if i not in short)
        shares = [_MIN_END_SHARE if i in short else v * (rest - given) / rest for i, v in enumerate(shares)]
    spans, x = [], float(x0)
    for i, share in enumerate(shares):
        right = float(x1) if i == n - 1 else x + (x1 - x0) * share
        spans.append((x, right))
        x = right
    return spans


def strip_x(segments: Sequence[Segment], spans: Sequence[Tuple[float, float]], dist: float) -> float:
    """Where `dist` along the route sits on the strip."""
    for s, (left, right) in zip(segments, spans):
        if dist <= s.end:
            u = min(1.0, max(0.0, (dist - s.start) / ((s.end - s.start) or 1.0)))
            return left + (right - left) * u
    return spans[-1][1]


def mode_cards(breakdown: Dict[str, float], durations: Dict[str, float]) -> List[Tuple[str, float, float]]:
    """(mode, km, seconds) per mode the route uses: walking first, the rest as the breakdown lists them."""
    found: Dict[str, List[float]] = {}
    for mode, km in (breakdown or {}).items():
        if km and km > 0:
            entry = found.setdefault(normalize_mode(mode), [0.0, 0.0])
            entry[0] += km
            entry[1] += (durations or {}).get(mode, 0.0)
    return sorted(((m, km, s) for m, (km, s) in found.items()), key=lambda c: c[0] != "walking")
