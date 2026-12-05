"""The summary card drawn as columns, or as discs and chips."""

from typing import Dict, Optional, Tuple
import numpy as np
from PIL import Image, ImageDraw
from services import tuning, video_text
from services.mapfetcher.graphicengine.summary_format import _fmt_distance


class ColumnCards:
    """The summary card drawn as columns, or as discs and chips."""

    def __init__(self, owner) -> None:
        self.owner = owner

    def _columns_spec(
        self, distance_km: float, duration_seconds: float, mode_breakdown: Optional[Dict[str, float]],
        mode_duration: Optional[Dict[str, float]], total_dist: float, total_dur: float, banner_theme: bool,
        remaining: bool = False,
    ) -> list:
        """(label, mode, distance, duration, color) per column of the columns card: one per mode plus a Total
        when there is more than one, a lone mode with its own total, or just the distance without a breakdown.
        `remaining`: the Total column is what is LEFT of the trip (a leg's card), labelled remaining_label."""
        mode_duration = mode_duration or {}
        multi_mode = bool(mode_breakdown) and len(mode_breakdown) > 1
        total_label = self.owner.engine.summary_card_labels.get(
            "remaining_label" if remaining else "total_label") or self.owner.engine.summary_card_labels["total_label"]
        if multi_mode:
            columns = [
                (self.owner._mode_name_ja(mode), mode, dist, mode_duration.get(mode, 0.0), self.owner._mode_accent(mode))
                for mode, dist in sorted(mode_breakdown.items(), key=lambda kv: -kv[1])
            ]
            columns.append((
                total_label, "total", total_dist, total_dur,
                self.owner.engine.ui["card_text"],
            ))
        elif mode_breakdown and len(mode_breakdown) == 1:
            # The total is shown even when it repeats the one mode (user's choice).
            (single_mode,) = mode_breakdown.keys()
            columns = [
                (
                    self.owner._mode_name_ja(single_mode), single_mode, distance_km, duration_seconds,
                    self.owner._mode_accent(single_mode),
                ),
                (
                    total_label, "total", total_dist, total_dur,
                    self.owner.engine.ui["card_text"],
                ),
            ]
        else:
            columns = [(
                self.owner.engine.summary_card_labels["distance_label"], "walking", distance_km, duration_seconds,
                self.owner.engine.ui["card_text"],
            )]

        if banner_theme:
            bright = self.owner.engine.ui["pill_text"]
            columns = [(lab, mode, d, t, bright) for lab, mode, d, t, _ in columns]
        return columns

    def _draw_stat_column(
        self, draw, i: int, row: tuple, col_w: float, card_h_px: int, scale: int, fonts: tuple, metrics: tuple,
        divider_color,
    ) -> None:
        """One column of the columns card: divider, the mode icon and the clock icon on one vertical line,
        then label, distance and time sharing one left edge."""
        label_text, mode, dist_s, dur_s, color, _text_w = row
        font_label, font_value, font_time = fonts
        (label_ascent, time_ascent, line_gap, row_gap, group_h, icon_size, clock_icon_size, time_row_h,
         icon_col_w, icon_col_gap, col_pad_x, margin_y) = metrics
        col_x0 = col_w * i + col_pad_x
        if i > 0:
            x_div = col_w * i
            draw.line(
                [(x_div, 18 * scale), (x_div, card_h_px - 18 * scale)],
                fill=divider_color, width=2 * scale,
            )

        icon_fn = (
            self.owner.engine.icons._draw_total_icon if mode == "total"
            else (lambda d, cx, cy, sz, col, m=mode: self.owner.engine.icons._draw_mode_icon(d, m, cx, cy, sz, col))
        )
        icon_cx = col_x0 + icon_col_w / 2  # both icons share this x - vertical alignment
        # Mode icon, centered on the label/value pair's own height.
        icon_fn(draw, icon_cx, margin_y + group_h / 2, icon_size, color)
        # Clock icon, directly below it, centered on the time line's
        # height - same icon_cx, so the two icons line up vertically.
        time_y = margin_y + group_h + row_gap
        self.owner._draw_clock_icon(draw, icon_cx, time_y + time_row_h / 2, clock_icon_size, color)

        # Text column: one shared left edge for every line, including
        # the time line - no icon glued to it here anymore.
        text_x = col_x0 + icon_col_w + icon_col_gap
        y = margin_y
        draw.text((text_x, y), label_text, font=font_label, fill=color)
        y += label_ascent + line_gap
        draw.text((text_x, y), dist_s, font=font_value, fill=color)
        draw.text(
            (text_x, time_y + (time_row_h - time_ascent) / 2), dur_s, font=font_time, fill=color,
        )

    def create_summary_card_columns(
        self,
        distance_km: float,
        duration_seconds: float,
        mode_breakdown: Optional[Dict[str, float]] = None,
        mode_duration: Optional[Dict[str, float]] = None,
        out_scale: float = 1.0,
        total_km: Optional[float] = None,
        total_seconds: Optional[float] = None,
        banner_theme: bool = False,
    ) -> np.ndarray:
        """Fourth summary-card template: still split into columns like
        create_summary_card's own multi-column layout, colored per mode like
        create_summary_card_stacked. Each mode-column is itself two columns
        (the user's own sketch, refined over four rounds): a fixed-width
        icon column on the left holding BOTH icons — the mode icon on top
        (sized to span the label+value pair beside it) and the clock icon
        below it, each horizontally centered on the SAME vertical line so
        the two icons align — then a text column on the right where the
        label, value and time all share one left edge (the time line is
        just its own text now, no icon glued to it — that icon lives in the
        icon column instead). Weights differ per line: label Regular, value
        ExtraBold, time Bold (tuning.SUMMARY_CARD_LABEL_FONT_SIZE/
        VALUE_FONT_SIZE size the label/value; time reuses the label size).
        A single mode (or no breakdown at all) is one column, no dividers,
        in plain text color; more than one mode gets one column per mode
        plus a Total column, colored via _mode_accent / self.owner.engine.ui["card_text"]
        — same reasoning create_summary_card's own single-vs-multi split
        uses. `total_km`/`total_seconds` override the Total column (a leg's
        card shows the whole trip still ahead there).

        `banner_theme`: the card as one more of the overview's accent pills — accent ground,
        cream content, the headline's own corner — for a frame where it sits beside the
        headline and the totals chip rather than alone in a corner of the map. The per-mode
        accents go with it: a blue ferry on an accent ground fights the ground."""
        scale = 2
        total_dist = distance_km if total_km is None else total_km
        total_dur = duration_seconds if total_seconds is None else total_seconds
        font_label, font_value, font_time = self._columns_fonts(scale)
        columns = self._columns_spec(
            distance_km, duration_seconds, mode_breakdown, mode_duration, total_dist, total_dur, banner_theme,
            remaining=total_km is not None,  # a leg's card: its "total" is the trip still ahead
        )

        label_ascent, _ = font_label.getmetrics()
        value_ascent, _ = font_value.getmetrics()
        time_ascent, _ = font_time.getmetrics()
        line_gap = 6 * scale
        row_gap = 10 * scale  # between the label/value pair and the time line
        group_h = label_ascent + line_gap + value_ascent  # the mode icon spans exactly this
        icon_size = group_h
        clock_icon_size = label_ascent  # matches the label line's own height
        time_row_h = max(clock_icon_size, time_ascent)
        content_h = group_h + row_gap + time_row_h
        icon_col_w = icon_size  # widest of the two icons - both center on this column
        icon_col_gap = 14 * scale
        col_pad_x = 26 * scale
        margin_y = 22 * scale
        border_rgba = tuple(reversed(self.owner.engine.card_border_color)) + (255,)

        rows, fixed_text_w = self._column_rows(columns, font_label, font_value, font_time)
        col_w = icon_col_w + icon_col_gap + max(fixed_text_w, *(r[5] for r in rows)) + col_pad_x * 2
        card_w_px = int(col_w * len(rows))
        card_h_px = int(content_h + margin_y * 2)

        card_radius_px = (10 if banner_theme else 18) * scale
        canvas = self._paint_columns_card(
            rows, (card_w_px, card_h_px, card_radius_px, col_w, scale), (font_label, font_value, font_time),
            (label_ascent, time_ascent, line_gap, row_gap, group_h, icon_size, clock_icon_size, time_row_h,
             icon_col_w, icon_col_gap, col_pad_x, margin_y),
            banner_theme, border_rgba,
        )

        canvas = self.owner._add_card_shadow(
            canvas, card_radius_px,
            self.owner.engine.ui["pill_bg"][:3] if banner_theme else border_rgba[:3], scale,
        )
        w, h = round(canvas.size[0] * out_scale / scale), round(canvas.size[1] * out_scale / scale)
        canvas = canvas.resize((w, h), Image.Resampling.LANCZOS)
        return np.array(canvas)[:, :, [2, 1, 0, 3]]

    def create_summary_card_circles(
        self,
        distance_km: float,
        duration_seconds: float,
        mode_breakdown: Optional[Dict[str, float]] = None,
        mode_duration: Optional[Dict[str, float]] = None,
        out_scale: float = 1.0,
        total_km: Optional[float] = None,
        total_seconds: Optional[float] = None,
    ) -> np.ndarray:
        """Fifth summary-card template: no card behind it at all. One disc per travel mode
        holding that mode's icon, and under each disc two chips, its distance and its time,
        with the whole trip's own disc last. For a frame whose corners are already accent
        pills (the headline, the totals chip): a sixth panel there would be one too many, and
        these discs read as part of the map instead."""
        scale = 2
        total_dist = distance_km if total_km is None else total_km
        total_dur = duration_seconds if total_seconds is None else total_seconds
        font = self.owner.engine._load_font(
            self.owner.engine.FONT_CANDIDATES_BOLD, tuning.SUMMARY_CARD_LABEL_FONT_SIZE * scale
        )
        mode_duration = mode_duration or {}
        columns = [
            (mode, dist, mode_duration.get(mode, 0.0))
            for mode, dist in sorted((mode_breakdown or {}).items(), key=lambda kv: -kv[1])
        ]
        columns.append(("total", total_dist, total_dur))

        disc_d = 112 * scale
        chip_h = 38 * scale
        chip_pad_x = 14 * scale
        chip_gap = 7 * scale
        disc_gap = 13 * scale
        col_gap = 26 * scale
        probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))

        rows = []  # (mode, [chip texts], column width)
        for mode, dist, dur in columns:
            chips = [_fmt_distance(dist), self.owner._fmt_duration(dur)]
            widest = max(probe.textlength(c, font=font) for c in chips) + chip_pad_x * 2
            rows.append((mode, chips, max(disc_d, widest)))

        card_w = int(sum(r[2] for r in rows) + col_gap * (len(rows) - 1))
        card_h = int(disc_d + disc_gap + chip_h * 2 + chip_gap)
        canvas = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
        self._draw_disc_columns(
            ImageDraw.Draw(canvas), probe, font, rows, (disc_d, chip_h, chip_gap, disc_gap, col_gap)
        )

        w, h = round(card_w * out_scale / scale), round(card_h * out_scale / scale)
        canvas = canvas.resize((w, h), Image.Resampling.LANCZOS)
        return np.array(canvas)[:, :, [2, 1, 0, 3]]

    def _columns_fonts(self, scale: int) -> tuple:
        """(label Regular, value ExtraBold, time Bold) fonts of the columns card."""
        font_label = self.owner.engine._load_font(
            self.owner.engine.FONT_CANDIDATES_REGULAR, tuning.SUMMARY_CARD_LABEL_FONT_SIZE * scale
        )
        font_value = self.owner.engine._load_font(
            self.owner.engine.FONT_CANDIDATES_EXTRABOLD, tuning.SUMMARY_CARD_VALUE_FONT_SIZE * scale
        )
        font_time = self.owner.engine._load_font(
            self.owner.engine.FONT_CANDIDATES_BOLD, tuning.SUMMARY_CARD_LABEL_FONT_SIZE * scale
        )
        return font_label, font_value, font_time

    def _paint_columns_card(self, rows: list, size: tuple, fonts: tuple, metrics: tuple, banner_theme: bool, border_rgba: tuple):
        """The columns card's rounded body with every stat column (and its divider) drawn on it."""
        card_w_px, card_h_px, card_radius_px, col_w, scale = size
        canvas, draw = self.owner._rounded_card(
            card_w_px, card_h_px, card_radius_px,
            self.owner.engine.ui["pill_bg"] if banner_theme else self.owner.engine.ui["card_bg"],
            None if banner_theme else (border_rgba if self.owner.engine.card_border_thickness else None),
            0 if banner_theme else self.owner.engine.card_border_thickness * scale,
        )

        divider_color = (
            (*self.owner.engine.ui["pill_text"][:3], 90) if banner_theme else self.owner.engine.ui["divider"]
        )
        for i, row in enumerate(rows):
            self._draw_stat_column(draw, i, row, col_w, card_h_px, scale, fonts, metrics, divider_color)
        return canvas

    def _column_rows(self, columns: list, font_label, font_value, font_time) -> Tuple[list, float]:
        """((label, mode, dist_str, dur_str, color, text_w) per column, the fixed text width the card pads to)."""
        probe_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        rows = []
        for label, mode, dist, dur, color in columns:
            dist_s, dur_s = _fmt_distance(dist), self.owner._fmt_duration(dur)
            text_w = max(
                probe_draw.textlength(label, font=font_label),
                probe_draw.textlength(dist_s, font=font_value),
                probe_draw.textlength(dur_s, font=font_time),
            )
            rows.append((label, mode, dist_s, dur_s, color, text_w))

        # Fixed width: pad to sample strings so the card doesn't resize with its values.
        fixed_text_w = max(
            probe_draw.textlength(tuning.SUMMARY_CARD_FIXED_DISTANCE_SAMPLE, font=font_value),
            probe_draw.textlength(video_text.current_labels()["duration_sample"], font=font_time),
        )
        return rows, fixed_text_w

    def _draw_disc_columns(self, draw, probe, font, rows: list, sizes: tuple) -> None:
        """Each travel mode's disc with its icon, and under it the distance and time chips."""
        disc_d, chip_h, chip_gap, disc_gap, col_gap = sizes
        ascent = sum(font.getmetrics())
        # The disc and the chips share the card's own ground/ink pair, so the icon reads
        # against the disc whichever theme is on.
        ink = tuple(self.owner.engine.ui["card_text"][:3])
        disc_fill = tuple(self.owner.engine.ui["card_bg"][:3]) + (205,)
        chip_fill = tuple(self.owner.engine.ui["card_bg"][:3]) + (238,)

        x = 0
        for mode, chips, col_w in rows:
            cx = x + col_w / 2
            draw.ellipse([cx - disc_d / 2, 0, cx + disc_d / 2, disc_d], fill=disc_fill)
            if mode == "total":
                self.owner.engine.icons._draw_total_icon(draw, cx, disc_d / 2, disc_d * 0.5, ink + (235,))
            else:
                self.owner.engine.icons._draw_mode_icon(draw, mode, cx, disc_d / 2, disc_d * 0.5, ink + (235,))
            y = disc_d + disc_gap
            for text in chips:
                tw = probe.textlength(text, font=font)
                draw.rounded_rectangle(
                    [cx - col_w / 2, y, cx + col_w / 2, y + chip_h], radius=chip_h / 2, fill=chip_fill,
                )
                draw.text((cx - tw / 2, y + (chip_h - ascent) / 2), text, font=font, fill=ink)
                y += chip_h + chip_gap
            x += col_w + col_gap
