"""Cinematic pause overlay and popup/HUD card rendering (GraphicsEngine.cards)."""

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
    ABSENT, BadgeStyle, CardSpot, CardState, CardStyle, LeaderStyle, known,
)

from .glyphs import drawable
from .leader import CARD_CORNER_RADIUS, draw_leader_line
from .pill_badge import render_pill_badge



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


class CardPainter:
    """The photo cards (and pill badges) of a frame, drawn with a graphics engine's fonts, theme and image cache."""

    def __init__(self, engine) -> None:
        self.engine = engine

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
        if has_label and self.engine.font_size * tuning.POPUP_LABEL_FONT_SCALE_BESIDE * card_scale < tuning.MIN_TEXT_PX:
            has_label = False  # too small to read on a phone: the card carries its photo only
        if has_label:
            font_size = max(
                11, int(self.engine.font_size * tuning.POPUP_LABEL_FONT_SCALE_BESIDE * card_scale)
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
            font = self.engine._card_font(font_candidates, size)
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
            font = self.engine._card_font(self.engine.FONT_CANDIDATES_REGULAR, font_size)
            label_lines, font = self._fit_label_caption(
                probe_draw, popup_info["label"], font,
                self.engine.FONT_CANDIDATES_REGULAR, max(1, total_w - 16),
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
        font = self.engine._card_font(self.engine.FONT_CANDIDATES_BOLD, int(tuning.CARD_NAME_FONT_PX * h / 1080))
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
        is_beside = hud_corner not in self.engine.HUD_CORNERS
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
        font_size = max(11, int(self.engine.font_size * font_scale * card_scale))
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
            box_x, box_y = self.engine._hud_corner_box(hud_corner, w, h, total_w, total_h)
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
        font_size = max(11, int(self.engine.font_size * font_scale * card_scale))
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
            return self.engine._card_font(
                self.engine.FONT_CANDIDATES_BOLD,
                max(self._LABEL_MIN_FONT_SIZE, int(cover_scrim_h * 0.55)),
            )
        # Regular, not bold — LINE Seed JP's regular weight reads
        # clearly enough at this size (unlike the old Kosugi Maru
        # default this used to be bumped to bold for), and matches
        # the smaller, lighter caption look under the photo.
        return self.engine._card_font(self.engine.FONT_CANDIDATES_REGULAR, font_size)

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
        # own color resolves to None — see PinPainter.color),
        # and a plain dict .get(key, default) only falls back to
        # the default when the KEY is absent, not when it's present
        # with value None.
        border_color = known(LeaderStyle.from_popup(popup_info).border_color) or self.engine.card_border_color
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
            fill=self.engine.ui["card_bg"][:3] + (250,),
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
        font = self.engine._card_font(self.engine.FONT_CANDIDATES_BOLD, int(d * 0.68) * k)
        draw = ImageDraw.Draw(disc)
        text = drawable(text)
        while draw.textlength(text, font=font) > d * k * 0.74 and font.size > 8 * k:
            font = self.engine._card_font(self.engine.FONT_CANDIDATES_BOLD, font.size - k)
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
                line, font=label_font, fill=self.engine.ui["card_text"],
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
            font = self.engine._card_font(self.engine.FONT_CANDIDATES_BOLD, max(9, int(size * h / 1080)))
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
                    font = self.engine._card_font(self.engine.FONT_CANDIDATES_BOLD, int(font.size * fit))
            # Wraps to a second line (or shrinks the font, as a last
            # resort) rather than letting a long place name/address
            # run past the card's own edges — see _fit_label_caption.
            label_lines, label_font = self._fit_label_caption(
                draw_text_layer, label_text, font,
                self.engine.FONT_CANDIDATES_BOLD if is_cover else self.engine.FONT_CANDIDATES_REGULAR,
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
        pop_img = None if line_only else self.engine.read_image_safe(image_path, copy=False)  # only resized below
        if (pop_img is not None and BadgeStyle.from_popup(popup_info).recap_line_color is ABSENT
                and known(CardState.from_popup(popup_info).leg_card, True)):
            pop_img = self.slide_to_card(popup_info["data"], pop_img)
        if not (line_only or pop_img is not None):
            return working_frame

        hud_corner = known(CardState.from_popup(popup_info).hud_corner)
        is_beside = hud_corner not in self.engine.HUD_CORNERS
        card_scale = float(CardSpot.from_popup(popup_info).card_scale)
        box_x, box_y, total_w, total_h = self.popup_card_geometry(popup_info, w, h)

        if is_beside and known(LeaderStyle.from_popup(popup_info).draw_leader_line) and not skip_line:
            draw_leader_line(working_frame, popup_info, box_x, box_y, total_w, total_h)
        if line_only:
            return working_frame
        if CardStyle.from_popup(popup_info).is_pill_badge:
            return render_pill_badge(self, working_frame, popup_info, pop_img, box_x, box_y, total_w, total_h)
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
