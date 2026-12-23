# The overview's "caption" photo card: a taller photo with the name on a white strip that fades into it.
# On only for a project with settings.overview_card_caption; its "boxes" move ({"dy"}) or fix ({"box"}) a place's card.

from typing import Dict, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from services.vdoprocessing.overview_model import CardSpot, CardStyle, known

STRIP_H = 40
FADE_H = 20
PHOTO_RATIO = 0.88
GAP_PX = 30


def applies(painter, popup: Dict) -> bool:
    style = CardStyle.from_popup(popup)
    return bool(painter.caption and known(style.spot_label) and known(style.named_card) and popup.get("label"))


def footprint_height(card_w: int) -> int:
    return int(card_w * PHOTO_RATIO) + STRIP_H


def geometry(painter, popup: Dict, box: Tuple[int, int, int, int], h: int) -> Tuple[int, int, int, int]:
    x, y, tw, _ = box
    spot = CardSpot.from_popup(popup)
    th = footprint_height(int(painter.BESIDE_CARD_BASE_W * float(spot.card_scale)))
    y = min(y, h - th - 24)
    own = (painter.caption.get("boxes") or {}).get(popup["label"]) or {}
    px = h / 1080
    if own.get("box"):
        bx, by, bw, bh = (v * px for v in own["box"])
        grow = float(spot.card_scale) / float(known(spot.stay_scale) or spot.card_scale)  # keeps the pop-in animation
        tw, th = int(bw * grow), int(bh * grow)
        return int(bx + (bw - tw) / 2), int(by + (bh - th) / 2), tw, th
    return x, y + int(float(own.get("dy") or 0) * px), tw, th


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
    fade = min(FADE_H, max(0, th - STRIP_H))
    strip = min(STRIP_H, th)
    top = y + th - strip - fade
    region = pil.crop((x, top, x + tw, y + th))
    r = np.concatenate([np.linspace(0, 1, fade), np.ones(strip)])
    t = r * r * (3 - 2 * r)
    alpha = Image.fromarray((t[:, None].repeat(tw, 1) * 255).astype("uint8"))
    soft = Image.composite(region.filter(ImageFilter.GaussianBlur(7)), region, alpha)
    soft = Image.composite(Image.new("RGB", region.size, "white"), soft, alpha)
    corner = Image.new("L", region.size, 0)
    ImageDraw.Draw(corner).rounded_rectangle([0, -20, tw - 1, region.height - 1], radius=14, fill=255)
    pil.paste(soft, (x, top), corner)

    d = ImageDraw.Draw(pil)
    fonts = painter.engine.FONT_CANDIDATES_REGULAR
    size = max(9, int(32 * fh / 1080))
    font = painter.engine._card_font(fonts, size)
    while size > 9 and d.textlength(popup["label"], font=font) > tw - 14:
        size -= 1
        font = painter.engine._card_font(fonts, size)
    d.text((x + tw / 2, y + th - strip / 2 - 3), popup["label"], font=font, fill=(17, 17, 17), anchor="mm")
    if badge:
        rgba = pil.convert("RGBA")
        painter._draw_card_badge(rgba, badge, x, y, fh)
        pil = rgba.convert("RGB")
    out[:] = cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)
    return out
