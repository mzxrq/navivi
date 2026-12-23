# Notes: .agents/pymap/services/vdoprocessing/videopipeline/render_look.md

from typing import Optional

from services import tuning
from services.hudtheme import model
from services.vdoprocessing.route_inputs import is_stopby_label
from services.vdoprocessing.storyboard import of as storyboard_of

from .helpers import logger


def _project_color(
    settings: dict, key: str, default_bgr: tuple
) -> tuple:
    raw = settings.get(key)
    if raw is None:
        kind = next((k for k, name in model.PIN_SETTINGS.items() if name == key), None)
        pin = model.theme_pins((settings.get("hud") or {}).get("theme")).get(kind) if kind else None
        return tuple(int(pin[i:i + 2], 16) for i in (5, 3, 1)) if pin else tuple(default_bgr)
    try:
        r, g, b = (int(v) for v in list(raw)[:3])
    except (TypeError, ValueError):
        logger.warning(
            "Step 4: settings.%s is not an [r, g, b] triple (%r) — using the default.",
            key, raw,
        )
        return tuple(default_bgr)
    return (b, g, r)


_ARRIVED_COLOR_DARKEN = 0.78


def overview_pin_glyphs(waypoints: list) -> dict:
    from services.vdoprocessing.route_inputs import returns_to, stopby_labels

    glyphs = {}
    order = 0
    last = len(waypoints) - 1
    stopbys = stopby_labels(waypoints)
    for pos, wp in enumerate(waypoints):
        # A waypoint skipped in video export is drawn like a stop-by too.
        if pos in stopbys or wp.get("isStopBy") or (wp.get("skipAssetGeneration") and 0 < pos < last):
            glyphs[pos] = stopbys.get(pos, "・")
            continue
        if pos == 0:
            glyphs[pos] = "S"
            continue
        back = returns_to(waypoints, pos)
        if back is not None:  # back at an earlier stop: its number again, not a new one
            glyphs[pos] = glyphs[back]
            continue
        order += 1
        glyphs[pos] = "E" if pos == last and order != 1 else str(order)
    return glyphs


def _returns_to(waypoints: list, pos: int) -> Optional[dict]:
    """The earlier stop a return stop ("Add return stop": a copy at the same spot) comes back to, else None."""
    from services.vdoprocessing.route_inputs import returns_to

    back = returns_to(waypoints, pos)
    return waypoints[back] if back is not None else None


def _is_return_stop(waypoints: list, pos: int) -> bool:
    return _returns_to(waypoints, pos) is not None


def _leg_pin(glyph, settings: dict, arrived: bool, image: Optional[str] = None) -> Optional[dict]:
    if not glyph:
        return None
    if glyph == "S":
        color = _project_color(settings, "start_pin_color", tuning.START_PIN_COLOR)
    elif glyph == "E":
        color = _project_color(settings, "end_pin_color", tuning.END_PIN_COLOR)
    elif is_stopby_label(glyph):
        color = _project_color(settings, "stopby_pin_color", tuning.STOPBY_PIN_COLOR)
    else:
        marker = _project_color(settings, "marker_color", (235, 150, 60))
        color = _arrived_marker_color(settings, marker) if arrived else marker
    pin = {"glyph": glyph, "color": tuple(int(c) for c in color)}
    if image and not is_stopby_label(glyph):  # a stop-by keeps the teardrop
        pin["image"] = image
    return pin


def _arrived_marker_color(settings: dict, marker_bgr: tuple) -> tuple:
    if settings.get("arrived_marker_color") is not None:
        return _project_color(
            settings, "arrived_marker_color", tuning.DEFAULT_ARRIVED_MARKER_COLOR
        )
    if settings.get("marker_color") is not None:
        return tuple(max(0, min(255, int(c * _ARRIVED_COLOR_DARKEN))) for c in marker_bgr)
    return tuple(tuning.DEFAULT_ARRIVED_MARKER_COLOR)


def _project_rgb(settings: dict, key: str) -> Optional[list]:
    """A project colour setting as an RGB list (pydeck's order), or None."""
    value = settings.get(key)
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return [int(c) for c in value[:3]]
    return None


_LINE_COLOR_MODES = ("walking", "driving", "car", "ferry")


def _mode_line_color_overrides(settings: dict) -> dict:
    overrides = {}
    if settings.get("line_color") is not None:
        for mode in _LINE_COLOR_MODES:
            overrides[mode] = _project_color(settings, "line_color", tuning.MODE_LINE_COLORS[mode])
    per_mode = settings.get("mode_line_colors") or {}
    if isinstance(per_mode, dict):
        for mode, value in per_mode.items():
            key = str(mode).strip().lower()
            key = tuning.MODE_ALIASES.get(key, key)
            overrides[key] = _project_color(
                {key: value}, key, tuning.MODE_LINE_COLORS.get(key, (110, 110, 110))
            )
    return overrides


_LOOK_OPTION_DEFAULTS = (
    ("show_compass", True),
    ("waypoint_map_border", True),
    ("waypoint_intro_freeze", 2.0),
    ("show_leg_wide_intro", False),
    ("res_follow_pitch", 0.0),
    ("street_photos_at_turns", tuning.STREET_PHOTOS_AT_TURNS),
    ("overview_max_leg_seconds", None),  # None here: look_options takes the style's storyboard timing
    ("overview_intro_card_scale", 1.3),
    ("overview_intro_clean_hold_seconds", None),
    ("overview_title", None),
    # overview_script.py reads the same key off the raw settings (default on): both now agree.
    ("enable_ending_highlight", True),
    ("overview_recap_hold_seconds", tuning.OVERVIEW_RECAP_HOLD_SECONDS),
)


def look_options(settings: dict) -> dict:
    timings = storyboard_of(settings.get("overview_style")).timings
    defaults = {
        **dict(_LOOK_OPTION_DEFAULTS),
        "overview_max_leg_seconds": timings["max_leg_seconds"],
        "overview_intro_clean_hold_seconds": timings["intro_clean_hold_seconds"],
    }
    options = {key: settings.get(key, default) for key, default in defaults.items()}
    if settings.get("stopby_photo_width"):  # only when set, so other projects keep their fingerprints
        options["stopby_photo_width"] = settings["stopby_photo_width"]
    if settings.get("overview_card_caption"):
        options["overview_card_caption"] = settings["overview_card_caption"]
    return options
