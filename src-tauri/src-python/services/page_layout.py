"""Page layout: the sections (background layer) on the 16:9 frame, in fractions of the frame (0-1).

HUD banners are not here: they live in hudtheme/layout.py (`hud.json`). No sections = today's video, full-frame clips
one after another.
"""
import copy

from services import paint, shapes

SECTION_KINDS = ("pic", "leg_video")
FITS = ("cover", "contain")
SECTION_PAGES = ("leg", "stop")  # the pages that can hold sections; overview and ending take banners only
MIN_SIZE = 0.02
MAX_ZOOM = 4
_EPS = 1e-9

SIDE_BY_SIDE = {
    "sections": [
        {"id": "pic", "kind": "pic", "x": 0.0, "y": 0.0, "w": 0.5, "h": 1.0, "z": 0, "fit": "cover"},
        {"id": "leg", "kind": "leg_video", "x": 0.5, "y": 0.0, "w": 0.5, "h": 1.0, "z": 0, "fit": "cover"},
    ],
}


def default_layout():
    return {"sections": []}


def side_by_side():
    return copy.deepcopy(SIDE_BY_SIDE)


def _crop_ok(crop):
    """{x, y: where the kept window sits, 0-1; zoom: 1-MAX_ZOOM}."""
    return isinstance(crop, dict) and all(
        not isinstance(crop.get(k), bool) and isinstance(crop.get(k), (int, float)) and low <= crop[k] <= high
        for k, low, high in (("x", 0, 1), ("y", 0, 1), ("zoom", 1, MAX_ZOOM)))


def _validate_sections(sections):
    if not isinstance(sections, list):
        raise ValueError("sections must be a list")
    ids = []
    for s in sections:
        if not isinstance(s, dict) or not isinstance(s.get("id"), str) or not s["id"]:
            raise ValueError("sections: every entry needs a string id")
        if s["id"] in ids:
            raise ValueError(f"sections: duplicate id {s['id']!r}")
        ids.append(s["id"])
        where = f"section {s['id']!r}"
        if s.get("kind") not in SECTION_KINDS:
            raise ValueError(f"{where}: kind must be one of {SECTION_KINDS}")
        if s.get("fit", "cover") not in FITS:
            raise ValueError(f"{where}: fit must be one of {FITS}")
        if "crop" in s and not _crop_ok(s["crop"]):
            raise ValueError(f"{where}: crop needs x and y in 0-1 and zoom in 1-{MAX_ZOOM}")
        if "shape" in s and shapes.problem(s["shape"]):
            raise ValueError(f"{where}: {shapes.problem(s['shape'])}")
        if "paint" in s and paint.problem(s["paint"]):
            raise ValueError(f"{where}: {paint.problem(s['paint'])}")
        for k in ("x", "y", "w", "h"):
            if isinstance(s.get(k), bool) or not isinstance(s.get(k), (int, float)):
                raise ValueError(f"{where}: {k} must be a number")
        if s["w"] < MIN_SIZE or s["h"] < MIN_SIZE:
            raise ValueError(f"{where}: w and h must be at least {MIN_SIZE}")
        if s["x"] < -_EPS or s["y"] < -_EPS or s["x"] + s["w"] > 1 + _EPS or s["y"] + s["h"] > 1 + _EPS:
            raise ValueError(f"{where}: must lie inside the frame (0-1)")


def validate_layout(layout):
    """Return the layout if valid, else raise ValueError naming the first problem."""
    if not isinstance(layout, dict):
        raise ValueError("layout must be an object")
    _validate_sections(layout.get("sections", []))
    pages = layout.get("pages", {})
    if not isinstance(pages, dict):
        raise ValueError("pages must be an object")
    for name, page in pages.items():
        if name not in SECTION_PAGES:
            raise ValueError(f"pages: {name!r} is not one of {SECTION_PAGES}")
        if not isinstance(page, dict):
            raise ValueError(f"pages.{name} must be an object")
        _validate_sections(page.get("sections", []))
        if "background" in page and paint.fill_problem(page["background"]):
            raise ValueError(f"pages.{name}.background: {paint.fill_problem(page['background'])}")
    return layout


def layout_from_config(config):
    """The project's layout, or the default (no sections) when job_config.json has none."""
    layout = (config or {}).get("layout")
    return default_layout() if layout is None else validate_layout(layout)


def leg_frame(config, height=1080):
    """(width, height) px to render a leg at so the map fills its section's own shape (a half of the frame is tall), the
    route centered in it; None when the leg stays 16:9 (no layout, no leg_video section or several of them)."""
    legs = [s for s in sections_for(config, "leg") if s["kind"] == "leg_video"]
    if len(legs) != 1:
        return None
    ratio = (legs[0]["w"] * 16) / (legs[0]["h"] * 9)
    if abs(ratio - 16 / 9) < 0.02:
        return None
    return round(min(2560, max(360, height * ratio)) / 2) * 2, height


def sections_for(config, page):
    """The sections of one page ("leg" or "stop"). `pages` wins; the older flat `sections` applies to both pages."""
    layout = layout_from_config(config)
    if "pages" in layout:
        return layout["pages"].get(page, {}).get("sections", [])
    return layout.get("sections", [])


def background_for(config, page):
    """The fill behind one page's sections, or None (black)."""
    return layout_from_config(config).get("pages", {}).get(page, {}).get("background")
