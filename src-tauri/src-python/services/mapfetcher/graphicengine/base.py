# Notes: .agents/pymap/services/mapfetcher/graphicengine/base.md

from __future__ import annotations

import os
from collections import OrderedDict
from typing import Any, Dict, Final, List, Optional, Tuple

import cv2
import numpy as np
from PIL.ImageFont import FreeTypeFont, load_default, truetype

from services.logger.logger import setup_logger
from services import tuning

from .cards import merge_summary_card_labels

logger = setup_logger("GraphicsEngine")

_BUNDLED_FONTS_DIR = os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "assets", "fonts"
)


class _GraphicsEngineBase:
    FONT_CANDIDATES_REGULAR: Final[List[str]] = [
        os.path.join(_BUNDLED_FONTS_DIR, "LINESeedJP-Regular.ttf"),
        "NotoSansJP-VF.ttf",
        "NotoSansJP-Regular.ttf",
        "NotoSansJP-Regular.otf",
        "NotoSansCJKjp-Regular.otf",
        "meiryo.ttc",
        "msgothic.ttc",
        "YuGothic.ttc",
        "segoeui.ttf",
        "DejaVuSans.ttf",
    ]
    FONT_CANDIDATES_BOLD: Final[List[str]] = [
        os.path.join(_BUNDLED_FONTS_DIR, "LINESeedJP-Bold.ttf"),
        "NotoSansJP-VF.ttf",
        "NotoSansJP-Bold.ttf",
        "NotoSansJP-Bold.otf",
        "NotoSansCJKjp-Bold.otf",
        "meiryob.ttc",
        "msgothic.ttc",
        "YuGothic-Bold.ttc",
        "seguisb.ttf",
        "DejaVuSans-Bold.ttf",
    ]
    FONT_CANDIDATES_EXTRABOLD: Final[List[str]] = [
        os.path.join(_BUNDLED_FONTS_DIR, "LINESeedJP-ExtraBold.ttf"),
        *FONT_CANDIDATES_BOLD,
    ]
    FONT_CANDIDATES_THIN: Final[List[str]] = [
        os.path.join(_BUNDLED_FONTS_DIR, "LINESeedJP-Thin.ttf"),
        *FONT_CANDIDATES_REGULAR,
    ]

    def __init__(
        self,
        line_color=tuning.DEFAULT_LINE_COLOR,
        line_thickness=7,  # thin traced route (editorial look), not a highway (was 10)
        marker_color=tuning.DEFAULT_MARKER_COLOR,  # blue (BGR) — every pin except S/E
        arrived_marker_color=tuning.DEFAULT_ARRIVED_MARKER_COLOR,  # deeper blue once visited
        marker_radius=16,
        font_size: int = 18,
        card_border_color=tuning.DEFAULT_CARD_BORDER_COLOR,
        card_border_thickness=tuning.DEFAULT_CARD_BORDER_THICKNESS,
        line_border_color=tuning.DEFAULT_LINE_BORDER_COLOR,
        line_border_thickness=tuning.DEFAULT_LINE_BORDER_THICKNESS,
        summary_card_style=tuning.DEFAULT_SUMMARY_CARD_STYLE,
        summary_card_labels: Optional[Dict] = None,
        mode_line_colors: Optional[Dict[str, Tuple[int, int, int]]] = None,
        theme: Optional[str] = None,
    ):
        self.line_color = line_color
        self.theme = theme if theme in tuning.UI_THEMES else tuning.DEFAULT_UI_THEME
        self.ui = tuning.ui_theme(self.theme)
        if mode_line_colors:
            self.MODE_COLORS = {**self.MODE_COLORS, **mode_line_colors}
        self.line_border_color = line_border_color
        self.line_border_thickness = max(0, int(round(line_border_thickness)))
        self.line_thickness = max(2, int(round(line_thickness)))
        self.marker_color = marker_color
        self.arrived_marker_color = arrived_marker_color
        self.marker_radius = max(16, int(round(marker_radius))) + 3
        self.font_size = font_size
        self.font_cv = cv2.FONT_HERSHEY_SIMPLEX
        self.card_border_color = card_border_color
        self.card_border_thickness = max(0, int(round(card_border_thickness)))
        self.summary_card_style = summary_card_style
        self.summary_card_labels = merge_summary_card_labels(summary_card_labels)
        self._font_cache: Dict[Tuple[Tuple[str, ...], float], Any] = {}
        self._image_cache: "OrderedDict[str, np.ndarray]" = OrderedDict()

    _IMAGE_CACHE_SIZE: Final[int] = 16  # above what one frame draws: a background, 4 flowing cards, a stop-by batch

    def read_image_safe(self, path: str, copy: bool = True) -> Optional[np.ndarray]:
        """`copy=False`: the cached array itself, for a caller that only reads it (a full-size photo is ~10 ms to copy)."""
        if not path or not os.path.exists(path):
            return None
        cached = self._image_cache.get(path)
        if cached is not None:
            self._image_cache.move_to_end(path)
            return cached.copy() if copy else cached
        try:
            with open(path, "rb") as f:
                chunk = f.read()
            img_array = np.frombuffer(chunk, dtype=np.uint8)
            img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
        except Exception as e:
            logger.warning(f"Failed to load image {path}: {e}")
            return None
        if img is not None:
            self._image_cache[path] = img
            if len(self._image_cache) > self._IMAGE_CACHE_SIZE:
                self._image_cache.popitem(last=False)
            return img.copy() if copy else img
        return None

    MODE_COLORS: Final[Dict[str, Tuple[int, int, int]]] = tuning.MODE_LINE_COLORS

    HUD_CORNERS: Final[Tuple[str, ...]] = (
        "bottom_left", "bottom_right", "top_left", "top_right",
    )

    _HUD_CORNER_MARGIN: Final[int] = 40

    @staticmethod
    def _hud_corner_box(
        corner: str, w: int, h: int, total_w: int, total_h: int
    ) -> Tuple[int, int]:
        margin = _GraphicsEngineBase._HUD_CORNER_MARGIN
        x = margin if "left" in corner else w - total_w - margin
        y = h - total_h - margin if "bottom" in corner else margin
        return x, y

    def _card_font(self, candidates: List[str], size: int) -> FreeTypeFont | Any:
        if self.theme == "dark":
            candidates = self.FONT_CANDIDATES_BOLD
        return self._load_font(candidates, size)

    def _load_font(self, candidates: List[str], size: int) -> FreeTypeFont | Any:
        key = (tuple(candidates), size)
        cached = self._font_cache.get(key)
        if cached is not None:
            return cached

        for candidate in candidates:
            try:
                font = truetype(candidate, size)
                break
            except OSError:
                continue
        else:
            font = load_default()

        self._font_cache[key] = font
        return font
