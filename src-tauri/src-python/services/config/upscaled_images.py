# Notes: .agents/pymap/services/config/upscaled_images.md

import json
from pathlib import Path
from typing import Any, Dict

from services import tuning

IMAGE_KEYS = ("popup_image", "images")


def upscale_dir(project_dir) -> Path:
    return Path(project_dir) / "assets" / "image" / "upscaled"


def map_path(project_dir) -> Path:
    return upscale_dir(project_dir) / "map.json"


def upscale_enabled(settings: Dict[str, Any]) -> bool:
    settings = settings or {}
    if settings.get("skip_rich_media", False):
        return False
    return bool(settings.get("upscale_popup_images", tuning.DEFAULT_UPSCALE_POPUP_IMAGES))


def needs_upscale(path: str) -> bool:
    from PIL import Image

    if Path(path).suffix.lower() == ".svg":
        return False
    try:
        with Image.open(path) as im:
            w, h = im.size[::-1] if im.getexif().get(0x0112) in (5, 6, 7, 8) else im.size  # quarter-turn tag; no pixel decode
    except (OSError, ValueError):
        return False
    return w < tuning.IMAGE_UPSCALE_MIN_W or h < tuning.IMAGE_UPSCALE_MIN_H


def _norm(path: str, anchor: Path) -> str:
    p = Path(path).expanduser()
    if not p.is_absolute():
        p = anchor / p
    return str(p.resolve()).lower()


def load_map(project_dir) -> Dict[str, str]:
    try:
        raw = json.loads(map_path(project_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dict(_here(k, str(v), Path(project_dir)) for k, v in raw.items()) if isinstance(raw, dict) else {}


def _here(photo: str, copy: str, project: Path) -> tuple:
    """The entry in this project's folder: a copied or moved project's list names the old one."""
    path = Path(copy)
    if path.parent.parts[-3:] != ("assets", "image", "upscaled"):
        return photo, copy
    try:
        photo = str(project / Path(photo).relative_to(path.parents[3]))
    except ValueError:  # the photo lies outside the project
        pass
    return photo, str(upscale_dir(project) / path.name)


def apply_upscaled_images(data: Dict[str, Any], project_dir) -> Dict[str, str]:
    if not isinstance(data, dict) or not upscale_enabled(data.get("settings", {})):
        return {}
    anchor = Path(project_dir)
    mapping = {_norm(k, anchor): v for k, v in load_map(project_dir).items()}
    if not mapping:
        return {}

    reverse: Dict[str, str] = {}

    def swap(value):
        if not isinstance(value, str) or not value.strip():
            return value
        target = mapping.get(_norm(value, anchor))
        if target and Path(target).is_file():
            reverse[target] = value
            return target
        return value

    for wp in data.get("waypoints") or []:
        if not isinstance(wp, dict):
            continue
        for key in IMAGE_KEYS:
            value = wp.get(key)
            if isinstance(value, list):
                wp[key] = [swap(v) for v in value]
            elif value:
                wp[key] = swap(value)
    return reverse

