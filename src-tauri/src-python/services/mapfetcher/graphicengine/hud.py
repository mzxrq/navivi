"""The top bar, the stop-by / closed notices, the progress rail and the top banner (GraphicsEngine.hud)."""

from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from services import tuning, video_text

from .cards import _blend_card
from .glyphs import drawable


def rail_left(margin: int, notices: Sequence[Tuple[int, float]]) -> Optional[int]:
    """Where the progress rail starts: None (the margin) with no notice up, else NOTICE_RAIL_GAP right of the last
    one. `notices` is (right edge, opacity) left to right; the rail eases over as each fades in or out."""
    left = None
    for right, alpha in notices:
        if alpha <= 0:
            continue
        base = margin if left is None else left
        left = base + (right + tuning.NOTICE_RAIL_GAP - base) * min(1.0, alpha)
    return None if left is None else int(round(left))


class HudPainter:
    """The overview's on-screen furniture, drawn with a graphics engine's fonts and theme."""

    def __init__(self, engine) -> None:
        self.engine = engine

    def _stopby_notice_layout(self, w: int, h: int, kind: str = "stopby"):
        """Fonts, wrapped body lines and every box of the stop-by notice for
        a w x h frame: (scale, title_font, body_font, lines, ribbon box,
        body box). Shared by the drawing and by `stopby_notice_box`."""
        s = h / 1080.0
        margin = int(28 * s)
        title_font = self.engine._card_font(self.engine.FONT_CANDIDATES_BOLD, int(tuning.NOTICE_TITLE_FONT_PX * s))
        body_font = self.engine._card_font(self.engine.FONT_CANDIDATES_BOLD, int(tuning.NOTICE_BODY_FONT_PX * s))
        probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        icon_d = int(38 * s)
        text_x0 = int(22 * s) + icon_d + int(14 * s)
        # As wide as its longest line (so the given line breaks hold), within
        # a sensible range; anything longer still wraps.
        notice = video_text.current_labels()
        # equal_stopby_notices (themed videos): both banners take the larger one's size, so they sit level.
        kinds = ("stopby", "closed") if getattr(self, "equal_stopby_notices", False) else (kind,)
        longest = max(
            (probe.textlength(p, font=body_font)
             for k in kinds for p in notice[f"{k}_notice_body"].split(chr(10))),
            default=0,
        )
        title_w = int(max(probe.textlength(notice[f"{k}_notice_title"], font=title_font) for k in kinds))
        body_w = int(min(0.45 * w, max(title_w + 44 * s, text_x0 + longest + 24 * s)))
        text_w = body_w - text_x0 - int(20 * s)
        wrapped: Dict[str, List[str]] = {}
        for k in kinds:
            lines = wrapped[k] = []
            for paragraph in notice[f"{k}_notice_body"].split(chr(10)):
                line = ""
                # Words where the text has spaces, single characters for Japanese.
                units = [w + " " for w in paragraph.split(" ")] if " " in paragraph else list(paragraph)
                for ch in units:
                    if line and probe.textlength((line + ch).rstrip(), font=body_font) > text_w:
                        lines.append(line.rstrip())
                        line = ""
                    line += ch
                if line:
                    lines.append(line.rstrip())
        lines = wrapped[kind]
        line_h = int(body_font.size * 1.45)
        body_h = int(18 * s) * 2 + line_h * max(len(found) for found in wrapped.values())
        body_x0 = margin
        body_y1 = h - margin
        body_y0 = body_y1 - body_h
        ribbon_h = int(66 * s)
        ribbon_x0 = body_x0 - int(10 * s)
        ribbon_y1 = body_y0 + int(12 * s)  # overlaps the body card's top edge
        ribbon = (ribbon_x0, ribbon_y1 - ribbon_h, ribbon_x0 + title_w + int(44 * s), ribbon_y1)
        body = (body_x0, body_y0, body_x0 + body_w, body_y1)
        return s, title_font, body_font, lines, ribbon, body

    def stopby_notice_box(
        self, w: int, h: int, kind: str = "stopby", x_offset: int = 0, y_offset: int = 0,
    ) -> Tuple[int, int, int, int]:
        """(x0, y0, x1, y1) the notice covers, so cards can be kept off it. `x_offset` slides
        it right of the bottom-left corner, for a second notice beside the first; `y_offset`
        moves it down (negative: up), for a themed layout that places the banners elsewhere."""
        _, _, _, _, ribbon, body = self._stopby_notice_layout(w, h, kind)
        return (min(ribbon[0], body[0]) + x_offset, ribbon[1] + y_offset,
                max(ribbon[2], body[2]) + x_offset, body[3] + y_offset)

    def render_stopby_notice(
        self, frame: np.ndarray, alpha: float = 1.0,
        marker_color: Tuple[int, int, int] = tuning.STOPBY_PIN_COLOR, kind: str = "stopby",
        x_offset: int = 0, y_offset: int = 0,
    ) -> np.ndarray:
        """Bottom-left notice for the round stop-by markers: a ribbon with
        tuning.STOPBY_NOTICE_TITLE over a white rounded card with the marker
        itself and tuning.STOPBY_NOTICE_BODY (they are optional extras).
        `alpha` fades it as one unit. Colors are BGR, like the frame."""
        if alpha <= 0:
            return frame
        h, w = frame.shape[:2]
        # The notice is the same on every frame: drawn (with its blurred shadow) once, then only blended.
        key = (w, h, tuple(marker_color), kind, video_text.current_labels()[f"{kind}_notice_title"],
               getattr(self, "equal_stopby_notices", False), getattr(self, "stopby_notice_colors", None))
        cache = self.__dict__.setdefault("_stopby_notice_cache", {})
        if key not in cache:
            cache[key] = self._stopby_notice_sprite(w, h, marker_color, kind)
        (x0, y0), color, cover = cache[key]
        x0 = max(0, min(x0 + x_offset, w - cover.shape[1]))
        y0 = max(0, min(y0 + y_offset, h - cover.shape[0]))
        out = frame.copy()
        roi = out[y0:y0 + cover.shape[0], x0:x0 + cover.shape[1]].astype(np.float32)
        blended = color * float(alpha) + roi * (1.0 - cover * float(alpha))
        out[y0:y0 + cover.shape[0], x0:x0 + cover.shape[1]] = np.clip(blended + 0.5, 0, 255).astype(np.uint8)
        return out

    def _stopby_notice_layer(self, w: int, h: int, kind: str):
        """The notice's RGBA layer (soft shadow, body card with its text, titled ribbon) and where its marker goes:
        (layer, marker x, marker y, marker icon diameter, layout scale)."""
        s, title_font, body_font, lines, ribbon, body = self._stopby_notice_layout(w, h, kind)
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))

        # soft shadow under both cards
        shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        sd.rounded_rectangle([body[0] - 4, body[1] + 2, body[2] + 4, body[3] + 10],
                             radius=int(20 * s), fill=(0, 0, 0, 70))
        sd.rounded_rectangle([ribbon[0], ribbon[1] + 4, ribbon[2], ribbon[3] + 6],
                             radius=int(12 * s), fill=(0, 0, 0, 60))
        layer.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(radius=10 * s)))
        d = ImageDraw.Draw(layer)

        # body card (stopby_notice_colors: a dark themed video's surface and text)
        body_fill, text_fill = getattr(self, "stopby_notice_colors", None) or ((255, 255, 255, 245), (45, 45, 45, 255))
        d.rounded_rectangle(body, radius=int(16 * s), fill=body_fill)
        icon_d = int(38 * s)
        ix = body[0] + int(22 * s)
        iy = body[1] + int(18 * s) + int(body_font.size * 1.45 - icon_d) // 2 + int(4 * s)
        # The pin will be drawn via self.engine.draw.draw_marker on the BGR frame afterwards
        cx, cy = ix + icon_d / 2, iy + icon_d / 2
        tx = ix + icon_d + int(14 * s)
        ty = body[1] + int(18 * s) + int(4 * s)
        for line in lines:
            d.text((tx, ty), line, font=body_font, fill=text_fill)
            ty += int(body_font.size * 1.45)

        # ribbon: a banded title with a folded tail under its left end
        notice_title = video_text.current_labels()[f"{kind}_notice_title"]
        rgb = tuple(reversed(tuning.CLOSED_PIN_COLOR if kind == "closed" else tuning.STOPBY_NOTICE_RIBBON_COLOR))
        dark = tuple(int(c * 0.6) for c in rgb)
        fold = int(10 * s)
        d.polygon([(ribbon[0], ribbon[3]), (ribbon[0] + fold, ribbon[3]),
                   (ribbon[0] + fold, ribbon[3] + fold)], fill=dark + (255,))
        d.rounded_rectangle(ribbon, radius=int(10 * s), fill=rgb + (255,))
        tb = d.textbbox((0, 0), notice_title, font=title_font)
        d.text((ribbon[0] + int(22 * s), (ribbon[1] + ribbon[3]) // 2 - (tb[1] + tb[3]) // 2),
               notice_title, font=title_font, fill=(255, 255, 255, 255))
        return layer, cx, cy, icon_d, s

    def _stopby_notice_sprite(self, w: int, h: int, marker_color: Tuple[int, int, int], kind: str = "stopby"):
        """((x, y), premultiplied BGR, coverage 0..1) of the notice with its marker, cropped to what it covers."""
        layer, cx, cy, icon_d, s = self._stopby_notice_layer(w, h, kind)
        x0, y0, x1, y1 = layer.getbbox()
        rgba = np.asarray(layer.crop((x0, y0, x1, y1))).astype(np.float32)
        card_cover = rgba[:, :, 3:4] / 255.0
        card = rgba[:, :, 2::-1] * card_cover
        # The marker is opaque drawing on the BGR frame: drawn on black and on white, the difference is its coverage.
        marks = []
        for bg in (0, 255):
            plate = np.full((y1 - y0, x1 - x0, 3), bg, np.uint8)
            self.engine.draw.draw_marker(plate, int(cx) - x0, int(cy + icon_d / 2 - 2 * s) - y0,
                             number="×" if kind == "closed" else "+",  # the stop-by pins' "+N", for all of them
                             color=tuning.CLOSED_PIN_COLOR if kind == "closed" else marker_color,
                             is_circle=False, scale=s * 0.7)
            marks.append(plate.astype(np.float32))
        mark_cover = np.clip(1.0 - (marks[1] - marks[0]).mean(axis=2, keepdims=True) / 255.0, 0.0, 1.0)
        color = marks[0] + card * (1.0 - mark_cover)
        cover = 1.0 - (1.0 - card_cover) * (1.0 - mark_cover)
        return (x0, y0), color, cover

    def route_progress_rail_height(self, h: int) -> int:
        """How tall the bottom rail is, so a caller can keep its cards off it."""
        return int(round(h * 0.068))

    def _rail_geometry(self, w: int, h: int, margin: int, left: Optional[int] = None):
        """(rail height, cap diameter, bar top, bar height, left x, right x) of the bottom rail,
        shared by the track drawn per frame and the sprite of ticks and caps drawn once.
        `left` is where the rail starts (default: the margin)."""
        rail_h = self.route_progress_rail_height(h)
        cap_d = int(rail_h * 0.62)
        bar_h = max(4, int(rail_h * 0.16))
        bar_y = rail_h - cap_d // 2 - bar_h // 2  # the caps hang off the bar and still clear the edge
        return rail_h, cap_d, bar_y, bar_h, (margin if left is None else left) + cap_d // 2, w - margin - cap_d // 2

    def render_route_progress_rail(
        self, frame: np.ndarray, fraction: float,
        marks: Sequence[Tuple[float, str, Tuple[int, int, int]]],
        alpha: float = 1.0, margin: int = 32,
        mode: Optional[str] = None, frame_count: int = 0, left: Optional[int] = None,
    ) -> np.ndarray:
        """The whole route as one line across the foot of the frame: a tick per stop at its
        own share of the distance, the first and last behind their pin's glyph, and the
        trace's progress filled in from the left. `marks` is (fraction, glyph, BGR colour)
        per stop, in route order. The track and fill are drawn straight onto the frame (they
        change every frame); only the ticks and end caps are a cached sprite. `left` starts the
        rail further right (the course recap shrinks it beside the notices)."""
        if alpha <= 0 or not marks:
            return frame
        h, w = frame.shape[:2]
        if left is not None and w - margin - left < tuning.RAIL_MIN_WIDTH_PX * h / 1080:
            return frame  # no room right of the notices for its markers
        rail_h, _, bar_y, bar_h, x0, x1 = self._rail_geometry(w, h, margin, left)
        top = h - margin - rail_h
        y = top + bar_y

        out = frame.copy()
        # self.engine.ui holds RGB (it is mostly drawn through PIL); cv2 wants BGR.
        track = tuple(int(c) for c in reversed(self.engine.ui["divider"][:3]))
        fill = tuple(int(c) for c in reversed(self.engine.ui["pill_bg"][:3]))
        cv2.rectangle(out, (x0, y), (x1, y + bar_h), track, -1, cv2.LINE_AA)
        end = x0 + int(round((x1 - x0) * min(1.0, max(0.0, fraction))))
        if end > x0:
            cv2.rectangle(out, (x0, y), (end, y + bar_h), fill, -1, cv2.LINE_AA)

        # The traveler rides the head of the fill, shrunk to the rail: the same walker,
        # ferry or vehicle as on the map, so the two read as one journey.
        if mode and end > x0:
            icon = self.engine.sprites.transport_icon_sprite(frame_count, 0.0, mode, int(rail_h * 0.62))
            if icon is not None:
                self.engine.sprites.blit_sprite(out, icon, (icon.shape[1] // 2, icon.shape[0]), end, y + 1)

        sprite = self._progress_rail_sprite(w, h, tuple(marks), margin, left)
        roi = out[top:top + sprite.shape[0], 0:w].astype(np.float32)
        a = sprite[:, :, 3:].astype(np.float32) / 255.0
        out[top:top + sprite.shape[0], 0:w] = np.clip(
            sprite[:, :, :3].astype(np.float32) * a + roi * (1 - a) + 0.5, 0, 255).astype(np.uint8)
        # One fade for the whole rail, track and ticks together.
        return out if alpha >= 1.0 else cv2.addWeighted(out, alpha, frame, 1.0 - alpha, 0.0)

    def _progress_rail_sprite(
        self, w: int, h: int,
        marks: Tuple[Tuple[float, str, Tuple[int, int, int]], ...], margin: int,
        left: Optional[int] = None,
    ) -> np.ndarray:
        """BGRA strip of the rail's ticks and its two end caps (everything that never moves)."""
        cache = self.__dict__.setdefault("_progress_rails", {})
        key = (w, h, marks, margin, left, self.engine.theme)
        if key in cache:
            return cache[key]
        rail_h, cap_d, bar_y, bar_h, x0, x1 = self._rail_geometry(w, h, margin, left)

        scale = 2
        canvas = Image.new("RGBA", (w * scale, rail_h * scale), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        font = self.engine._card_font(self.engine.FONT_CANDIDATES_BOLD, max(9, int(cap_d * 0.52)) * scale)
        small = self.engine._card_font(self.engine.FONT_CANDIDATES_BOLD, max(9, int(rail_h * 0.26)) * scale)
        label_h = sum(small.getmetrics())
        tick_top = label_h + int(3 * scale)
        cy = (bar_y + bar_h / 2) * scale
        # Two stops a few metres apart put their ticks all but on top of each other, so a
        # number that would land on the one before it slides right until it clears: the tick
        # stays at its true distance, only the number moves.
        last_right = -1e9
        gap = int(4 * scale)
        for i, (f, glyph, color) in enumerate(marks):
            x = (x0 + (x1 - x0) * min(1.0, max(0.0, f))) * scale
            rgb = tuple(int(c) for c in reversed(color[:3]))  # the caller passes BGR, PIL wants RGB
            if i in (0, len(marks) - 1):
                r = cap_d * scale / 2
                draw.ellipse([x - r, cy - r, x + r, cy + r], fill=rgb + (255,))
                tw = draw.textlength(glyph, font=font)
                draw.text((x - tw / 2, cy - font.size * 0.62), glyph, font=font, fill=self.engine.ui["pill_text"])
                last_right = max(last_right, x + r)
                continue
            tw = max(1, int(2.5 * scale))
            draw.rectangle([x - tw / 2, tick_top, x + tw / 2, bar_y * scale], fill=rgb + (235,))
            if not glyph:
                continue
            lw = draw.textlength(glyph, font=small)
            lx = max(x - lw / 2, last_right + gap)
            if lx + lw > w * scale:
                continue
            draw.text((lx, 0), glyph, font=small, fill=rgb + (255,))
            last_right = lx + lw
        strip = np.array(canvas.resize((w, rail_h), Image.LANCZOS))[:, :, [2, 1, 0, 3]]
        if len(cache) >= self._HUD_PANEL_CACHE_MAX:
            cache.clear()
        cache[key] = strip
        return strip

    def top_banner_width(self, text: str, font_px: int = 22) -> int:
        """Width in px of the pill render_top_banner draws for `text`."""
        text = drawable(text)
        scale = 2
        font = self.engine._card_font(self.engine.FONT_CANDIDATES_BOLD, font_px * scale)
        bbox = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textbbox((0, 0), text, font=font)
        return (bbox[2] - bbox[0] + int(28 * font_px / 22) * scale * 2) // scale

    def _top_banner_card(self, text: str, font_px: int) -> np.ndarray:
        """The banner's pill as a finished BGRA card sized to fit `text` (supersampled, then downscaled)."""
        scale = 2  # supersampled for antialiased text/corners, then downscaled
        font = self.engine._card_font(self.engine.FONT_CANDIDATES_BOLD, font_px * scale)
        measure = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        bbox = measure.textbbox((0, 0), text, font=font)
        text_w, text_h = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad = font_px / 22
        pad_x, pad_y = int(28 * pad) * scale, int(14 * pad) * scale
        card_w, card_h = text_w + pad_x * 2, text_h + pad_y * 2

        canvas = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle(
            [0, 0, card_w, card_h], radius=14 * scale, fill=self.engine.ui["pill_bg"],
            outline=self.engine.ui["divider"], width=max(1, scale),
        )
        # Same ground as the leg HUD's #hud-banner: pill_bg is the accent color itself now, so the text
        # is the theme's pill_text (white), not tuning.ACCENT_COLOR -- that would be invisible on itself.
        draw.text((pad_x - bbox[0], pad_y - bbox[1]), text, font=font, fill=self.engine.ui["pill_text"])
        canvas = canvas.resize((max(1, card_w // scale), max(1, card_h // scale)), Image.LANCZOS)
        return np.array(canvas)[:, :, [2, 1, 0, 3]]

    def render_top_banner(
        self, frame: np.ndarray, text: str, alpha: float = 1.0, top_margin: int = 30, font_px: int = 22,
        align: str = "center", left_margin: int = 32,
    ) -> np.ndarray:
        """A dark rounded-pill caption centered near the top of the frame —
        the OpenCV/PIL equivalent of pydeckrecorder.pedestrian's own CSS HUD
        banner (same dark pill + bold white text), for the 2D
        spatial_renderer overview's dynamic "next stop" caption. Sized to
        fit `text` exactly (plus padding) rather than a fixed card_size,
        since the destination label's length varies waypoint to waypoint.
        `alpha` fades the whole pill (not just its own soft edges) the same
        way composite_card_on_frame's own `alpha` does for popup/summary
        cards, for a consistent fade in/out. `align="left"` docks it `left_margin` px from the left edge."""
        if not text:
            return frame

        card_bgra = self._top_banner_card(drawable(text), font_px)
        ch, cw = card_bgra.shape[:2]
        h, w = frame.shape[:2]
        x0 = max(0, left_margin) if align == "left" else max(0, (w - cw) // 2)
        y0 = max(0, top_margin)
        cw = min(cw, w - x0)
        ch = min(ch, h - y0)
        if cw <= 0 or ch <= 0:
            return frame
        card_bgra = card_bgra[:ch, :cw]

        out = frame.copy()
        _blend_card(out, card_bgra, x0, y0, alpha)
        return out

    # --- Overview HUD -------------------------------------------------------
    # The persistent corner panels of the 2D overview, the same in every style:
    # the project's title on the left; what is left of the route over the whole
    # route on the right. Accent ground / white text, the same pill as
    # render_top_banner, so the HUD reads as part of the video's palette rather
    # than a neutral card. Drawn on every frame, so finished panels are
    # memoized on their own text (which only changes a few times a second).
    _HUD_PANEL_CACHE_MAX = 512

    _HUD_SCALE = 1.5  # the panels were too small to read on a 1080p frame

    def _hud_panel(self, rows: Tuple[Tuple[str, int, bool], ...]) -> Optional[Image.Image]:
        """One rounded accent panel: `rows` of (text, font_px, dim)."""
        rows = tuple(r for r in rows if r[0])
        if not rows:
            return None
        cache = self.__dict__.setdefault("_hud_panels", {})
        key = (rows, self.engine.theme)
        if key in cache:
            return cache[key]

        scale = 2
        k = scale * self._HUD_SCALE
        pad_x, pad_y, gap = int(18 * k), int(11 * k), int(7 * k)
        measure = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        laid = []
        for text, font_px, dim in rows:
            font = self.engine._card_font(self.engine.FONT_CANDIDATES_BOLD, font_px * scale)
            laid.append((drawable(text), font, measure.textbbox((0, 0), drawable(text), font=font), dim))
        text_w = max(b[2] - b[0] for _, _, b, _ in laid)
        text_h = sum(b[3] - b[1] for _, _, b, _ in laid) + gap * (len(laid) - 1)
        card_w = text_w + pad_x * 2
        card_h = text_h + pad_y * 2

        canvas = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle([0, 0, card_w, card_h], radius=14 * scale, fill=self.engine.ui["pill_bg"])
        bright = self.engine.ui["pill_text"]
        dimmed = (*bright[:3], 175)
        y = pad_y
        for text, font, bbox, dim in laid:
            draw.text((pad_x - bbox[0], y - bbox[1]), text, font=font, fill=dimmed if dim else bright)
            y += bbox[3] - bbox[1] + gap
        canvas = canvas.resize((max(1, card_w // scale), max(1, card_h // scale)), Image.LANCZOS)
        if len(cache) >= self._HUD_PANEL_CACHE_MAX:
            cache.clear()
        cache[key] = canvas
        return canvas

    def overview_hud_panels(
        self, frame_w: int, title: Optional[str] = None,
        remaining_km: Optional[float] = None, remaining_seconds: Optional[float] = None,
        total_km: Optional[float] = None, total_seconds: Optional[float] = None,
    ) -> Tuple[Optional[Image.Image], Optional[Image.Image]]:
        """(left, right) panels of the top bar, None where there is nothing to say. A title too long for
        OVERVIEW_HUD_TITLE_MAX_WIDTH of the frame is cut short with an ellipsis."""
        labels = getattr(self.engine, "summary_card_labels", None) or video_text.current_labels()
        title = (title or "").strip()
        left = self._hud_panel(((title, tuning.MIN_TEXT_PX, False),))
        keep = len(title)
        while left is not None and left.size[0] > frame_w * tuning.OVERVIEW_HUD_TITLE_MAX_WIDTH and keep > 1:
            keep -= 1
            left = self._hud_panel(((title[:keep].rstrip() + "…", tuning.MIN_TEXT_PX, False),))

        rows = []
        for key, km, seconds in (("overview_remaining_hud", remaining_km, remaining_seconds),
                                 ("overview_total_hud", total_km, total_seconds)):
            if km is None or seconds is None:
                continue
            distance = f"{km * 1000:.0f} m" if km < 1 else f"{km:.1f} km"
            # nothing left is "0 min": _format_duration_ja never says less than 1 second
            duration = (self.engine.summary._format_duration_ja(seconds) if seconds > 0
                        else labels["duration_minutes"].format(m=0))
            rows.append((labels[key].format(distance=distance, duration=duration), tuning.MIN_TEXT_PX, False))
        return left, self._hud_panel(tuple(rows))

    def render_overview_hud(
        self, frame: np.ndarray, title: Optional[str] = None,
        remaining_km: Optional[float] = None, remaining_seconds: Optional[float] = None,
        total_km: Optional[float] = None, total_seconds: Optional[float] = None,
        alpha: float = 1.0, top_margin: int = 20, side_margin: int = 32,
    ) -> np.ndarray:
        """The overview's persistent top bar (see overview_hud_panels), drawn onto `frame`."""
        left, right = self.overview_hud_panels(
            frame.shape[1], title, remaining_km, remaining_seconds, total_km, total_seconds)

        for canvas, from_left in ((left, True), (right, False)):
            if canvas is None:
                continue
            frame = self._composite_pill(
                frame, canvas, alpha, y_from_top=top_margin,
                **({"x_from_left": side_margin} if from_left else {"x_from_right": side_margin}),
            )
        return frame

    @staticmethod
    def _composite_pill(
        frame: np.ndarray, canvas: Image.Image, alpha: float,
        x_from_right: Optional[int] = None, x_from_left: Optional[int] = None,
        y_from_top: Optional[int] = None, y_from_bottom: Optional[int] = None,
    ) -> np.ndarray:
        """Shared alpha-composite of a finished RGBA PIL pill onto `frame`,
        anchored by whichever edge margin the caller gives (render_top_banner
        duplicates this inline for its own center/left anchoring; this is
        the edge-anchored case the new HUD chips share)."""
        card_bgra = np.array(canvas)[:, :, [2, 1, 0, 3]]
        ch, cw = card_bgra.shape[:2]
        h, w = frame.shape[:2]
        x0 = (w - x_from_right - cw) if x_from_right is not None else (x_from_left or 0)
        y0 = (h - y_from_bottom - ch) if y_from_bottom is not None else (y_from_top or 0)
        x0, y0 = max(0, x0), max(0, y0)
        cw, ch = min(cw, w - x0), min(ch, h - y0)
        if cw <= 0 or ch <= 0:
            return frame
        card_bgra = card_bgra[:ch, :cw]
        out = frame.copy()
        _blend_card(out, card_bgra, x0, y0, alpha)
        return out
