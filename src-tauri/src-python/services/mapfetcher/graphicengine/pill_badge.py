"""Drawing of the "pill badge": the slim vertical capsule of a recap."""

import math
from typing import Any, Dict

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from services.vdoprocessing.overview_model import CardStyle, LeaderStyle, known

from .glyphs import drawable


def _paste_pill_shadow(
    canvas: Image.Image, bx: int, by: int, total_w: int, total_h: int, radius: float, circle_rgba: tuple,
) -> None:
    """The blurred, border-tinted drop shadow behind a pill badge, pasted onto `canvas`."""
    shadow_box = [bx - 6, by - 4, bx + total_w + 6, by + total_h + 6]
    m = 24
    sx0, sy0 = int(shadow_box[0]) - m, int(shadow_box[1]) - m
    shadow_canvas = Image.new(
        "RGBA", (int(shadow_box[2]) - sx0 + m + 1, int(shadow_box[3]) - sy0 + m + 1), (0, 0, 0, 0)
    )
    ImageDraw.Draw(shadow_canvas).rounded_rectangle(
        [shadow_box[0] - sx0, shadow_box[1] - sy0, shadow_box[2] - sx0, shadow_box[3] - sy0],
        radius=radius, fill=circle_rgba[:3] + (55,),
    )
    canvas.paste(shadow_canvas.filter(ImageFilter.GaussianBlur(radius=10)), (sx0, sy0))


def _paste_pill_photo(
    canvas: Image.Image, pop_img: np.ndarray, bx: int, by: int, total_w: int, total_h: int, photo_y0: float,
    radius: float,
) -> None:
    """The photo bleeding edge-to-edge at the bottom of the pill, clipped to the pill's OWN outline — square at
    the top where it meets the name, rounded at the bottom to match the capsule's own corner."""
    photo_h = (by + total_h) - photo_y0
    if photo_h <= 1:
        return
    src_h, src_w = pop_img.shape[:2]
    scale = max(total_w / src_w, photo_h / src_h)
    fit_w, fit_h = max(1, math.ceil(src_w * scale)), max(1, math.ceil(src_h * scale))
    resized = cv2.resize(pop_img, (fit_w, fit_h))
    cx0, cy0 = max(0, (fit_w - total_w) // 2), max(0, (fit_h - int(photo_h)) // 2)
    photo = resized[cy0 : cy0 + int(photo_h), cx0 : cx0 + total_w]
    photo_pil = Image.fromarray(cv2.cvtColor(photo, cv2.COLOR_BGR2RGB))
    pmask = Image.new("L", (total_w, int(photo_h)), 0)
    pmask_radius = max(1, min(radius, photo_h / 2.0) - 1)
    ImageDraw.Draw(pmask).rounded_rectangle(
        [0, 0, total_w - 1, int(photo_h) - 1], radius=pmask_radius,
        fill=255, corners=(False, False, True, True),
    )
    canvas.paste(photo_pil, (bx, int(photo_y0)), mask=pmask)


def render_pill_badge(
    painter, working_frame: np.ndarray, popup_info: Dict, pop_img: Any,
    box_x: int, box_y: int, total_w: int, total_h: int,
) -> np.ndarray:
    """Draws the "pill badge" style used by the end-of-video recap: a
    slim VERTICAL capsule, top to bottom — number badge, place name
    (one character per line), then the photo bleeding edge-to-edge and
    clipped flush to the capsule's own rounded bottom corner (not a
    separate inset thumbnail). Narrow enough that many can sit side by
    side in the recap's lattice without the capacity wall a full photo
    card hits past ~20 waypoints. `popup_info["pill_scale"]` (1.0 for
    every badge today) scales the name font and line pitch along with
    the capsule itself — total_w/total_h already reflect it (see
    pill_badge_footprint), so only the two pieces sized off the fixed
    constants directly (font, line pitch) need it applied here too."""
    pill_scale = float(CardStyle.from_popup(popup_info).pill_scale)
    h, w = working_frame.shape[:2]
    pad = 10
    rx0, ry0 = max(0, box_x - pad), max(0, box_y - pad)
    rx1, ry1 = min(w, box_x + total_w + pad), min(h, box_y + total_h + pad)
    bx, by = box_x - rx0, box_y - ry0
    canvas = Image.new("RGBA", (rx1 - rx0, ry1 - ry0), (0, 0, 0, 0))
    radius = total_w / 2.0

    border_color = known(LeaderStyle.from_popup(popup_info).border_color) or painter.engine.card_border_color
    circle_rgba = tuple(reversed(border_color)) + (255,)
    _paste_pill_shadow(canvas, bx, by, total_w, total_h, radius, circle_rgba)
    draw = ImageDraw.Draw(canvas)

    draw.rounded_rectangle(
        [bx, by, bx + total_w - 1, by + total_h - 1], radius=radius,
        fill=painter.engine.ui["card_bg"][:3] + (250,),
    )

    # 1. number badge, top of the pill
    bd = total_w - 8
    cbx, cby = bx + 4, by + 5
    draw.ellipse([cbx, cby, cbx + bd, cby + bd], fill=circle_rgba)
    # "badge_label" is the glyph its own pin shows — "S"/"E"/"+1"/the
    # visit number (see overview.py) — so the badge and the pin agree;
    # "order" is the fallback for a caller that sets no label.
    order_text = str(popup_info.get("badge_label") or popup_info.get("order") or "")
    if order_text:
        num_font = painter.engine._card_font(painter.engine.FONT_CANDIDATES_BOLD, max(11, int(bd * 0.5)))
        tw = draw.textlength(order_text, font=num_font)
        draw.text(
            (cbx + bd / 2 - tw / 2, cby + bd / 2 - num_font.size / 2),
            order_text, font=num_font, fill=(255, 255, 255, 255),
        )

    # 2. place name, one character per line, under the number, shown
    # in FULL (no truncation) — total_h was already sized for this
    # exact name's length (see popup_card_geometry's is_pill_badge
    # branch / pill_badge_footprint).
    name = drawable(popup_info.get("label") or "")
    # Off the line pitch, so the badge's three sizes stay one decision.
    name_font = painter.engine._card_font(
        painter.engine.FONT_CANDIDATES_REGULAR, max(9, round(painter._PILL_BADGE_LINE_H * 0.75 * pill_scale))
    )
    line_h = painter._PILL_BADGE_LINE_H * pill_scale
    ty = cby + bd + 6
    cx = bx + total_w / 2.0
    if painter.latin_names_along and name and painter._is_latin(name):
        budget = math.ceil(len(name) * painter.latin_lines_per_char) * line_h
        font = painter.engine._card_font(painter.engine.FONT_CANDIDATES_REGULAR, max(8, round(name_font.size * painter.latin_font_scale)))
        tw = math.ceil(draw.textlength(name, font=font))
        if tw > budget:  # a wide name: shrink to its budget rather than run into the photo
            font = painter.engine._card_font(painter.engine.FONT_CANDIDATES_REGULAR, max(8, int(font.size * budget / tw)))
            tw = math.ceil(draw.textlength(name, font=font))
        strip = Image.new("RGBA", (tw + 2, font.size + 8), (0, 0, 0, 0))
        ImageDraw.Draw(strip).text((1, 2), name, font=font, fill=painter.engine.ui["card_text"])
        strip = strip.rotate(-90, expand=True)  # reads top to bottom
        canvas.alpha_composite(strip, (int(cx - strip.width / 2), int(ty)))
        ty += budget
    else:
        for ch in name:
            cw = draw.textlength(ch, font=name_font)
            draw.text((cx - cw / 2, ty), ch, font=name_font, fill=painter.engine.ui["card_text"])
            ty += line_h

    # 3. photo, bleeding edge-to-edge at the bottom.
    if pop_img is not None:
        _paste_pill_photo(canvas, pop_img, bx, by, total_w, total_h, ty, radius)

    base_pil = Image.fromarray(cv2.cvtColor(working_frame[ry0:ry1, rx0:rx1], cv2.COLOR_BGR2RGBA))
    base_pil.alpha_composite(canvas)
    working_frame[ry0:ry1, rx0:rx1] = cv2.cvtColor(np.array(base_pil), cv2.COLOR_RGBA2BGR)
    return working_frame
