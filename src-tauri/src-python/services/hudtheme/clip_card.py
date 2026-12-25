# Notes: .agents/pymap/services/hudtheme/clip_card.md

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image

from services.hudtheme import cards, layout, model, render
from services.logger.logger import setup_logger
from services.projectfiles import meta_dir

logger = setup_logger(__name__)

FRAME_HEIGHT = 1080  # the card's place and size are in the px of a frame this high, like the other text items


def stop_glyph(waypoints: List[dict], index: int) -> str:
    """What the stop's map pin shows: its number, "+n" for a stop-by, S / E, "×" for a closed place."""
    from services.vdoprocessing.videopipeline.render_look import overview_pin_glyphs

    if not 0 <= index < len(waypoints):
        return ""
    if waypoints[index].get("inaccessible"):
        return "×"
    return overview_pin_glyphs(waypoints).get(index, "")


def _settings(project_dir: Path) -> Dict:
    try:
        return json.loads((project_dir / "job_config.json").read_text(encoding="utf-8")).get("settings") or {}
    except (OSError, ValueError):
        return {}


def _theme(project_dir: Path, theme_id: str, hud: Dict) -> Dict:
    settings = _settings(project_dir)
    theme = model.load_theme(theme_id, model.is_dark(settings), palette=hud.get("palette"), look=hud.get("cards"))
    theme["pins"].update(model.project_pins(settings))  # the number circle wears the map pin's own color
    return theme


def _draw(card: cards.Card, scale: float, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial.png")
    render.render_cards([card], scale)[0].save(partial)
    os.replace(partial, path)


def place_picture(project_dir, name: str, glyph: str, frame: Tuple[int, int]) -> Optional[Dict]:
    project_dir = Path(project_dir)
    hud = layout.read(project_dir)
    if hud is None:
        return None
    try:
        theme_id = model.resolve_theme(hud["theme"], [], 0.0)
        theme = _theme(project_dir, theme_id, hud)
        entry = layout.merge(theme["layout"], hud.get("layout"))["place"]
        if not entry.show:
            return {}
        unit = FRAME_HEIGHT / layout.LEG_HEIGHT
        scale = unit * entry.scale
        card = cards.place_card(theme, glyph, name, style=entry.style)
        key = hashlib.sha256(f"{layout.RENDER_VERSION}|{scale}|{card.font}|{card.numbers}|{card.html}{card.look_class and chr(124) + card.look_class}".encode("utf-8")).hexdigest()[:16]
        path = meta_dir(project_dir) / "hud" / f"place_{key}.png"
        if not path.is_file():  # shortcut: one browser start per new card; batch them if timelines get slow
            _draw(card, scale, path)
        with Image.open(path) as picture:
            width, height = picture.size
        pad = render.PAD * scale  # the picture's margin round the card, for its shadow
        frame_width = FRAME_HEIGHT * frame[0] / frame[1]
        x, y = layout.place(entry, (width - 2 * pad, height - 2 * pad), (frame_width, FRAME_HEIGHT), unit)
        return {"path": path.relative_to(project_dir).as_posix(), "x": round(x - pad), "y": round(y - pad),
                "width": width, "height": height, "text": name, **({"anim": "wipe", "animOut": "wipe"} if entry.anim == "wipe" else {})}
    except Exception as error:  # a themed look must never fail a render
        logger.warning("Place card for '%s' not drawn (%s); the name stays plain text.", name, error)
        return None


def banner_pictures(project_dir, glyph: str, mode: str, photo: Optional[str], frame: Tuple[int, int],
                    texts: Optional[Dict[str, str]] = None, kind: str = "normal") -> List[Dict]:
    project_dir = Path(project_dir)
    hud = layout.read(project_dir)
    if hud is None:
        return []
    found = []
    try:
        theme_id = model.resolve_theme(hud["theme"], [], 0.0)
        theme = _theme(project_dir, theme_id, hud)
        entries = layout.merge(theme["layout"], hud.get("layout"))
        scene = model.photo_scene(photo) if photo and Path(photo).is_file() else None
        unit = FRAME_HEIGHT / layout.LEG_HEIGHT
        for name in layout.custom_for(entries, "stops", kind):
            entry = entries[name]
            if not entry.show:
                continue
            scale = unit * entry.scale
            card = cards.custom_card(theme, entry, {"glyph": glyph, "mode": mode, "photo": scene, "texts": texts or {}, "kind": kind}, style=entry.style)
            key = hashlib.sha256(f"{layout.RENDER_VERSION}|{scale}|{card.font}|{card.numbers}|{card.html}{card.look_class and chr(124) + card.look_class}".encode("utf-8")).hexdigest()[:16]
            path = meta_dir(project_dir) / "hud" / f"banner_{key}.png"
            if not path.is_file():
                _draw(card, scale, path)
            with Image.open(path) as picture:
                width, height = picture.size
            pad = render.PAD * scale
            x, y = layout.place(entry, (width - 2 * pad, height - 2 * pad), (FRAME_HEIGHT * frame[0] / frame[1], FRAME_HEIGHT), unit)
            found.append({"name": name, "anim": entry.anim, "path": path.relative_to(project_dir).as_posix(),
                          "x": round(x - pad), "y": round(y - pad), "width": width, "height": height})
    except Exception as error:  # a themed look must never fail a render
        logger.warning("Banners for an attraction clip not drawn (%s).", error)
    return found
