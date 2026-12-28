# The overview's "caption" photo card: a square photo with the name in white on a black strip.
# On only for a project with settings.overview_card_caption; its "boxes" move ({"dy"}), fix ({"box"}) or drop ({"hide"}) a place's card,
# or give it another visit's photo ({"photo_of": "name#+10"}). A key is a name, or "name#4" for places that share one.

from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from services.vdoprocessing.overview_model import CardSpot, CardStyle, known

STRIP_H = 38
INK = (17, 17, 17)
GAP_PX = 22
MAX_LEADER_PX = 480
NAME_PX = 32  # 1080p
NAME_WRAP_BELOW_PX = 22  # a name that would be smaller than this on one line takes two
NAME_TWO_LINES_PX = 25
NAME_SIDE_PX = 7
LINE_RATIO = 1.12


def applies(painter, popup: Dict) -> bool:
    style = CardStyle.from_popup(popup)
    return bool(painter.caption and known(style.spot_label) and known(style.named_card) and popup.get("label"))


def shown(caption: Optional[Dict], popups: List[Dict]) -> List[Dict]:
    """The places the overview shows: all but the ones with "hide", whose numbers stay theirs."""
    boxes = (caption or {}).get("boxes") or {}
    if not boxes:
        return popups
    keys = [_visit(p) for p in popups]
    photos = {key: p["data"].get("popup_image") for key, p in zip(keys, popups) if p.get("data")}
    kept = []
    for key, p in zip(keys, popups):
        own = boxes.get(key) or boxes.get(p.get("label") or "") or {}
        if own.get("hide"):
            continue
        photo = photos.get(own.get("photo_of"))
        kept.append({**p, "data": {**p["data"], "popup_image": photo}} if photo else p)
    return kept


def _visit(popup: Dict) -> str:
    """"name#4" or "name#+9", as on the pin."""
    data = popup.get("data") or {}
    return f"{popup.get('label') or ''}#{data.get('stopby_label') if data.get('is_stopby') else popup.get('order')}"


def footprint_height(card_w: int) -> int:
    return card_w


def geometry(painter, popup: Dict, box: Tuple[int, int, int, int], h: int) -> Tuple[int, int, int, int]:
    x, y, tw, _ = box
    spot = CardSpot.from_popup(popup)
    th = footprint_height(int(painter.BESIDE_CARD_BASE_W * float(spot.card_scale)))
    y = min(y, h - th - 24)
    boxes = painter.caption.get("boxes") or {}
    badge = known(CardStyle.from_popup(popup).card_badge) or [""]
    own = boxes.get(f"{popup['label']}#{badge[0]}") or boxes.get(popup["label"]) or {}  # "name#4": places that share a name
    px = h / 1080
    if own.get("box"):
        bx, by, bw, bh = (v * px for v in own["box"])
        grow = float(spot.card_scale) / float(known(spot.stay_scale) or spot.card_scale)  # keeps the pop-in animation
        tw, th = int(bw * grow), int(bh * grow)
        return int(bx + (bw - tw) / 2), int(by + (bh - th) / 2), tw, th
    return x, y + int(float(own.get("dy") or 0) * px), tw, th


def name_lines(name: str, width: int, unit: float, font_at, measure) -> Tuple[List[str], int]:
    """The name on one line, or on two when that keeps it larger, and its font size."""
    from .popup_box import _name_breaks  # popup_box imports this module

    def largest(lines: List[str], start: float) -> int:
        size = max(9, int(start * unit))
        while size > 9 and max(measure(line, font_at(size)) for line in lines) > width:
            size -= 1
        return size

    best = [name], largest([name], NAME_PX)
    if best[1] >= int(NAME_WRAP_BELOW_PX * unit):
        return best
    for i in _name_breaks(name) or ([(len(name) + 1) // 2] if len(name) > 3 else []):
        lines = [name[:i].strip(), name[i:].strip()]
        size = largest(lines, NAME_TWO_LINES_PX)
        if size > best[1]:
            best = lines, size
    return best


def draw(painter, frame: np.ndarray, popup: Dict, img: np.ndarray, box, is_beside: bool, card_scale: float):
    x, y, tw, th = box
    plain = {**popup, "show_label": False}
    badge = known(CardStyle.from_popup(plain).card_badge)
    if badge and str(badge[0]).startswith("+"):
        CardStyle.clear(plain, card_badge=True)
        badge = None
    ih, iw = img.shape[:2]
    s = max(tw / iw, th / ih)
    img = cv2.resize(img, (max(tw, round(iw * s)), max(th, round(ih * s))), interpolation=cv2.INTER_AREA)
    oy, ox = (img.shape[0] - th) // 2, (img.shape[1] - tw) // 2
    img = np.ascontiguousarray(img[oy:oy + th, ox:ox + tw])
    out = painter._draw_plain_photo_card(frame, plain, img, x, y, tw, th, is_beside, card_scale, fitted=True)

    fh, fw = out.shape[:2]
    pil = Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))
    measure = ImageDraw.Draw(pil).textlength

    def font_at(size: int):
        return painter.engine._card_font(painter.engine.FONT_CANDIDATES_REGULAR, size)

    lines, size = name_lines(popup["label"], tw - 2 * NAME_SIDE_PX, fh / 1080, font_at,
                             lambda text, font: measure(text, font=font))
    line_h = size * LINE_RATIO
    strip = min(max(STRIP_H, int(len(lines) * line_h) + 6), th)
    card = Image.new("RGB", (tw, th), INK)
    card.paste(pil.crop((x, y, x + tw, y + th - strip)), (0, 0))
    corner = Image.new("L", (tw * 4, th * 4), 0)
    ImageDraw.Draw(corner).rounded_rectangle([0, 0, tw * 4 - 1, th * 4 - 1], radius=14 * 4, fill=255)
    pil.paste(card, (x, y), corner.resize((tw, th), Image.LANCZOS))

    d = ImageDraw.Draw(pil)
    for i, line in enumerate(lines):
        d.text((x + tw / 2, y + th - strip / 2 - 1 + (i - (len(lines) - 1) / 2) * line_h), line, font=font_at(size),
               fill=(255, 255, 255), anchor="mm")
    if badge:
        rgba = pil.convert("RGBA")
        painter._draw_card_badge(rgba, badge, x, y, fh)
        pil = rgba.convert("RGB")
    out[:] = cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)
    return out
