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
    if look.name == "bold":
        return "" if look.corners == "rounded" else f"corners-{look.corners}"
    return f"look-{look.name} corners-{look.corners}"


def next_classes(look: Look) -> list:
    """Body classes that switch off lines of the Next stop card (the template is untouched: its files are hashed)."""
    return [c for c, on in (("next-no-heading", look.heading), ("next-no-previous", look.previous), ("next-no-number", look.number)) if not on]


# Inserted after the cards' own CSS, only when a page has a look class. !important only where a template sets the property inline;
# the 3px edge stays as a transparent border so nothing shifts. Next card: heading = first line, previous = third, badge = the non-.flow div.
LOOK_CSS = """
body[class*="look-"] svg[data-wave] { display: none; }
body[class*="look-"] .card { border-color: transparent !important; }
body.look-solid .card { box-shadow: 0 4px 14px rgba(0,0,0,.25); }
body.look-glass .card { box-shadow: inset 0 0 0 1px rgba(255,255,255,.35), 0 4px 14px rgba(0,0,0,.35), inset 0 1px 0 rgba(255,255,255,.2); }
body.look-minimal .card { background: none !important; box-shadow: none; text-shadow: 0 2px 6px rgba(0,0,0,.9), 0 0 2px #000; }
body.look-minimal .card > svg[viewBox="0 0 372 76"] { display: none; }
body.corners-square .card { border-radius: 4px !important; }
body.corners-pill .card { border-radius: 999px !important; }
body.next-no-heading .card .flow > div:first-child { display: none; }
body.next-no-heading .card .flow > div:nth-child(2) { margin-top: 0 !important; }
body.next-no-previous .card .flow > div:nth-child(3) { display: none; }
body.next-no-number .card > div:not(.flow) { display: none; }
body.next-no-number .card .flow { margin-left: 22px !important; }
"""
