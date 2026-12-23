# Notes: .agents/pymap/services/mapfetcher/graphicengine/cards.md
"""End-of-video summary stat card and generic card compositing."""

from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from services import tuning, video_text
from services.mapfetcher.graphicengine.summary_format import _fmt_distance
from functools import cached_property
from services.mapfetcher.graphicengine.summary_columns import ColumnCards
from services.mapfetcher.graphicengine.summary_taskbar import TaskbarCard



_NESTED_LABEL_KEYS = ("mode_name", "mode_duration_label")

_CARD_BG_COLOR: Tuple[int, int, int, int] = tuning.UI_THEMES["light"]["card_bg"]
_CARD_TEXT_COLOR: Tuple[int, int, int, int] = tuning.UI_THEMES["light"]["card_text"]
_CARD_LABEL_COLOR: Tuple[int, int, int, int] = tuning.UI_THEMES["light"]["card_label"]
# Total column/row uses the neutral text color, never a vivid mode accent.
_TOTAL_ACCENT_COLOR: Tuple[int, int, int, int] = _CARD_TEXT_COLOR


def merge_summary_card_labels(overrides: Optional[Dict]) -> Dict:
    merged = video_text.current_labels()
    if not overrides:
        return merged
    for key, value in overrides.items():
        if key in _NESTED_LABEL_KEYS and isinstance(value, dict):
            merged[key] = {**merged.get(key, {}), **value}
        else:
            merged[key] = value
    return merged


def _blend_card(out: np.ndarray, card_bgra: np.ndarray, x0: int, y0: int, alpha: float) -> None:
    ch, cw = card_bgra.shape[:2]
    if not card_bgra.size:  # wholly outside the frame
        return
    card_bgr = cv2.cvtColor(card_bgra, cv2.COLOR_BGRA2BGR).astype(np.float32)
    card_alpha = cv2.merge([(card_bgra[:, :, 3].astype(np.float32) / 255.0) * float(alpha)] * 3)
    roi = out[y0 : y0 + ch, x0 : x0 + cw].astype(np.float32)
    out[y0 : y0 + ch, x0 : x0 + cw] = cv2.add(cv2.multiply(card_bgr, card_alpha), cv2.multiply(roi, 1 - card_alpha)).astype(np.uint8)


class SummaryCards:
    """The summary stat cards and card compositing."""

    def __init__(self, engine) -> None:
        self.engine = engine

    @cached_property
    def taskbar(self) -> TaskbarCard:
        return TaskbarCard(self)

    @cached_property
    def columns(self) -> ColumnCards:
        return ColumnCards(self)

    @staticmethod
    def _draw_clock_icon(draw: ImageDraw.ImageDraw, cx: float, cy: float, size: float, color: Tuple):
        r = size / 2
        width = max(2, round(size * 0.12))
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=width)
        draw.line([(cx, cy), (cx, cy - r * 0.55)], fill=color, width=width)
        draw.line([(cx, cy), (cx + r * 0.4, cy + r * 0.1)], fill=color, width=width)

    @staticmethod
    def _draw_stat_group(
        draw: ImageDraw.ImageDraw,
        x0: float,
        center_y: float,
        icon_size: float,
        icon_fn,
        icon_color: Tuple,
        label: str,
        font_label,
        label_color: Tuple,
        value: str,
        font_value,
        value_color: Tuple,
        icon_text_gap: float,
        line_gap: float,
    ) -> float:
        label_w = draw.textlength(label, font=font_label)
        value_w = draw.textlength(value, font=font_value)
        label_ascent, _ = font_label.getmetrics()
        value_ascent, _ = font_value.getmetrics()
        text_h = label_ascent + line_gap + value_ascent
        top_y = center_y - text_h / 2
        icon_fn(draw, x0 + icon_size / 2, center_y, icon_size, icon_color)
        text_x = x0 + icon_size + icon_text_gap
        draw.text((text_x, top_y), label, font=font_label, fill=label_color)
        draw.text(
            (text_x, top_y + label_ascent + line_gap), value, font=font_value, fill=value_color
        )
        return icon_size + icon_text_gap + max(label_w, value_w)

    def _mode_duration_label(self, mode: str) -> str:
        labels = getattr(self.engine, "summary_card_labels", None) or video_text.current_labels()
        return labels["mode_duration_label"].get((mode or "").lower(), labels["duration_fallback"])

    def _mode_name_ja(self, mode: str) -> str:
        labels = getattr(self.engine, "summary_card_labels", None) or video_text.current_labels()
        return labels["mode_name"].get((mode or "").lower(), (mode or "").capitalize())

    def _format_duration_ja(self, seconds: float) -> str:
        """Name kept from when the text was Japanese only; the wording is the project's language."""
        return video_text.format_duration(
            getattr(self.engine, "summary_card_labels", None) or video_text.current_labels(), seconds)

    def _mode_accent(self, mode: str) -> Tuple:
        if mode == "total":
            return self.engine.ui["card_text"]
        return tuple(reversed(self.engine.MODE_COLORS.get(mode, self.engine.line_color))) + (255,)

    @staticmethod
    def _add_card_shadow(
        canvas: Image.Image, radius_px: float, tint_rgb: Tuple[int, int, int], scale: int,
    ) -> Image.Image:
        pad = 16 * scale
        offset_y = 8 * scale
        blur = 10 * scale
        w, h = canvas.size
        out = Image.new("RGBA", (w + pad * 2, h + pad * 2 + offset_y), (0, 0, 0, 0))
        shadow = Image.new("RGBA", out.size, (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rounded_rectangle(
            [pad, pad + offset_y, pad + w, pad + offset_y + h],
            radius=radius_px, fill=tint_rgb + (70,),
        )
        shadow = shadow.filter(ImageFilter.GaussianBlur(radius=blur))
        out.paste(shadow, (0, 0), shadow)
        out.paste(canvas, (pad, pad), canvas)
        return out

    def _fmt_duration(self, seconds: float) -> str:
        """A duration for a card ("--" when there is none)."""
        return self._format_duration_ja(seconds) if seconds > 0 else "--"

    def _summary_columns(
        self, distance_km: float, duration_seconds: float, mode_breakdown: Optional[Dict[str, float]],
        mode_duration: Optional[Dict[str, float]],
    ) -> List[Tuple[str, str, float, float]]:
        """(label, mode, distance, duration) per travel mode actually used, longest first, plus a Total column."""
        mode_duration = mode_duration or {}
        columns: List[Tuple[str, str, float, float]] = []
        if mode_breakdown:
            for mode, dist in sorted(mode_breakdown.items(), key=lambda kv: -kv[1]):
                columns.append(
                    (self._mode_name_ja(mode), mode.lower(), dist, mode_duration.get(mode, 0.0))
                )
        if not mode_breakdown or len(mode_breakdown) > 1:
            columns.append((self.engine.summary_card_labels["total_label"], "total", distance_km, duration_seconds))
        return columns

    def _summary_pill(self, column: Tuple[str, str, float, float], border_rgba: tuple, scale: int):
        bg_color = self.engine.ui["card_bg"]
        text_color, label_color = self.engine.ui["card_text"], self.engine.ui["card_label"]
        icon_color = self.engine.ui["card_text"]

        font_label = self.engine._load_font(
            self.engine.FONT_CANDIDATES_BOLD, tuning.SUMMARY_CARD_LABEL_FONT_SIZE * scale
        )
        font_value = self.engine._load_font(
            self.engine.FONT_CANDIDATES_BOLD, tuning.SUMMARY_CARD_VALUE_FONT_SIZE * scale
        )

        tiles = self._pill_tiles(column)

        icon_size = 36 * scale
        icon_text_gap = 14 * scale
        line_gap = 12 * scale
        group_gap = 46 * scale
        margin_x, margin_y = 34 * scale, 22 * scale

        probe_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        label_ascent, _ = font_label.getmetrics()
        value_ascent, _ = font_value.getmetrics()
        content_h = max(icon_size, label_ascent + line_gap + value_ascent)
        widths = [
            self._draw_stat_group(
                probe_draw, 0, content_h / 2, icon_size, icon_fn, icon_color,
                tile_label, font_label, label_color, tile_value, font_value,
                text_color, icon_text_gap, line_gap,
            )
            for icon_fn, tile_label, tile_value in tiles
        ]
        content_w = sum(widths) + group_gap * (len(tiles) - 1)

        card_w_px = int(content_w + margin_x * 2)
        card_h_px = int(content_h + margin_y * 2)
        card_radius_px = 22 * scale
        canvas, draw = self._rounded_card(
            card_w_px, card_h_px, card_radius_px, bg_color,
            border_rgba if self.engine.card_border_thickness else None, self.engine.card_border_thickness * scale,
        )

        center_y = card_h_px / 2
        x = (card_w_px - content_w) / 2
        for (icon_fn, tile_label, tile_value), group_w in zip(tiles, widths):
            self._draw_stat_group(
                draw, x, center_y, icon_size, icon_fn, icon_color,
                tile_label, font_label, label_color, tile_value, font_value,
                text_color, icon_text_gap, line_gap,
            )
            x += group_w + group_gap
        return canvas, card_radius_px

    def _pill_tiles(self, column: Tuple[str, str, float, float]) -> list:
        """The pill's two stats as (icon_fn, label, value): the mode's time, then the distance."""
        label, mode, dist, dur = column
        distance_str = f"{dist * 1000:.0f} m" if dist < 1 else f"{dist:.1f} km"
        dur_str = self._format_duration_ja(dur) if dur > 0 else "--"
        time_icon = lambda d, cx, cy, sz, col: self.engine.icons._draw_mode_icon(d, mode, cx, cy, sz, col)

        return [
            (time_icon, self._mode_duration_label(mode), dur_str),
            (self.engine.icons._draw_ruler_icon, self.engine.summary_card_labels["distance_label"], distance_str),
        ]

    @staticmethod
    def _rounded_card(card_w_px: int, card_h_px: int, radius: int, fill, outline, width: int):
        """A transparent canvas with the card's rounded, filled (and optionally outlined) body; returns (canvas, draw)."""
        canvas = Image.new("RGBA", (int(card_w_px), card_h_px), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle(
            [0, 0, card_w_px - 1, card_h_px - 1], radius=radius, fill=fill, outline=outline, width=width,
        )
        return canvas, draw

    def _mode_column_width(
        self, columns: list, font_label, font_label_time, font_value, stat_icon_d: int, icon_text_gap: int,
    ) -> float:
        """The widest line of any mode column: each column is sized to fit its own text, then all share the widest."""
        probe_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        col_content_w = 0.0
        for label, _mode, dist, dur in columns:
            distance_str = f"{dist * 1000:.0f} m" if dist < 1 else f"{dist:.1f} km"
            dur_str = self._format_duration_ja(dur) if dur > 0 else None
            widths = [
                probe_draw.textlength(label, font=font_label),
                probe_draw.textlength(distance_str, font=font_value),
            ]
            if dur_str:
                widths.append(
                    stat_icon_d + icon_text_gap
                    + probe_draw.textlength(dur_str, font=font_label_time)
                )
            col_content_w = max(col_content_w, *widths)
        return col_content_w

    def _draw_mode_column(
        self, draw, i: int, column: tuple, col_w: float, icon_cy: float, h: int, scale: int, fonts: tuple,
        sizes: tuple, colors: tuple,
    ) -> None:
        """One mode's column: divider, icon, label, distance, and the duration with its clock."""
        label, mode, dist, dur = column
        font_label, font_label_time, font_value_2 = fonts
        icon_size, icon_text_gap, stat_icon_d, label_gap, value_gap, row_gap = sizes
        text_color, label_color, divider_color = colors
        col_cx = col_w * i + col_w / 2
        col_accent = self._mode_accent(mode)
        if i > 0:
            x_div = col_w * i
            draw.line(
                [(x_div, 22 * scale), (x_div, h * scale - 22 * scale)],
                fill=divider_color,
                width=2 * scale,
            )

        if mode == "total":
            self.engine.icons._draw_total_icon(draw, col_cx, icon_cy, icon_size, text_color)
        else:
            self.engine.icons._draw_mode_icon(draw, mode, col_cx, icon_cy, icon_size, col_accent)

        label_w = draw.textlength(label, font=font_label)
        label_y = icon_cy + icon_size / 2 + label_gap
        draw.text(
            (col_cx - label_w / 2, label_y), label, font=font_label, fill=label_color
        )

        distance_str = f"{dist * 1000:.0f} m" if dist < 1 else f"{dist:.1f} km"
        value_w = draw.textlength(distance_str, font=font_value_2)
        value_y = label_y + value_gap
        draw.text(
            (col_cx - value_w / 2, value_y),
            distance_str,
            font=font_value_2,
            fill=col_accent,
        )

        dur_str = self._format_duration_ja(dur) if dur > 0 else None
        if dur_str:
            row_y = value_y + row_gap
            dur_w = draw.textlength(dur_str, font=font_label_time)
            line_x = col_cx - (stat_icon_d + icon_text_gap + dur_w) / 2
            self._draw_clock_icon(
                draw, line_x + stat_icon_d / 2, row_y + stat_icon_d / 2,
                stat_icon_d, col_accent,
            )
            draw.text(
                (line_x + stat_icon_d + icon_text_gap, row_y),
                dur_str, font=font_label_time, fill=label_color,
            )

    def _summary_modes(self, columns: list, w: int, h: int, border_rgba: tuple, scale: int):
        bg_color = self.engine.ui["card_bg"]
        text_color, label_color = self.engine.ui["card_text"], self.engine.ui["card_label"]
        divider_color = self.engine.ui["divider"]

        font_label = self.engine._load_font(
            self.engine.FONT_CANDIDATES_REGULAR, tuning.SUMMARY_CARD_LABEL_FONT_SIZE * scale
        )
        font_label_time = self.engine._load_font(
            self.engine.FONT_CANDIDATES_BOLD, tuning.SUMMARY_CARD_LABEL_FONT_SIZE * scale
        )
        font_value_2 = self.engine._load_font(
            self.engine.FONT_CANDIDATES_BOLD, tuning.SUMMARY_CARD_VALUE_FONT_SIZE * scale
        )

        icon_size = 26 * scale
        icon_text_gap = 6 * scale
        stat_icon_d = 15 * scale

        num_columns = len(columns)
        col_content_w = self._mode_column_width(
            columns, font_label, font_label_time, font_value_2, stat_icon_d, icon_text_gap
        )
        col_padding = 20 * scale
        col_w = max((w * scale) / num_columns, col_content_w + col_padding * 2)
        card_w_px, card_h_px = int(col_w * num_columns), h * scale

        card_radius_px = 18 * scale
        canvas = Image.new("RGBA", (card_w_px, card_h_px), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle(
            [0, 0, card_w_px - 1, card_h_px - 1],
            radius=card_radius_px,
            fill=bg_color,
            outline=border_rgba if self.engine.card_border_thickness else None,
            width=self.engine.card_border_thickness * scale,
        )
        label_gap = 12 * scale
        value_gap = 18 * scale
        row_gap = 36 * scale

        icon_top_rel = -icon_size / 2
        content_bottom_rel = (
            icon_size / 2 + label_gap + value_gap + row_gap + stat_icon_d
        )
        # [NOTE] [Animation] Vertically centers the icon/label/value/time stack by measuring its relative extents from a hypothetical icon_cy=0 first, then solving for the real icon_cy.
        icon_cy = h * scale / 2 - (icon_top_rel + content_bottom_rel) / 2

        for i, column in enumerate(columns):
            self._draw_mode_column(
                draw, i, column, col_w, icon_cy, h, scale, (font_label, font_label_time, font_value_2),
                (icon_size, icon_text_gap, stat_icon_d, label_gap, value_gap, row_gap),
                (text_color, label_color, divider_color),
            )
        return canvas, card_radius_px

    def create_summary_card(
        self,
        distance_km: float,
        duration_seconds: float,
        mode_breakdown: Optional[Dict[str, float]] = None,
        mode_duration: Optional[Dict[str, float]] = None,
        card_size=(560, 190),
    ) -> np.ndarray:
        w, h = card_size
        scale = 2
        columns = self._summary_columns(distance_km, duration_seconds, mode_breakdown, mode_duration)
        border_rgba = tuple(reversed(self.engine.card_border_color)) + (255,)

        if len(columns) == 1:
            canvas, card_radius_px = self._summary_pill(columns[0], border_rgba, scale)
        else:
            canvas, card_radius_px = self._summary_modes(columns, w, h, border_rgba, scale)

        canvas = self._add_card_shadow(canvas, card_radius_px, border_rgba[:3], scale)
        w, h = canvas.size[0] // scale, canvas.size[1] // scale

        # [NOTE] [Animation] Downscales the 2x supersampled canvas for anti-aliasing, then swaps RGBA -> BGRA to match OpenCV's channel order.
        canvas = canvas.resize((w, h), Image.Resampling.LANCZOS)
        return np.array(canvas)[:, :, [2, 1, 0, 3]]

    def _stacked_blocks(
        self, distance_km: float, duration_seconds: float, mode_breakdown: Optional[Dict[str, float]],
        mode_duration: Optional[Dict[str, float]], row_gap: int, scale: int,
    ) -> Tuple[List[List[Tuple]], int]:
        mode_duration = mode_duration or {}
        if bool(mode_breakdown) and len(mode_breakdown) > 1:
            blocks: List[List[Tuple]] = []
            for mode, dist in sorted(mode_breakdown.items(), key=lambda kv: -kv[1]):
                accent = self._mode_accent(mode)
                mode_icon = (lambda d, cx, cy, sz, col, m=mode: self.engine.icons._draw_mode_icon(d, m, cx, cy, sz, col))
                blocks.append([
                    (mode_icon, _fmt_distance(dist), accent),
                    (self._draw_clock_icon, self._fmt_duration(mode_duration.get(mode, 0.0)), accent),
                ])
            blocks.append([
                (self.engine.icons._draw_ruler_icon, _fmt_distance(distance_km), self.engine.ui["card_text"]),
                (self._draw_clock_icon, self._fmt_duration(duration_seconds), self.engine.ui["card_text"]),
            ])
            return blocks, 22 * scale
        blocks = [[
            (self.engine.icons._draw_walking_icon, _fmt_distance(distance_km), self.engine.ui["card_text"]),
            (self._draw_clock_icon, self._fmt_duration(duration_seconds), self.engine.ui["card_text"]),
        ]]
        return blocks, row_gap

    def _draw_stacked_rows(self, draw, blocks: list, font_value, sizes: tuple) -> None:
        """Each block's rows top to bottom: icon, then its text; a wider gap between blocks than between a block's own rows."""
        margin_x, margin_y, row_h, row_gap, block_gap, icon_size, icon_text_gap = sizes
        text_ascent = font_value.getmetrics()[0]
        row_cy = margin_y + row_h / 2
        for block_idx, block in enumerate(blocks):
            for row_idx, (icon_fn, text, color) in enumerate(block):
                icon_fn(draw, margin_x + icon_size / 2, row_cy, icon_size, color)
                text_x = margin_x + icon_size + icon_text_gap
                draw.text((text_x, row_cy - text_ascent / 2), text, font=font_value, fill=color)
                row_cy += row_h + (row_gap if row_idx < len(block) - 1 else 0)
            if block_idx < len(blocks) - 1:
                row_cy += block_gap

    def create_summary_card_stacked(
        self,
        distance_km: float,
        duration_seconds: float,
        mode_breakdown: Optional[Dict[str, float]] = None,
        mode_duration: Optional[Dict[str, float]] = None,
    ) -> np.ndarray:
        scale = 2

        font_value = self.engine._load_font(
            self.engine.FONT_CANDIDATES_BOLD, tuning.SUMMARY_CARD_VALUE_FONT_SIZE * scale
        )
        icon_size = 34 * scale
        icon_text_gap = 16 * scale
        row_gap = 14 * scale
        margin_x, margin_y = 26 * scale, 20 * scale
        border_rgba = tuple(reversed(self.engine.card_border_color)) + (255,)

        blocks, block_gap = self._stacked_blocks(
            distance_km, duration_seconds, mode_breakdown, mode_duration, row_gap, scale
        )
        rows = [row for block in blocks for row in block]

        probe_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        row_h = max(icon_size, font_value.getmetrics()[0])
        content_w = max(
            icon_size + icon_text_gap + probe_draw.textlength(text, font=font_value)
            for _, text, _ in rows
        )
        content_h = (
            row_h * len(rows)
            + row_gap * sum(len(block) - 1 for block in blocks)
            + block_gap * (len(blocks) - 1)
        )

        card_w_px = int(content_w + margin_x * 2)
        card_h_px = int(content_h + margin_y * 2)
        card_radius_px = 20 * scale
        canvas, draw = self._rounded_card(
            card_w_px, card_h_px, card_radius_px, self.engine.ui["card_bg"],
            border_rgba if self.engine.card_border_thickness else None, self.engine.card_border_thickness * scale,
        )

        self._draw_stacked_rows(
            draw, blocks, font_value, (margin_x, margin_y, row_h, row_gap, block_gap, icon_size, icon_text_gap)
        )

        canvas = self._add_card_shadow(canvas, card_radius_px, border_rgba[:3], scale)
        w, h = canvas.size[0] // scale, canvas.size[1] // scale
        canvas = canvas.resize((w, h), Image.Resampling.LANCZOS)
        return np.array(canvas)[:, :, [2, 1, 0, 3]]

    def render_summary_card(self, card_size: Optional[Tuple[int, int]] = None, **kwargs) -> np.ndarray:
        style = getattr(self.engine, "summary_card_style", tuning.DEFAULT_SUMMARY_CARD_STYLE)
        out_scale = kwargs.pop("out_scale", 1.0)
        banner_theme = kwargs.pop("banner_theme", False)
        if style == "circles":
            kwargs.pop("title", None)
            kwargs.pop("max_title_width", None)
            return self.columns.create_summary_card_circles(out_scale=out_scale, **kwargs)
        if style == "columns":
            kwargs.pop("title", None)
            kwargs.pop("max_title_width", None)
            return self.columns.create_summary_card_columns(
                out_scale=out_scale, banner_theme=banner_theme, **kwargs)
        kwargs.pop("total_km", None)
        kwargs.pop("total_seconds", None)
        card =self._render_summary_card_style(style, card_size, **kwargs)
        if out_scale != 1.0:
            h, w = card.shape[:2]
            card = np.array(Image.fromarray(card).resize(
                (round(w * out_scale), round(h * out_scale)), Image.Resampling.LANCZOS))
        return card

    def _render_summary_card_style(self, style: str, card_size, **kwargs) -> np.ndarray:
        if style == "circles":
            for key in ("title", "max_title_width", "card_size", "banner_theme"):
                kwargs.pop(key, None)
            return self.columns.create_summary_card_circles(**kwargs)
        if style == "taskbar":
            if card_size is not None:
                kwargs.setdefault("min_card_width", card_size[0])
            return self.taskbar.create_summary_card_taskbar(**kwargs)
        if style == "stacked":
            kwargs.pop("title", None)
            kwargs.pop("max_title_width", None)
            return self.create_summary_card_stacked(**kwargs)
        kwargs.pop("title", None)
        kwargs.pop("max_title_width", None)
        if card_size is not None:
            kwargs["card_size"] = card_size
        return self.create_summary_card(**kwargs)

    def composite_card_on_frame(
        self,
        frame: np.ndarray,
        card_bgra: np.ndarray,
        alpha: float,
        margin: int = 20,
        corner: str = "bottom_right",
        slide_offset_y: float = 0.0,
        margin_y: Optional[int] = None,
    ) -> np.ndarray:
        out = frame.copy()
        h, w = out.shape[:2]
        ch, cw = card_bgra.shape[:2]
        # [NOTE] [Animation] Downscales the card (preserving aspect ratio) only if it wouldn't otherwise fit within the frame minus margins, rather than clipping it.
        if cw > w - 2 * margin or ch > h - 2 * margin:
            shrink = min((w - 2 * margin) / cw, (h - 2 * margin) / ch)
            card_bgra = cv2.resize(
                card_bgra,
                (max(1, int(cw * shrink)), max(1, int(ch * shrink))),
                interpolation=cv2.INTER_AREA,
            )
            ch, cw = card_bgra.shape[:2]
        x = margin if "left" in corner else w - cw - margin
        edge_y = margin if margin_y is None else margin_y
        y = edge_y if "top" in corner else h - ch - edge_y
        y += int(slide_offset_y)
        x0, y0 = x, y
        src_y0 = max(0, -y0)
        src_x0 = max(0, -x0)
        dst_y0 = max(0, y0)
        dst_x0 = max(0, x0)
        blend_h = min(ch, h - dst_y0) - src_y0
        blend_w = min(cw, w - dst_x0) - src_x0
        if blend_h <= 0 or blend_w <= 0:
            return out
        card_bgra = card_bgra[src_y0 : src_y0 + blend_h, src_x0 : src_x0 + blend_w]
        _blend_card(out, card_bgra, dst_x0, dst_y0, alpha)
        return out
