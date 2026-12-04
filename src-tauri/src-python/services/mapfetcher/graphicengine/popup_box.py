"""Cinematic pause overlay and popup/HUD card rendering."""

import math
import os
from itertools import accumulate
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from services.localization.japanese_words import phrases
from services.localization.localization import is_japanese
from services.mapfetcher.mapgeometry import RouteGeometryProcessor
from services import tuning
from services.vdoprocessing.storyboard import of as storyboard_of

from services.vdoprocessing.overview_model import (
    ABSENT, BadgeStyle, CardSpot, CardState, CardStyle, LeaderStyle, Place, known,
)

from .glyphs import drawable

CARD_CORNER_RADIUS = 18  # the photo card's corners, in frame pixels (whatever the card's scale)


def fill_card_shape(mask: np.ndarray, x: int, y: int, w: int, h: int) -> None:
    """Marks the pixels a card at (x, y) of w x h really covers - its corners are rounded - in a uint8 `mask`."""
    r = int(min(CARD_CORNER_RADIUS, w // 2, h // 2))
    cv2.rectangle(mask, (x + r, y), (x + w - 1 - r, y + h - 1), 255, -1)
    cv2.rectangle(mask, (x, y + r), (x + w - 1, y + h - 1 - r), 255, -1)
    for cx in (x + r, x + w - 1 - r):
        for cy in (y + r, y + h - 1 - r):
            cv2.circle(mask, (cx, cy), r, 255, -1)


def _name_breaks(text: str) -> List[int]:
    """Where a Japanese place name may break onto two lines, two characters or more on each: the tuned points
    (CARD_NAME_BREAK_BEFORE / _AFTER), else between its words; [] when neither is found."""
    def fits(i: int) -> bool:
        return len(text[:i].strip()) >= 2 and len(text[i:].strip()) >= 2

    tuned = [i for i in range(1, len(text)) if fits(i) and (
        text[i - 1] in tuning.CARD_NAME_BREAK_AFTER or text.startswith(tuning.CARD_NAME_BREAK_BEFORE, i))]
    if tuned:
        return tuned
    words = accumulate(len(word) for word in phrases(text))
    return [i for i in words if i < len(text) and fits(i)]


class _PopupBoxMixin:
    # Base (card_scale=1.0) pixel width of a "beside the pin" popup card —
    # the single source of truth for both how render_popup_box actually
    # draws one and how _layout_beside_popups sizes its collision boxes
    # (see beside_card_footprint below). Keeping these in one place is what
    # keeps the two in sync — they'd previously drifted apart (280x192
    # actual vs. a hardcoded 190x150 layout box), which is what let
    # concurrently-visible cards overlap.
    # [NOTE] [Animation] Single source of truth for beside-card sizing so render and collision-layout geometry can't drift apart again.
    BESIDE_CARD_BASE_W = 210

    # Screen-edge inset a "beside the pin" popup card is clamped to, so it
    # can't be placed flush against (or past) the very edge of the frame.
    _BESIDE_POPUP_EDGE_MARGIN = 24

    # "Pill badge" style (see _render_pill_badge): a slim vertical capsule
    # used by the end-of-video recap instead of the big photo card, so many
    # can sit side by side without the lattice running out of slots at a
    # waypoint-heavy route (was overflowing past ~20 stops). Fixed WIDTH,
    # but the name is shown in full (no truncation) — its height grows with
    # the name's character count, so _layout_recap_cards sizes its lattice
    # off the longest name among the popups actually being shown, and each
    # individual badge is only as tall as its own (possibly shorter) name
    # needs.
    # Sized 1.4x the original drawing (34/20/46): the badges are what the recap IS, and at the
    # old size they read as footnotes on a 1920-wide frame. Not larger still - the lattice is
    # pitched for the longest NAME, and past ~1.5x a ten-character name leaves room for one row.
    _PILL_BADGE_W = 48
    _PILL_BADGE_NAME_CHARS = 4  # fallback length when the caller has no real name yet
    _PILL_BADGE_LINE_H = 28
    _PILL_BADGE_PHOTO_H = 64
    name_inside = False  # this overview's cards carry their name inside the photo (storyboard stop_card_spotlight off)

    def beside_card_footprint(
        self, card_scale: float = 1.0, has_label: bool = True,
        is_pill_badge: bool = False,
        pill_name_chars: Optional[int] = None, pill_scale: float = 1.0,
    ) -> Tuple[int, int]:
        """Returns the (total_w, total_h) footprint render_popup_box will
        actually draw for a "beside the pin" card at this card_scale —
        assumes a label is present (has_label=True), a safe upper-bound
        estimate for collision-avoidance sizing even on the rare card with
        no real label. Sized for a WORST-CASE two-line label (see
        _fit_label_caption) since this is called without knowing the
        actual label text — a one-line label just leaves a little extra
        clearance below its card instead of the two cards ever visually
        overlapping because this estimate came in short.

        `is_pill_badge`: the vertical pill-badge footprint (see
        _render_pill_badge) — also ignores card_scale/has_label. Pass
        `pill_name_chars` (the real name's character count) for an exact
        fit, or leave it out for the fallback _PILL_BADGE_NAME_CHARS
        estimate (e.g. sizing ahead of knowing the real name)."""
        if is_pill_badge:
            return self.pill_badge_footprint(pill_name_chars, pill_scale)
        # The photo itself is full-bleed (flush to the card's left/right/
        # top edges, no white margin) — only a label caption, when present,
        # adds a strip of height below it.
        target_ratio = 16.0 / 9.0
        target_img_w = int(self.BESIDE_CARD_BASE_W * card_scale)
        target_img_h = int(target_img_w / target_ratio)
        text_block_h = 0
        if self.name_inside:  # no caption under the photo: the layout can give that room to bigger cards
            has_label = False
        if has_label and self.font_size * tuning.POPUP_LABEL_FONT_SCALE_BESIDE * card_scale < tuning.MIN_TEXT_PX:
            has_label = False  # too small to read on a phone: the card carries its photo only
        if has_label:
            font_size = max(
                11, int(self.font_size * tuning.POPUP_LABEL_FONT_SCALE_BESIDE * card_scale)
            )
            line_gap = 4
            text_block_h = font_size * 2 + line_gap + 14
        caption_gap = 10 if has_label else 0
        return target_img_w, target_img_h + caption_gap + text_block_h

    @staticmethod
    def _is_latin(name: str) -> bool:
        return all(ord(c) < 0x2E80 for c in name)

    # Off: a letter per line. A one-off render turns it on for an all-Latin project, where a 30-letter name
    # would otherwise be taller than the frame; the badge then budgets half a line per letter.
    latin_names_along = False
    latin_lines_per_char = 0.5  # name lines budgeted per letter when turned along the badge
    latin_font_scale = 1.0  # their font size against a CJK name's

    def pill_badge_footprint(
        self, name_chars: Optional[int] = None, scale: float = 1.0
    ) -> Tuple[int, int]:
        """(w, h) of the vertical pill badge (see _render_pill_badge):
        number circle + `name_chars` name lines (the full name, no
        truncation — pass the real name's character count) + photo. Every
        badge draws at the SAME `scale`/text size — only `name_chars`
        (and so the height) differs per badge, never the text itself.
        `name_chars=None` falls back to _PILL_BADGE_NAME_CHARS, a rough
        estimate for a caller sizing ahead of knowing the real name."""
        w = max(1, round(self._PILL_BADGE_W * scale))
        line_h = self._PILL_BADGE_LINE_H * scale
        photo_h = self._PILL_BADGE_PHOTO_H * scale
        bd = w - round(8 * scale)
        chars = self._PILL_BADGE_NAME_CHARS if name_chars is None else max(1, name_chars)
        if self.latin_names_along:
            chars = math.ceil(chars * self.latin_lines_per_char)
        h = round(5 * scale + bd + 6 * scale + chars * line_h + photo_h)
        return w, h

    # Minimum caption font size _fit_label_caption will shrink to before
    # giving up and letting a still-too-wide second line clip — matches
    # the floor every other font-size calc in this file already uses.
    _LABEL_MIN_FONT_SIZE = 11

    def _fit_label_caption(
        self, draw: ImageDraw.ImageDraw, text: str, font: Any, font_candidates: List[str], max_width: float
    ) -> Tuple[List[str], Any]:
        """Fits a popup's label caption within max_width — one line if it
        already fits, otherwise two: a Japanese name breaks at a natural point
        (_name_breaks), other text at a space, whichever best balances the two
        line widths. Shrinks the font (down to
        _LABEL_MIN_FONT_SIZE) only if the longer of the two lines still
        doesn't fit even after splitting. Returns (lines, font) — `font`
        may be a smaller instance than the one passed in."""

        text = drawable(text)
        if draw.textlength(text, font=font) <= max_width:
            return [text], font

        best_split, best_diff = 1, None
        # Text with no Japanese breaks between words ("Katsuragi Mi|kumari" read as two broken words).
        spaces = [i for i, ch in enumerate(text) if ch == " "] if not is_japanese(text) else []
        natural = _name_breaks(text) if is_japanese(text) else []
        for i in spaces or natural or range(1, len(text)):
            diff = abs(
                draw.textlength(text[:i], font=font) - draw.textlength(text[i:], font=font)
            )
            if best_diff is None or diff < best_diff:
                best_diff, best_split = diff, i
        lines = [text[:best_split], text[best_split:]]
        if spaces or natural:
            lines = [lines[0].rstrip(), lines[1].lstrip()]

        size = font.size
        longest = max(draw.textlength(line, font=font) for line in lines)
        readable = size >= tuning.MIN_TEXT_PX  # a caption at the phone floor keeps its size and wraps instead
        floor = tuning.MIN_TEXT_PX if readable else self._LABEL_MIN_FONT_SIZE
        while longest > max_width and size > floor:
            size = max(floor, int(size * 0.9))
            font = self._card_font(font_candidates, size)
            longest = max(draw.textlength(line, font=font) for line in lines)
        if readable and longest > max_width:  # still too wide at the floor size: more lines, never smaller text
            lines, row = [], ""
            for ch in text:
                if row and draw.textlength(row + ch, font=font) > max_width:
                    lines.append(row.strip())
                    row = ""
                row += ch
            lines.append(row.strip())
        return lines, font

    def slide_to_card(self, data: Dict, photo: np.ndarray) -> np.ndarray:
        """The "map" overview's pop-up: the photo for map_photo_seconds of being shown, then it slides
        left and the stop's leg card (data["leg_card_bgr"], map_style.attach_leg_cards) slides in after it.
        Counts the frames each stop's card has been drawn (one draw per frame)."""
        card = data.get("leg_card_bgr")
        if card is None:
            return photo
        counts = self.__dict__.setdefault("_slide_frames", {})
        shown = counts[id(data)] = counts.get(id(data), 0) + 1
        timings = storyboard_of("map").timings
        p = (shown / getattr(self, "slide_fps", 30) - timings["map_photo_seconds"]) / timings["map_slide_seconds"]
        if p <= 0:
            return photo
        p = min(1.0, p)
        p = p * p * (3 - 2 * p)
        h, w = card.shape[:2]
        ph, pw = photo.shape[:2]
        s = max(w / pw, h / ph)
        fit = cv2.resize(photo, (math.ceil(pw * s), math.ceil(ph * s)), interpolation=cv2.INTER_AREA)
        y0, x0 = (fit.shape[0] - h) // 2, (fit.shape[1] - w) // 2
        fit = fit[y0:y0 + h, x0:x0 + w]
        shift = int(round(p * w))
        out = card.copy()
        out[:, : w - shift] = fit[:, shift:]
        out[:, w - shift:] = card[:, :shift]
        return out

    def _caption_block(self, popup_info: Dict, total_w: int, font_size: int) -> Tuple[int, int]:
        """(gap above, height of) the label caption strip under the photo.

        "cover" (settings/job_config image_display: "cover") — the photo fills the entire card with no separate
        caption strip below it; the label overlays the photo itself instead (see render_popup_box), so it adds
        no extra height here.
        """
        if known(CardStyle.from_popup(popup_info).spot_label):
            return 0, 0  # the name is drawn inside the photo
        has_label = (
            RouteGeometryProcessor.is_real_label(popup_info.get("label"))
            and bool(popup_info.get("show_label", True))
        )
        is_cover = str((popup_info.get("data") or {}).get("image_display", "")).lower() == "cover"
        if has_label and not is_cover and font_size < tuning.MIN_TEXT_PX:
            has_label = False  # too small to read on a phone: photo only
        text_block_h = 0
        if has_label and not is_cover:
            probe_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
            font = self._card_font(self.FONT_CANDIDATES_REGULAR, font_size)
            label_lines, font = self._fit_label_caption(
                probe_draw, popup_info["label"], font,
                self.FONT_CANDIDATES_REGULAR, max(1, total_w - 16),
            )
            line_gap = 4
            text_block_h = (
                font.size * len(label_lines) + line_gap * (len(label_lines) - 1) + 14
            )
        caption_gap = 10 if (has_label and not is_cover) else 0
        return caption_gap, text_block_h

    def _beside_position(self, popup_info: Dict, w: int, h: int, total_w: int, total_h: int) -> Tuple[int, int]:
        """Where a "beside the pin" card sits: its own spot, else beside the pin on the emptier side, clamped to the frame."""
        margin = self._BESIDE_POPUP_EDGE_MARGIN
        point_x, point_y = int(popup_info["x"]), int(popup_info["y"])
        beside_box = known(CardSpot.from_popup(popup_info).beside_box)
        if beside_box:
            box_x, box_y = beside_box
        else:
            box_x = (
                point_x - total_w - 40 if point_x > w * 0.5 else point_x + 40
            )
            box_y = point_y - (total_h // 2)
        box_x = max(margin, min(box_x, w - total_w - margin))
        box_y = max(margin, min(box_y, h - total_h - margin))
        return box_x, box_y

    def named_card_width(self, label: str, h: int) -> int:
        """How wide a card must be to hold its name on one line, up to CARD_NAME_MAX_CARD_PX."""
        font = self._card_font(self.FONT_CANDIDATES_BOLD, int(tuning.CARD_NAME_FONT_PX * h / 1080))
        wide = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textlength(drawable(label), font=font)
        return min(math.ceil(wide) + 20, int(tuning.CARD_NAME_MAX_CARD_PX * h / 1080))

    def popup_card_geometry(
        self, popup_info: Dict, w: int, h: int
    ) -> Tuple[int, int, int, int]:
        """Returns (box_x, box_y, total_w, total_h) for the exact card
        render_popup_box would draw for this popup_info — the single
        source of truth for where/how big that card is, so anything else
        that needs to start from (or match) it — e.g. the fullscreen
        scale-up transition — can't drift out of sync with what's actually
        on screen. Pure geometry, no image I/O, so it's cheap to call
        ahead of the real draw.

        The photo is always full-bleed within the card — flush to its
        left/right/top edges with no white margin around it. A label
        caption, when shown (and not the overlaid "cover" style), adds a
        white strip of height below the photo instead."""
        target_ratio = 16.0 / 9.0
        hud_corner = known(CardState.from_popup(popup_info).hud_corner)
        is_beside = hud_corner not in self.HUD_CORNERS
        card_scale = float(CardSpot.from_popup(popup_info).card_scale)
        base_img_w = self.BESIDE_CARD_BASE_W if is_beside else 440
        target_img_w = int(base_img_w * card_scale)
        target_img_h = int(target_img_w / target_ratio)
        font_scale = (
            tuning.POPUP_LABEL_FONT_SCALE_BESIDE
            if is_beside
            else tuning.POPUP_LABEL_FONT_SCALE_CORNER
        )
        # Caller override (e.g. the overview intro's preview cards, which
        # want a larger photo via card_scale but NOT a proportionally
        # larger caption) — defaults to 1.0, a no-op, for every ordinary
        # popup.
        font_scale *= float(CardStyle.from_popup(popup_info).label_font_scale)
        font_size = max(11, int(self.font_size * font_scale * card_scale))
        total_w = target_img_w
        caption_gap, text_block_h = self._caption_block(popup_info, total_w, font_size)
        total_h = target_img_h + caption_gap + text_block_h
        if known(CardStyle.from_popup(popup_info).spot_label):  # a long name widens its card, never makes it taller
            total_w = max(total_w, known(CardStyle.from_popup(popup_info).name_w, 0))
        if CardStyle.from_popup(popup_info).is_pill_badge:
            name = drawable(popup_info.get("label") or "")
            total_w, total_h = self.pill_badge_footprint(
                len(name), CardStyle.from_popup(popup_info).pill_scale
            )

        if not is_beside:
            box_x, box_y = self._hud_corner_box(hud_corner, w, h, total_w, total_h)
        else:
            box_x, box_y = self._beside_position(popup_info, w, h, total_w, total_h)

        return box_x, box_y, total_w, total_h

    @staticmethod
    def _fade_to_base(frame: np.ndarray, alpha: float, base_frame: np.ndarray) -> np.ndarray:
        """Blends `frame` back toward `base_frame` by `alpha` (0-1) — the
        shared "fade the whole composited card result as one unit"
        behavior render_popup_box uses both for its line_only early-return
        and its own final return. Only called when alpha < 1.0."""
        blend_alpha = max(0.0, alpha)
        return cv2.addWeighted(frame, blend_alpha, base_frame, 1 - blend_alpha, 0)

    @staticmethod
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

    @staticmethod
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

    def _render_pill_badge(
        self, working_frame: np.ndarray, popup_info: Dict, pop_img: Any,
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

        border_color = known(LeaderStyle.from_popup(popup_info).border_color) or self.card_border_color
        circle_rgba = tuple(reversed(border_color)) + (255,)
        self._paste_pill_shadow(canvas, bx, by, total_w, total_h, radius, circle_rgba)
        draw = ImageDraw.Draw(canvas)

        draw.rounded_rectangle(
            [bx, by, bx + total_w - 1, by + total_h - 1], radius=radius,
            fill=self.ui["card_bg"][:3] + (250,),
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
            num_font = self._card_font(self.FONT_CANDIDATES_BOLD, max(11, int(bd * 0.5)))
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
        name_font = self._card_font(
            self.FONT_CANDIDATES_REGULAR, max(9, round(self._PILL_BADGE_LINE_H * 0.75 * pill_scale))
        )
        line_h = self._PILL_BADGE_LINE_H * pill_scale
        ty = cby + bd + 6
        cx = bx + total_w / 2.0
        if self.latin_names_along and name and self._is_latin(name):
            budget = math.ceil(len(name) * self.latin_lines_per_char) * line_h
            font = self._card_font(self.FONT_CANDIDATES_REGULAR, max(8, round(name_font.size * self.latin_font_scale)))
            tw = math.ceil(draw.textlength(name, font=font))
            if tw > budget:  # a wide name: shrink to its budget rather than run into the photo
                font = self._card_font(self.FONT_CANDIDATES_REGULAR, max(8, int(font.size * budget / tw)))
                tw = math.ceil(draw.textlength(name, font=font))
            strip = Image.new("RGBA", (tw + 2, font.size + 8), (0, 0, 0, 0))
            ImageDraw.Draw(strip).text((1, 2), name, font=font, fill=self.ui["card_text"])
            strip = strip.rotate(-90, expand=True)  # reads top to bottom
            canvas.alpha_composite(strip, (int(cx - strip.width / 2), int(ty)))
            ty += budget
        else:
            for ch in name:
                cw = draw.textlength(ch, font=name_font)
                draw.text((cx - cw / 2, ty), ch, font=name_font, fill=self.ui["card_text"])
                ty += line_h

        # 3. photo, bleeding edge-to-edge at the bottom.
        if pop_img is not None:
            self._paste_pill_photo(canvas, pop_img, bx, by, total_w, total_h, ty, radius)

        base_pil = Image.fromarray(cv2.cvtColor(working_frame[ry0:ry1, rx0:rx1], cv2.COLOR_BGR2RGBA))
        base_pil.alpha_composite(canvas)
        working_frame[ry0:ry1, rx0:rx1] = cv2.cvtColor(np.array(base_pil), cv2.COLOR_RGBA2BGR)
        return working_frame

    @staticmethod
    def _draw_leader_line(
        working_frame: np.ndarray, popup_info: Dict, box_x: int, box_y: int, total_w: int, total_h: int,
    ) -> None:
        """The leader line from a "beside the pin" card back to its pin (or the line's own start point)."""
        # Anchor to the pin's actual on-screen position — when
        # waypoints cluster, _declutter_pins fans the drawn
        # marker out to "pin_x"/"pin_y", separate from the
        # waypoint's true "x"/"y". Anchoring here to the raw
        # x/y points the leader line at empty space instead of
        # the pin it's meant to connect to. "leader_from"
        # overrides both: a point this ONE line should start
        # from instead of its own pin (the recap's shared
        # line for a cluster of near pins — see
        # _layout_recap_cards), without moving the pin itself.
        leader = LeaderStyle.from_popup(popup_info)
        leader_from = known(leader.leader_from)
        if leader_from is not None:
            point_x, point_y = int(leader_from[0]), int(leader_from[1])
        else:
            point_x, point_y = (int(v) for v in Place.from_popup(popup_info).pin)
        # Defaults to the card's own pin color (same as its
        # shadow tint below) rather than a flat neutral gray,
        # so the line, pin and card read as one color family;
        # a caller with several lines on screen at once (e.g.
        # the end-of-video recap) still passes its own
        # "leader_line_color" to tell cards apart.
        line_color = known(leader.leader_line_color) or known(leader.border_color) or (130, 130, 130)
        # Callers showing many lines at once (the end-of-video
        # recap) thicken theirs — a 2px hairline gets lost
        # against a busy map once there are a dozen-plus cards.
        line_width = int(known(leader.leader_line_width, 3))
        # "leader_via" (set by _layout_recap_popups for a pin
        # that's part of a tight cluster — see its own
        # _padded_boundary docstring) routes the line through
        # an extra point on the cluster's shared outer
        # boundary first: pin -> via -> card, instead of a
        # single straight pin -> card line that would cut
        # through the cluster's interior. The FINAL segment's
        # anchor is computed from the via point (whichever
        # edge of the box is nearest to where the line is
        # actually arriving FROM), not the pin, so that last
        # stretch still reads as "coming from the cluster's
        # edge", not from the pin itself.
        via = known(leader.leader_via)
        if known(leader.leader_straight):
            # The overview's cards: one straight line from the pin to the nearest point of the card, which is
            # what the layout keeps clear of every other card (popups._ring_attempt).
            # On the ROUNDED card: stopping at the square corner left a gap there. Ends 2 px inside, under it.
            r = min(CARD_CORNER_RADIUS, total_w // 2, total_h // 2)
            cx = min(max(point_x, box_x + r), box_x + total_w - r)  # the nearest point of the card shrunk by r
            cy = min(max(point_y, box_y + r), box_y + total_h - r)
            away = math.hypot(point_x - cx, point_y - cy)
            reach = (r - 2) / away if away > r else 0.0
            end = (int(round(cx + (point_x - cx) * reach)), int(round(cy + (point_y - cy) * reach)))
            length = math.hypot(end[0] - point_x, end[1] - point_y)
            dash = 3 * line_width if known(leader.leader_dashed) else max(length, 1)
            for at in np.arange(0, max(length, 1), dash * 2):  # the round ends eat into the gap
                a, b = (
                    (int(round(point_x + (end[0] - point_x) * s)), int(round(point_y + (end[1] - point_y) * s)))
                    for s in (at / max(length, 1), min(1.0, (at + dash) / max(length, 1)))
                )
                cv2.line(working_frame, a, b, line_color, line_width, cv2.LINE_AA)
        elif via is not None:
            via_x, via_y = int(via[0]), int(via[1])
            anchor_x = min(max(via_x, box_x), box_x + total_w)
            anchor_y = min(max(via_y, box_y), box_y + total_h)
            cv2.line(
                working_frame, (point_x, point_y), (via_x, via_y),
                line_color, line_width, cv2.LINE_AA,
            )
            cv2.line(
                working_frame, (via_x, via_y), (anchor_x, anchor_y),
                line_color, line_width, cv2.LINE_AA,
            )
        else:
            # Connects the card back to the waypoint's own pin
            # — pick whichever edge (or corner) of the box is
            # actually nearest the pin, then route through one
            # elbow bend (horizontal, then vertical) rather
            # than a raw diagonal: the common editorial-map
            # leader-line convention, and it reads as drafted
            # rather than a stray line cutting across the map.
            # Skipped when the pin and card already share an
            # axis (anchor equals the pin on one coordinate) —
            # a straight segment there is just as tidy.
            anchor_x = min(max(point_x, box_x), box_x + total_w)
            anchor_y = min(max(point_y, box_y), box_y + total_h)
            if point_x != anchor_x and point_y != anchor_y:
                via_x, via_y = anchor_x, point_y
                cv2.line(
                    working_frame, (point_x, point_y), (via_x, via_y),
                    line_color, line_width, cv2.LINE_AA,
                )
                cv2.line(
                    working_frame, (via_x, via_y), (anchor_x, anchor_y),
                    line_color, line_width, cv2.LINE_AA,
                )
            else:
                cv2.line(
                    working_frame, (point_x, point_y), (anchor_x, anchor_y),
                    line_color, line_width, cv2.LINE_AA,
                )
        cv2.circle(
            working_frame, (point_x, point_y), 4, line_color, -1, cv2.LINE_AA
        )

    @staticmethod
    def _cover_fit(pop_img: np.ndarray, total_w: int, total_h: Optional[int] = None) -> np.ndarray:
        """The photo scaled to fill the card's 16:9 box and cropped to it.

        Cover-fit (scale to fill the 16:9 box, then crop the
        overflow) rather than contain-fit — a contain-fit
        letterboxes any photo that isn't already 16:9, which
        reads as a solid bar of empty space above/below the
        photo. Cropping the overflow instead keeps the card
        fully filled at the cost of trimming the photo's edges,
        matching the "no black bar" look most photo cards use.
        """
        target_ratio = 16.0 / 9.0
        target_img_w = total_w
        target_img_h = total_h or int(target_img_w / target_ratio)
        src_h, src_w = pop_img.shape[:2]
        scale = max(target_img_w / src_w, target_img_h / src_h)
        # Rounded UP (never to nearest, never floored): rounding a
        # cover-fit's scaled size DOWN can undershoot the target box
        # by a pixel, leaving a thin sliver of whatever is behind
        # the photo (the card's own white background) visible along
        # its cropped edge instead of photo all the way to the edge.
        fit_w = max(1, math.ceil(src_w * scale))
        fit_h = max(1, math.ceil(src_h * scale))
        resized = cv2.resize(pop_img, (fit_w, fit_h))

        crop_x = max(0, (fit_w - target_img_w) // 2)
        crop_y = max(0, (fit_h - target_img_h) // 2)
        return resized[crop_y : crop_y + target_img_h, crop_x : crop_x + target_img_w]

    def _card_label_font(self, popup_info: Dict, is_beside: bool, card_scale: float, is_cover: bool, ph: int):
        """The caption's font: regular under the photo, bold and sized off the scrim zone for the cover style."""
        font_scale = (
            tuning.POPUP_LABEL_FONT_SCALE_BESIDE
            if is_beside
            else tuning.POPUP_LABEL_FONT_SCALE_CORNER
        )
        # Must match popup_card_geometry's own font_scale exactly
        # (that's what text_block_h/total_h were sized against) —
        # see its own comment on label_font_scale.
        font_scale *= float(CardStyle.from_popup(popup_info).label_font_scale)
        font_size = max(11, int(self.font_size * font_scale * card_scale))
        if is_cover:
            # Sized off the FIXED 1:4 scrim zone (ph // 5 — same
            # formula the scrim itself uses below), not off
            # font_size*multiplier — a flat multiplier ignored how
            # big the photo/card actually was, so a short label on
            # a small card could render far larger than its
            # reserved text zone could actually hold (clipping
            # into/past the photo instead of the intended bold-
            # but-contained title-card look).
            cover_scrim_h = max(1, ph // 5)
            return self._card_font(
                self.FONT_CANDIDATES_BOLD,
                max(self._LABEL_MIN_FONT_SIZE, int(cover_scrim_h * 0.55)),
            )
        # Regular, not bold — LINE Seed JP's regular weight reads
        # clearly enough at this size (unlike the old Kosugi Maru
        # default this used to be bumped to bold for), and matches
        # the smaller, lighter caption look under the photo.
        return self._card_font(self.FONT_CANDIDATES_REGULAR, font_size)

    def _card_body_canvas(
        self, popup_info: Dict, size: Tuple[int, int], box_x: int, box_y: int, total_w: int, total_h: int,
        is_cover: bool,
    ) -> Image.Image:
        """The card's own patch: its elevated shadow, tinted to the card's border color, and the rounded white card."""
        pil_canvas = Image.new("RGBA", size, (0, 0, 0, 0))

        # Border color is stored BGR (like every other color in
        # job_config.json's settings) — reversed here since this
        # canvas is later converted RGBA->BGR as a whole, the same
        # convention cards.py's mode_accent uses. Defaults to the
        # global card_border_color, but a caller can pass
        # "border_color" (e.g. matching this popup's own pin
        # color) so the card visually ties back to its pin — used
        # by the recap and flow-through cards, where several
        # differently-colored pins can be on screen at once.
        # Computed BEFORE the shadow below so the shadow can tint
        # to this same color instead of a flat neutral black.
        # `or` (not just a .get default) — a caller can legitimately
        # pass "border_color": None (e.g. a not-yet-"arrived" pin's
        # own color resolves to None — see pins.py's _pin_color),
        # and a plain dict .get(key, default) only falls back to
        # the default when the KEY is absent, not when it's present
        # with value None.
        border_color = known(LeaderStyle.from_popup(popup_info).border_color) or self.card_border_color
        border_rgba = tuple(reversed(border_color)) + (255,)

        # A softer, more pronounced "elevated card" shadow — wider
        # blur radius and padding, and offset further down than up
        # (light-from-above cue) so the card reads as genuinely
        # floating above the map rather than merely outlined
        # against it. Tinted to the card's own border color
        # (low alpha) rather than plain black, so the shadow
        # visually ties back to the same color as the border/pin
        # instead of reading as a generic drop-shadow.
        shadow_box = [
            box_x - 8,
            box_y - 6,
            box_x + total_w + 8,
            box_y + total_h + 18,
        ]
        # Neutral black for the cover style specifically — no
        # border to tie a colored shadow back to, and a colored
        # glow around an otherwise borderless full-bleed photo
        # read as a border that was never actually removed.
        shadow_rgba = (0, 0, 0, 60) if is_cover else border_rgba[:3] + (60,)
        # Blurred on a small canvas around the shadow, not the whole frame (most of the overview's time).
        m = 44
        sx0, sy0 = int(shadow_box[0]) - m, int(shadow_box[1]) - m
        small = Image.new("RGBA", (int(shadow_box[2]) - sx0 + m + 1, int(shadow_box[3]) - sy0 + m + 1), (0, 0, 0, 0))
        ImageDraw.Draw(small).rounded_rectangle(
            [shadow_box[0] - sx0, shadow_box[1] - sy0, shadow_box[2] - sx0, shadow_box[3] - sy0],
            radius=18, fill=shadow_rgba,
        )
        pil_canvas.paste(small.filter(ImageFilter.GaussianBlur(radius=17)), (sx0, sy0))
        draw = ImageDraw.Draw(pil_canvas)

        # PIL's rectangle coordinates are INCLUSIVE of the second
        # point, so [box_x, ..., box_x + total_w, ...] actually
        # fills total_w + 1 columns (and total_h + 1 rows) - one
        # pixel wider/taller than the photo below, which uses the
        # same -1 the mask does. That extra column/row of white
        # card showed as a thin white line along the photo's right
        # (and bottom) edge, since the photo never reached it.
        card_box = [box_x, box_y, box_x + total_w - 1, box_y + total_h - 1]
        draw.rounded_rectangle(
            card_box,
            radius=CARD_CORNER_RADIUS,
            fill=self.ui["card_bg"][:3] + (250,),
        )
        return pil_canvas

    @staticmethod
    def _photo_mask(pw: int, ph: int, caption_below: bool) -> Image.Image:
        """Transparent everywhere but the rounded photo shape.

        The mask used to start fully opaque (255), so drawing the rounded rectangle in 255 changed nothing and
        the photo was pasted square over the card's rounded top corners. Photo is full-bleed (flush to the card's
        left/right/top edges, no white margin) — its mask uses the SAME corner radius as the outer card so the
        photo's own rounded corners line up with the card's. With the name printed under it, the photo's bottom
        edge meets that white caption area, so only its top is rounded.
        """
        mask = Image.new("L", (pw, ph), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            [0, 0, pw - 1, ph - 1], radius=CARD_CORNER_RADIUS, fill=255,
            corners=(True, True, not caption_below, not caption_below),
        )
        return mask

    def _draw_cover_label(
        self, base_pil: Image.Image, draw: ImageDraw.ImageDraw, label_lines: List[str], label_font: Any,
        photo_x: int, photo_y: int, pw: int, ph: int, mask: Image.Image,
    ) -> None:
        """Overlaid in the top-left corner, directly on the photo — a dark gradient scrim (fading out
        top-to-bottom, not a solid box) sits behind the text just to keep it legible over any part of
        the image, rather than covering the photo with an opaque caption strip the way the default
        style does below it.

        The scrim zone is a FIXED 1:4 ratio of the photo's own height (not sized off the text
        content) — text : picture — so the split stays consistent across cards regardless of how
        much label text there is, and the text itself sits vertically CENTERED within that zone
        (equal top/bottom margin) rather than pinned to its own top edge, for a symmetric, balanced look.
        """
        line_gap = 4
        pad = 10
        text_h = (
            label_font.size * len(label_lines)
            + line_gap * (len(label_lines) - 1)
        )
        scrim_h = max(1, ph // 5)
        scrim = Image.new("RGBA", (pw, scrim_h), (0, 0, 0, 0))
        scrim_draw = ImageDraw.Draw(scrim)
        for gy in range(scrim_h):
            t = gy / max(1, scrim_h - 1)
            scrim_draw.line(
                [(0, gy), (pw, gy)], fill=(0, 0, 0, int(150 * (1 - t)))
            )
        # clipped to the photo's rounded corners, so the dark
        # gradient does not square them off again
        scrim.putalpha(ImageChops.multiply(
            scrim.getchannel("A"), mask.crop((0, 0, pw, scrim_h))
        ))
        base_pil.paste(scrim, (photo_x, photo_y), scrim)
        line_y = photo_y + max(pad, (scrim_h - text_h) // 2)
        for line in label_lines:
            draw.text(
                (photo_x + pad, line_y),
                line, font=label_font, fill=(255, 255, 255, 255),
            )
            line_y += label_font.size + line_gap

    def _draw_card_badge(self, base_pil: Image.Image, badge: Tuple[str, Tuple[int, int, int]], x: int, y: int, h: int) -> None:
        """The pin's own number (or S / E / +1) in its colour on the card's top-left corner, so a card that is too small
        to carry its name can still be matched to its pin. `badge` = (text, BGR colour)."""
        text, color = badge
        d = max(24, int(tuning.CARD_BADGE_PX * h / 1080))
        k = 4  # supersampled, then shrunk, for a smooth edge
        disc = Image.new("RGBA", (d * k, d * k), (0, 0, 0, 0))
        ImageDraw.Draw(disc).ellipse([0, 0, d * k - 1, d * k - 1], fill=(255, 255, 255, 255))
        ImageDraw.Draw(disc).ellipse([3 * k, 3 * k, d * k - 3 * k - 1, d * k - 3 * k - 1], fill=tuple(color[2::-1]) + (255,))
        font = self._card_font(self.FONT_CANDIDATES_BOLD, int(d * 0.68) * k)
        draw = ImageDraw.Draw(disc)
        text = drawable(text)
        while draw.textlength(text, font=font) > d * k * 0.74 and font.size > 8 * k:
            font = self._card_font(self.FONT_CANDIDATES_BOLD, font.size - k)
        box = draw.textbbox((0, 0), text, font=font)
        draw.text(((d * k - (box[2] - box[0])) / 2 - box[0], (d * k - (box[3] - box[1])) / 2 - box[1]),
                  text, font=font, fill=(255, 255, 255, 255))
        disc = disc.resize((d, d), Image.LANCZOS)
        base_pil.paste(disc, (int(x - d * tuning.CARD_BADGE_OUT), int(y - d * tuning.CARD_BADGE_OUT)), disc)

    def _draw_spot_label(
        self, base_pil: Image.Image, draw: ImageDraw.ImageDraw, lines: List[str], font: Any,
        photo_x: int, photo_y: int, pw: int, ph: int, mask: Image.Image, grown: float = 1.0, shade: int = 200,
        blur: float = 0.0,
    ) -> None:
        """The spotlight card's name: centred over a dark band at the foot of the photo (fading in above it).
        `grown` (0..1) scales the band's room with the text, which grows with the photo as one piece.
        `blur` (px) also blurs the photo under the band, and the text then sits low, placed by its ink."""
        line_h = int(font.size * 1.2)
        text_h = line_h * len(lines)
        band = min(ph, text_h + int(34 * grown))
        fade = min(ph - band, int(40 * grown))
        y = photo_y + ph - int(17 * grown) - text_h
        if blur:  # a font's line box leaves far more room under the glyphs than over them
            ink_top, ink_bottom = draw.textbbox((0, 0), lines[0], font=font)[1], draw.textbbox((0, 0), lines[-1], font=font)[3]
            y = photo_y + ph - tuning.CARD_NAME_BOTTOM_PAD_PX - line_h * (len(lines) - 1) - ink_bottom
            band = min(ph, photo_y + ph - y - ink_top + tuning.CARD_NAME_BOTTOM_PAD_PX)
            fade = min(ph - band, tuning.CARD_NAME_FADE_PX)
        top = ph - band - fade
        scrim = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        scrim_draw = ImageDraw.Draw(scrim)
        for gy in range(top, ph):
            k = min(1.0, (gy - top) / fade) if fade else 1.0
            scrim_draw.line([(0, gy), (pw, gy)], fill=(0, 0, 0, int(shade * k)))
        inside = mask.crop((0, 0, pw, ph))
        if blur:
            soft = base_pil.crop((photo_x, photo_y, photo_x + pw, photo_y + ph)).filter(ImageFilter.GaussianBlur(blur))
            ramp = scrim.getchannel("A").point(lambda a: min(255, a * 255 // max(1, shade)))
            base_pil.paste(soft, (photo_x, photo_y), ImageChops.multiply(ramp, inside))
        scrim.putalpha(ImageChops.multiply(scrim.getchannel("A"), inside))
        base_pil.paste(scrim, (photo_x, photo_y), scrim)
        for line in lines:
            x = photo_x + (pw - draw.textlength(line, font=font)) / 2
            draw.text((x + 1, y + 2), line, font=font, fill=(0, 0, 0, 160))
            draw.text((x, y), line, font=font, fill=(255, 255, 255, 255))
            y += line_h

    def _draw_caption_label(
        self, draw: ImageDraw.ImageDraw, label_lines: List[str], label_font: Any, box_x: int, total_w: int,
        line_y: float,
    ) -> None:
        """The label centred in the white strip under the photo."""
        line_gap = 4
        for line in label_lines:
            line_w = draw.textlength(line, font=label_font)
            draw.text(
                (box_x + (total_w - line_w) // 2, line_y),
                line, font=label_font, fill=self.ui["card_text"],
            )
            line_y += label_font.size + line_gap

    def _draw_photo_card(
        self, working_frame: np.ndarray, popup_info: Dict, pop_img: np.ndarray, box_x: int, box_y: int,
        total_w: int, total_h: int, is_beside: bool, card_scale: float,
    ) -> np.ndarray:
        """A photo card with its shadow and optional label, composited onto the card's own patch of the frame."""
        h, w = working_frame.shape[:2]
        pop_img = self._cover_fit(pop_img, total_w, total_h if known(CardStyle.from_popup(popup_info).name_w) and known(CardStyle.from_popup(popup_info).spot_label) else None)
        ph, pw = pop_img.shape[:2]

        label_text = popup_info.get("label")
        is_cover = str(popup_info["data"].get("image_display", "")).lower() == "cover"
        spot = bool(known(CardStyle.from_popup(popup_info).spot_label))  # the spotlight card: the name inside the photo, big
        is_cover = is_cover or spot
        font = self._card_label_font(popup_info, is_beside, card_scale, is_cover, ph)
        grown = 1.0  # how far the spotlight card is through its growth: the name and its band scale with the photo
        if spot:
            full = tuning.SPOTLIGHT_WIDTH_PX * (h / 1080.0) / self.BESIDE_CARD_BASE_W
            grown = max(0.05, min(1.0, card_scale / full))
            # a card that stays at its own size (walk) keeps a size a phone can read, whatever the card's
            size = tuning.CARD_NAME_FONT_PX if known(CardStyle.from_popup(popup_info).named_card) else tuning.SPOTLIGHT_FONT_PX * grown
            font = self._card_font(self.FONT_CANDIDATES_BOLD, max(9, int(size * h / 1080)))
        has_label = (
            RouteGeometryProcessor.is_real_label(label_text)
            and bool(popup_info.get("show_label", True))
        )
        if has_label and not is_cover and font.size < tuning.MIN_TEXT_PX:
            has_label = False  # same rule as _caption_block, so the drawn card matches its footprint

        # Composited on the card's own patch (the shadow's reach below), not the whole frame: a full-frame
        # canvas and two full-frame conversions per card per frame made each card cost ~28 ms.
        rx0, ry0 = max(0, box_x - 50), max(0, box_y - 48)
        rx1, ry1 = min(w, box_x + total_w + 51), min(h, box_y + total_h + 59)
        box_x, box_y = box_x - rx0, box_y - ry0
        pil_canvas = self._card_body_canvas(
            popup_info, (rx1 - rx0, ry1 - ry0), box_x, box_y, total_w, total_h, is_cover
        )

        base_pil = Image.fromarray(cv2.cvtColor(working_frame[ry0:ry1, rx0:rx1], cv2.COLOR_BGR2RGBA))
        base_pil.paste(pil_canvas, (0, 0), pil_canvas)

        pil_img = Image.fromarray(cv2.cvtColor(pop_img, cv2.COLOR_BGR2RGB))
        caption_below = has_label and not is_cover
        mask = self._photo_mask(pw, ph, caption_below)
        photo_x = box_x
        photo_y = box_y
        base_pil.paste(pil_img, (photo_x, photo_y), mask=mask)

        # No colored outline on any popup card — the photo is
        # full-bleed against the card's rounded edges, so a drawn
        # border would frame it like the old pip card instead of
        # reading as a clean, borderless photo card. (A stroke
        # outline was tried here — it didn't follow the photo's
        # own rounded corners cleanly, leaving a square-cornered
        # notch at the top instead of tracing the curve.)
        if has_label:
            draw_text_layer = ImageDraw.Draw(base_pil)
            if known(CardStyle.from_popup(popup_info).named_card):  # a name only a little too long shrinks to stay on one line
                name = drawable(label_text)
                width = draw_text_layer.textlength(name, font=font)
                floor = tuning.CARD_NAME_MIN_SHRINK
                breaks = _name_breaks(name) if is_japanese(name) else []
                if breaks and (pw - 20) < width * floor:  # two lines: the longer one has to fit whole
                    width = min(max(draw_text_layer.textlength(part, font=font) for part in (name[:i], name[i:]))
                                for i in breaks)
                    floor = 0.0
                fit = (pw - 20) / max(1.0, width)
                if floor <= fit < 1:
                    font = self._card_font(self.FONT_CANDIDATES_BOLD, int(font.size * fit))
            # Wraps to a second line (or shrinks the font, as a last
            # resort) rather than letting a long place name/address
            # run past the card's own edges — see _fit_label_caption.
            label_lines, label_font = self._fit_label_caption(
                draw_text_layer, label_text, font,
                self.FONT_CANDIDATES_BOLD if is_cover else self.FONT_CANDIDATES_REGULAR,
                max(1, (pw - 20) if is_cover else (total_w - 16)),
            )
            if spot:
                self._draw_spot_label(
                    base_pil, draw_text_layer, label_lines, label_font, photo_x, photo_y, pw, ph, mask, *((0.6, tuning.CARD_NAME_SHADE, tuning.CARD_NAME_BLUR_PX) if known(CardStyle.from_popup(popup_info).named_card) else (grown,)))
            elif is_cover:
                self._draw_cover_label(
                    base_pil, draw_text_layer, label_lines, label_font, photo_x, photo_y, pw, ph, mask
                )
            else:
                self._draw_caption_label(draw_text_layer, label_lines, label_font, box_x, total_w, photo_y + ph + 10)

        card_badge = known(CardStyle.from_popup(popup_info).card_badge)
        if card_badge:
            self._draw_card_badge(base_pil, card_badge, photo_x, photo_y, h)
        working_frame[ry0:ry1, rx0:rx1] = cv2.cvtColor(np.array(base_pil), cv2.COLOR_RGBA2BGR)
        return working_frame

    def _draw_popup(
        self, working_frame: np.ndarray, popup_info: Dict, image_path: str, line_only: bool, skip_line: bool,
    ) -> np.ndarray:
        """The leader line and/or card of one popup drawn onto `working_frame`; unchanged when its photo can't be read."""
        h, w = working_frame.shape[:2]
        pop_img = None if line_only else self.read_image_safe(image_path, copy=False)  # only resized below
        if (pop_img is not None and BadgeStyle.from_popup(popup_info).recap_line_color is ABSENT
                and known(CardState.from_popup(popup_info).leg_card, True)):
            pop_img = self.slide_to_card(popup_info["data"], pop_img)
        if not (line_only or pop_img is not None):
            return working_frame

        hud_corner = known(CardState.from_popup(popup_info).hud_corner)
        is_beside = hud_corner not in self.HUD_CORNERS
        card_scale = float(CardSpot.from_popup(popup_info).card_scale)
        box_x, box_y, total_w, total_h = self.popup_card_geometry(popup_info, w, h)

        if is_beside and known(LeaderStyle.from_popup(popup_info).draw_leader_line) and not skip_line:
            self._draw_leader_line(working_frame, popup_info, box_x, box_y, total_w, total_h)
        if line_only:
            return working_frame
        if CardStyle.from_popup(popup_info).is_pill_badge:
            return self._render_pill_badge(working_frame, popup_info, pop_img, box_x, box_y, total_w, total_h)
        return self._draw_photo_card(
            working_frame, popup_info, pop_img, box_x, box_y, total_w, total_h, is_beside, card_scale
        )

    def render_popup_box(
        self,
        target_frame: np.ndarray,
        popup_info: Dict,
        alpha: float = 1.0,
        line_only: bool = False,
        skip_line: bool = False,
    ) -> np.ndarray:
        if popup_info.get("waiting"):  # a walk card whose turn has not come: neither it nor its leader
            return target_frame
        return self._render_popup_box(target_frame, popup_info, alpha, line_only, skip_line)

    def _render_popup_box(
        self, target_frame: np.ndarray, popup_info: Dict, alpha: float, line_only: bool, skip_line: bool,
    ) -> np.ndarray:
        """`alpha` (0-1) fades the whole card — image, caption, leader
        line, shadow — as one unit by blending the fully-composited result
        back with `target_frame`, rather than needing every drawn piece to
        carry its own opacity.

        `line_only`/`skip_line` split the leader line from the card box
        itself, for callers that draw several cards on one frame at once
        (e.g. the end-of-video recap): drawing each card's line+box
        together, one popup at a time, lets a LATER popup's line cross
        over and render on top of an EARLIER popup's already-drawn card —
        since each render_popup_box call composites onto whatever's
        already on the frame. Calling with `line_only=True` for every
        popup first (drawing just the lines, cheaply — no image I/O),
        then `skip_line=True` for every popup afterward (drawing just the
        cards on top), guarantees every line sits behind every card
        regardless of draw order."""
        working_frame = target_frame.copy()
        image_path = popup_info["data"].get("popup_image")

        # [NOTE] [Animation] Missing/unreadable popup_image silently skips the entire card draw, returning the frame unchanged rather than raising or drawing a placeholder.
        if image_path and (line_only or os.path.exists(image_path)):
            working_frame = self._draw_popup(working_frame, popup_info, image_path, line_only, skip_line)

        if alpha < 1.0:
            working_frame = self._fade_to_base(working_frame, alpha, target_frame)
        return working_frame

