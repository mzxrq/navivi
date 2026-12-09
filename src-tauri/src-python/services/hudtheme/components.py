"""Banner items that come from "component" add-ons (docs/addons/component.md): data only, no code.

An add-on folder holds `component.html` (a Jinja snippet, sandboxed like a card style) and `component.json`
(`label`, default `width` / `height` as fractions of the banner). Its `addon.json` `settings` are the item's own
settings: each item stores its values in `layout.custom…items[].settings`, bad ones fall back to the defaults.
An item's type is `component:<addon id>`.
"""

from __future__ import annotations

import json
import re
from typing import Dict, List, Optional

from markupsafe import Markup

from services import addons
from services.addons.manifest import settings_for
from services.hudtheme import model, styles
from services.logger.logger import setup_logger

logger = setup_logger(__name__)

PREFIX = "component:"
_ID = re.compile(r"[a-z0-9][a-z0-9-]*")


def is_component(item_type) -> bool:
    return isinstance(item_type, str) and item_type.startswith(PREFIX) and bool(_ID.fullmatch(item_type[len(PREFIX):]))


def _found() -> Dict[str, "addons.manifest.Manifest"]:
    return {m.id: m for m in addons.found().addons.values() if m.kind == "component"}


def _meta(folder) -> Dict:
    try:
        data = json.loads((folder / "component.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _size(value, fallback: float) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and 0.02 <= value <= 1 else fallback


def available() -> List[Dict]:
    """What the editor can offer: id, name, label, default size and the settings form, one per installed component."""
    out = []
    for ident, manifest in sorted(_found().items()):
        meta = _meta(manifest.folder)
        if not (manifest.folder / "component.html").is_file():
            continue
        out.append({"id": ident, "name": manifest.name, "label": str(meta.get("label") or manifest.name),
                    "width": _size(meta.get("width"), 0.3), "height": _size(meta.get("height"), 0.8),
                    "settings": manifest.settings})
    return out


def render(ident: str, values: Dict, saved: Optional[Dict], box: tuple, theme: Dict) -> Markup:
    """The component's HTML for an item `box` px big, or nothing (with a warning) when it is gone or broken.
    `values`: what the banner knows (the stop's glyph and the counters' text, by source)."""
    manifest = _found().get(ident)
    if manifest is None or not (manifest.folder / "component.html").is_file():
        logger.warning("Banner component '%s' is not installed; the item is left out.", ident)
        return Markup("")
    try:
        env = styles._environment((manifest.folder,))
        html = env.get_template("component.html").render(
            width=box[0], height=box[1], settings=settings_for(manifest, saved), values=values, theme=theme,
            pin=lambda glyph: model.pin_color(theme, glyph))
        return Markup(html)
    except Exception as error:  # a fault in someone's file must not fail the render
        logger.warning("Banner component '%s' failed (%s); the item is left out.", ident, error)
        return Markup("")
