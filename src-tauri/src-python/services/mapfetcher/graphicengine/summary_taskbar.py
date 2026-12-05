"""The summary card in the taskbar flyout style."""

from typing import Dict, List, Optional, Tuple
import numpy as np
from PIL import Image, ImageDraw
from services import tuning


class TaskbarCard:
    """The summary card in the taskbar flyout style."""

    def __init__(self, owner) -> None:
        self.owner = owner

    def create_summary_card_taskbar(
        self,
        distance_km: float,
        duration_seconds: float,
        mode_breakdown: Optional[Dict[str, float]] = None,
        mode_duration: Optional[Dict[str, float]] = None,
        min_card_width: int = 260,
        title: Optional[str] = None,
        max_title_width: int = 420,
    ) -> np.ndarray:
        """Second summary-card template: a narrow vertical list styled like
        a Windows taskbar/notification flyout (icon-badge header row, then
        one label+value row per travel mode, ending in a Total row) rather
        than create_summary_card's wide horizontal pill/column layout.
        Sibling to create_summary_card, not a replacement for it — pick
        between the two via GraphicsEngine.summary_card_style (see
        tuning.DEFAULT_SUMMARY_CARD_STYLE / job_config.json's
        settings.summary_card_style) through render_summary_card, the
        shared dispatch point every call site should use instead of
        calling either template directly.

        Width is measured from the actual longest row (label + value text)
        rather than a fixed card_width — a fixed width let a long value
        string ("10.7 km · 3 hr 35 min") run past the card edge or
        collide with its own row's label/icon on the left.

        `title` overrides the default "taskbar_card_title" header text
        (e.g. a per-leg "{from} → {to}" route line instead of the trip-
        wide "旅の概要") — truncated with an ellipsis past
        `max_title_width` px so an unusually long pair of place names
        can't blow the whole card out to an awkward width."""
        # Same "skip the redundant Total column for a single mode" rule as
        # create_summary_card — a lone mode's own row already IS the total.
        rows = self.owner._summary_columns(distance_km, duration_seconds, mode_breakdown, mode_duration)

        # Light "white glass" flyout — same family as create_summary_card's
        # own light palette (this project's actual card theme) rather than
        # the dark mica look this template first shipped with.
        bg_color = self.owner.engine.ui["card_bg"]
        border_rgba = tuple(reversed(self.owner.engine.card_border_color)) + (255,)

        scale = 2
        font_header = self.owner.engine._load_font(self.owner.engine.FONT_CANDIDATES_BOLD, 22 * scale)
        # Bold, not regular — same reasoning as create_summary_card's own
        # font_label (see its comment): a mode label drawn in its own
        # accent color (rather than plain text-color gray) needs the extra
        # weight to stay legible against the card's light background,
        # especially for a pale accent like the walking mode's yellow.
        font_label = self.owner.engine._load_font(
            self.owner.engine.FONT_CANDIDATES_BOLD, tuning.SUMMARY_CARD_LABEL_FONT_SIZE * scale
        )
        font_value = self.owner.engine._load_font(
            self.owner.engine.FONT_CANDIDATES_BOLD, int(tuning.SUMMARY_CARD_LABEL_FONT_SIZE * 1.15) * scale
        )

        pad_x = 20 * scale
        header_h = 52 * scale
        row_h = 46 * scale
        icon_size = 22 * scale
        radius = 14 * scale
        badge_r = 9 * scale
        text_gap = 12 * scale
        # Minimum breathing room between a row's label (left) and its value
        # (right) — without this floor, a wide value could still be laid
        # out flush against a barely-clipped label at the card's own
        # measured minimum width.
        label_value_gap = 16 * scale

        row_texts, content_w_px = self._taskbar_row_texts(
            rows, font_label, font_value, pad_x + icon_size + text_gap, label_value_gap, pad_x
        )
        title_text, title_w = self._taskbar_title(title, max_title_width * scale, font_header)
        header_w_px = pad_x + badge_r * 2 + text_gap + title_w + pad_x
        card_w_px = max(min_card_width * scale, content_w_px, header_w_px)

        card_h_px = int(header_h + row_h * len(rows) + 14 * scale)
        canvas, draw = self.owner._rounded_card(
            card_w_px, card_h_px, radius, bg_color,
            border_rgba if self.owner.engine.card_border_thickness else None, max(1, self.owner.engine.card_border_thickness) * scale,
        )
        self._draw_taskbar_header(draw, title_text, font_header, pad_x, header_h, badge_r, text_gap, card_w_px, scale)
        self._draw_taskbar_rows(
            draw, row_texts, (font_label, font_value), (pad_x, header_h, row_h, icon_size, text_gap), card_w_px, scale
        )

        canvas = self.owner._add_card_shadow(canvas, radius, border_rgba[:3], scale)
        w_px = canvas.size[0] // scale
        h_px = canvas.size[1] // scale
        canvas = canvas.resize((w_px, h_px), Image.Resampling.LANCZOS)
        return np.array(canvas)[:, :, [2, 1, 0, 3]]

    def _taskbar_row_texts(
        self, rows: list, font_label, font_value, left: float, label_value_gap: float, pad_x: float,
    ) -> Tuple[List[Tuple[str, str, Tuple, str]], float]:
        """((label, "distance · duration", accent, mode) per row, the width the longest row needs)."""
        probe_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        row_texts: List[Tuple[str, str, Tuple, str]] = []
        content_w_px = 0.0
        for label, mode, dist, dur in rows:
            distance_str = f"{dist * 1000:.0f} m" if dist < 1 else f"{dist:.1f} km"
            dur_str = self.owner._format_duration_ja(dur) if dur > 0 else "--"
            value_str = f"{distance_str} · {dur_str}"
            col_accent = self.owner._mode_accent(mode)
            row_texts.append((label, value_str, col_accent, mode))
            label_w = probe_draw.textlength(label, font=font_label)
            value_w = probe_draw.textlength(value_str, font=font_value)
            row_w = left + label_w + label_value_gap + value_w + pad_x
            content_w_px = max(content_w_px, row_w)
        return row_texts, content_w_px

    def _taskbar_title(self, title: Optional[str], max_title_w_px: float, font_header) -> Tuple[str, float]:
        """(the header text, its width), cut with an ellipsis past `max_title_w_px`."""
        probe_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        title_text = title if title is not None else self.owner.engine.summary_card_labels["taskbar_card_title"]
        title_w = probe_draw.textlength(title_text, font=font_header)
        if title_w > max_title_w_px:
            while title_text and probe_draw.textlength(title_text + "…", font=font_header) > max_title_w_px:
                title_text = title_text[:-1]
            title_text += "…"
            title_w = probe_draw.textlength(title_text, font=font_header)
        return title_text, title_w

    def _draw_taskbar_header(
        self, draw, title_text: str, font_header, pad_x: int, header_h: int, badge_r: int, text_gap: int,
        card_w_px: float, scale: int,
    ) -> None:
        """Header: small route badge + title, like a notification's own app-icon-and-name row."""
        # BGR, like every other color in job_config.json's settings — reversed here since the canvas is
        # RGBA->BGR swapped as a whole at the end (same convention create_summary_card uses).
        accent = tuple(reversed(self.owner.engine.line_color)) + (255,)
        badge_cx, badge_cy = pad_x + badge_r, header_h / 2
        draw.ellipse(
            [badge_cx - badge_r, badge_cy - badge_r, badge_cx + badge_r, badge_cy + badge_r],
            fill=accent,
        )
        self.owner.engine.icons._draw_ruler_icon(draw, badge_cx, badge_cy, int(badge_r * 1.1), (255, 255, 255, 255))
        title_x = badge_cx + badge_r + text_gap
        header_ascent, _ = font_header.getmetrics()
        draw.text(
            (title_x, header_h / 2 - header_ascent / 2),
            title_text, font=font_header, fill=self.owner.engine.ui["card_text"],
        )
        draw.line(
            [(pad_x, header_h), (card_w_px - pad_x, header_h)],
            fill=self.owner.engine.ui["divider"], width=max(1, scale),
        )

    def _draw_taskbar_rows(self, draw, row_texts: list, fonts: tuple, sizes: tuple, card_w_px: float, scale: int) -> None:
        """One label + value row per mode, each in its accent color, with dividers between them."""
        font_label, font_value = fonts
        pad_x, header_h, row_h, icon_size, text_gap = sizes
        divider_color = self.owner.engine.ui["divider"]
        y = header_h
        for i, (label, value_str, col_accent, mode) in enumerate(row_texts):
            row_top = y
            row_cy = row_top + row_h / 2
            icon_cx = pad_x + icon_size / 2
            if mode == "total":
                self.owner.engine.icons._draw_total_icon(draw, icon_cx, row_cy, icon_size, col_accent)
            else:
                self.owner.engine.icons._draw_mode_icon(draw, mode, icon_cx, row_cy, icon_size, col_accent)

            text_x = pad_x + icon_size + text_gap
            label_ascent, _ = font_label.getmetrics()
            # Label text now shares its row's own accent color (same one
            # the icon and the route line for that mode use) rather than
            # a flat gray — a row's label previously didn't visually tie
            # back to its icon/line color at all, only the value did (and
            # only for the total row).
            draw.text(
                (text_x, row_cy - label_ascent / 2), label, font=font_label,
                fill=col_accent,
            )

            value_w = draw.textlength(value_str, font=font_value)
            value_ascent, _ = font_value.getmetrics()
            draw.text(
                (card_w_px - pad_x - value_w, row_cy - value_ascent / 2),
                value_str, font=font_value, fill=col_accent,
            )

            if i < len(row_texts) - 1:
                draw.line(
                    [(pad_x, row_top + row_h), (card_w_px - pad_x, row_top + row_h)],
                    fill=divider_color, width=max(1, scale),
                )
            y += row_h
