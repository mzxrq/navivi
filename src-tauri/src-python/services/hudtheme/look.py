import re
from typing import Dict, NamedTuple, Optional

from services.hudtheme.model import _text_on

LOOKS = ("solid", "glass", "minimal", "bold")
CORNERS = ("square", "rounded", "pill")
BOXED = ("title", "totals", "modes", "next", "place")
_HEX = re.compile(r"#[0-9A-Fa-f]{6}")


class Look(NamedTuple):
    name: str = "bold"
    card: Optional[str] = None
    text: Optional[str] = None
    corners: str = "rounded"
    heading: bool = True
    previous: bool = True
    number: bool = True


def _hex(v) -> Optional[str]:
    return v if isinstance(v, str) and _HEX.fullmatch(v) else None


def read_look(value) -> Look:
    """A settings.hud.cards record, any shape: each bad field falls back to its default alone."""
    if not isinstance(value, dict):
        return Look()
    nxt = value.get("next") if isinstance(value.get("next"), dict) else {}
    flag = lambda k: nxt[k] if isinstance(nxt.get(k), bool) else True
    return Look(
        name=value["look"] if value.get("look") in LOOKS else "bold",
        card=_hex(value.get("card")), text=_hex(value.get("text")),
        corners=value["corners"] if value.get("corners") in CORNERS else "rounded",
        heading=flag("heading"), previous=flag("previous"), number=flag("number"),
    )


def themed(theme: Dict, look: Look) -> Dict:
    """A copy of the theme with the colors the look changes; Bold is the theme itself."""
    if look.name == "bold":
        return theme
    if look.name == "solid":
        panel = look.card or "#FFFFFF"
        text = look.text or _text_on(panel)
        gold = "#5F6368" if _text_on(text) == "#FFFFFF" else "#D4D8E0"
    elif look.name == "glass":
        panel, text, gold = look.card or "#2A2E37", look.text or "#FFFFFF", "#D4D8E0"
    else:
        panel, text, gold = theme["panel"], look.text or "#FFFFFF", "#D4D8E0"
    return {**theme, "panel": panel, "text": text, "ink": text, "gold": gold}


def page_class(look: Look) -> str:
    """Classes on the card page; empty when nothing differs from today's drawing."""
    parts = ([] if look.name == "bold" else [f"look-{look.name}"]) + ([] if look.corners == "rounded" else [f"corners-{look.corners}"])
    return " ".join(parts)
