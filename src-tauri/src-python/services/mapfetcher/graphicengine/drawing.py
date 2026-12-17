# Notes: .agents/pymap/services/mapfetcher/graphicengine/drawing.md
"""Route line and waypoint pin drawing."""

import math
from typing import Any, Final, List, Optional, Tuple

import cv2
import numpy as np

from services import tuning

from .pinimage import blit_pin, load_pin

_PIN_HEAD_OFFSET_RATIO: Final[float] = 1.5
# An image pin fits a square this many radii wide: about the teardrop's own height (2.5r + halo).
_IMAGE_PIN_BOX_RATIO: Final[float] = 3.0


def _draw_pin_ground_shadow(frame: np.ndarray, cx: int, cy: int, radius: float) -> None:
    rw, rh = max(2, int(radius * 1.1)), max(1, int(radius * 0.4))
    y0, y1 = max(0, cy - rh), min(frame.shape[0], cy + rh + 1)
    x0, x1 = max(0, cx - rw), min(frame.shape[1], cx + rw + 1)
    if y1 <= y0 or x1 <= x0:
        return
    roi = frame[y0:y1, x0:x1]
    overlay = roi.copy()
    cv2.ellipse(
        overlay, (cx - x0, cy - y0), (rw, rh), 0, 0, 360, (40, 35, 30), -1, cv2.LINE_AA,
    )
    cv2.addWeighted(overlay, 0.22, roi, 0.78, 0, roi)


def _pin_silhouette(cx: int, head_cy: int, radius: float, tip_y: int) -> np.ndarray:
    tip_distance = max(tip_y - head_cy, radius + 1)
    angle_c = math.degrees(math.acos(radius / tip_distance))
    arc_pts = cv2.ellipse2Poly(
        (cx, head_cy), (int(radius), int(radius)), 0,
        int(90 + angle_c), int(90 - angle_c + 360), 2,
    )
    return np.array(list(arc_pts) + [(cx, tip_y)], dtype=np.int32)


class RouteDrawer:
    """The traced route, waypoint pins, labels and the compass."""

    def __init__(self, engine) -> None:
        self.engine = engine

    def _draw_polyline_segments(
        self, frame: np.ndarray, segments: List[Tuple[Tuple[int, int, int], List[Tuple[int, int]]]]
    ) -> None:
        for color, seg_points in segments:
            if len(seg_points) < 2:
                continue
            pts = np.array(seg_points, dtype=np.int32)
            if self.engine.line_border_thickness:
                cv2.polylines(
                    frame,
                    [pts],
                    False,
                    self.engine.line_border_color,
                    self.engine.line_thickness + self.engine.line_border_thickness * 2,
                    cv2.LINE_AA,
                )
            cv2.polylines(
                frame,
                [pts],
                False,
                color,
                self.engine.line_thickness,
                cv2.LINE_AA,
            )

    def _mode_segments(
        self, path_history: List[Tuple[int, int]], mode_history: Optional[List]
    ) -> List[Tuple[Tuple[int, int, int], List[Tuple[int, int]]]]:
        if mode_history and len(mode_history) == len(path_history):
            raw_segments: List[Tuple[str, List[Tuple[int, int]]]] = []
            for point, mode in zip(path_history, mode_history):
                if raw_segments and raw_segments[-1][0] == mode:
                    raw_segments[-1][1].append(point)
                else:
                    prev_point = raw_segments[-1][1][-1] if raw_segments else None
                    seg_points = [prev_point, point] if prev_point else [point]
                    raw_segments.append((mode, seg_points))
        else:
            raw_segments = [("walking", list(path_history))]
        return [(self._segment_color(mode), seg_points) for mode, seg_points in raw_segments]

    def _segment_color(self, mode) -> Tuple[int, int, int]:
        # A (mode, bgr) entry is a leg with its own colour (waypoint lineColor).
        if isinstance(mode, tuple):
            mode, color = mode
            if color:
                return tuple(color)
        return self.engine.MODE_COLORS.get(mode, self.engine.line_color)

    def draw_path(
        self,
        frame: np.ndarray,
        path_history: List[Tuple[int, int]],
        mode_history: Optional[List[str]] = None,
    ):
        if len(path_history) < 2:
            return
        self._draw_polyline_segments(frame, self._mode_segments(path_history, mode_history))

    def draw_marker(
        self,
        frame: np.ndarray,
        cx: int,
        cy: int,
        number: Optional[Any] = None,
        color: Optional[Tuple[int, int, int]] = None,
        split_color: Optional[Tuple[int, int, int]] = None,
        is_circle: bool = False,
        scale: float = 1.0,
        image: Optional[str] = None,
    ):
        pin_color = color if color is not None else self.engine.marker_color
        radius = int(self.engine.marker_radius * scale)
        if radius < 2:
            return
        if image and not is_circle:
            sprite = load_pin(image)
            if sprite is not None:
                box = int(radius * _IMAGE_PIN_BOX_RATIO)
                blit_pin(frame, sprite, cx, cy, box, box)
                return
        if scale < 0.6:
            number = None
        head_cy = cy - int(radius * _PIN_HEAD_OFFSET_RATIO)
        _draw_pin_ground_shadow(frame, cx, cy, radius)

        if is_circle:
            radius, head_cy = self._draw_circle_pin(frame, cx, cy, radius, pin_color, split_color)
        else:
            self._draw_teardrop_pin(frame, cx, cy, head_cy, radius, pin_color, split_color)
        self._draw_pin_label(frame, cx, head_cy, radius, number, pin_color)

    @staticmethod
    def _draw_circle_pin(
        frame: np.ndarray, cx: int, cy: int, radius: int, pin_color, split_color,
    ) -> Tuple[int, int]:
        radius = int(radius * 0.65)
        head_cy = cy
        cv2.circle(frame, (cx, head_cy), radius + 3, (255, 255, 255), -1, cv2.LINE_AA)
        if split_color is not None:
            # Split colored circle
            cv2.circle(frame, (cx, head_cy), radius, pin_color, -1, cv2.LINE_AA)
            cv2.ellipse(frame, (cx, head_cy), (radius, radius), 0, -90, 90, split_color, -1, cv2.LINE_AA)
        else:
            cv2.circle(frame, (cx, head_cy), radius, pin_color, -1, cv2.LINE_AA)
        return radius, head_cy

    @staticmethod
    def _draw_teardrop_pin(
        frame: np.ndarray, cx: int, cy: int, head_cy: int, radius: int, pin_color, split_color,
    ) -> None:
        """The teardrop body with a white halo, its right half in `split_color` when given."""
        cv2.fillPoly(
            frame, [_pin_silhouette(cx, head_cy, radius + 4, cy + 4)],
            (255, 255, 255), cv2.LINE_AA,
        )

        if split_color is not None:
            silhouette = [_pin_silhouette(cx, head_cy, radius, cy)]
            mask = np.zeros(frame.shape[:2], dtype=np.uint8)
            cv2.fillPoly(mask, silhouette, 255, cv2.LINE_AA)
            cv2.fillPoly(frame, silhouette, pin_color, cv2.LINE_AA)
            right_mask = mask.copy()
            right_mask[:, :cx] = 0
            frame[right_mask > 0] = split_color
        else:
            # Colored pin body.
            cv2.fillPoly(
                frame, [_pin_silhouette(cx, head_cy, radius, cy)],
                pin_color, cv2.LINE_AA,
            )

    def _draw_pin_label(
        self, frame: np.ndarray, cx: int, head_cy: int, radius: int, number: Optional[Any], text_color=None,
    ) -> None:
        hole_radius = max(2, int(radius * 0.65))
        cv2.circle(frame, (cx, head_cy), hole_radius, (255, 255, 255), -1, cv2.LINE_AA)

        if number is None:
            return
        label = str(number)
        font_scale = max(0.45, radius / 26.0)
        thickness = max(2, round(radius / 7))
        if len(label) > 1:
            font_scale *= 0.7
            thickness = max(2, round(thickness * 0.75))
        (tw, th), baseline = cv2.getTextSize(label, self.engine.font_cv, font_scale, thickness)
        if label.startswith("+") and tw > hole_radius * 1.5:  # a stop-by's "+12": kept inside the white centre
            shrink = hole_radius * 1.5 / tw
            font_scale *= shrink
            thickness = max(1, int(thickness * shrink))
            (tw, th), baseline = cv2.getTextSize(label, self.engine.font_cv, font_scale, thickness)
        text_x = cx - round(tw / 2)
        text_y = head_cy + round((th - baseline) / 2) - round(thickness / 2)
        cv2.putText(
            frame,
            label,
            (text_x, text_y),
            self.engine.font_cv,
            font_scale,
            tuple(int(c) for c in text_color[:3]) if text_color is not None else tuning.PIN_NUMBER_TEXT_COLOR,
            thickness,
            cv2.LINE_AA,
        )

    def draw_compass(
        self,
        frame: np.ndarray,
        margin: int = 24,
        radius: int = 34,
    ) -> None:
        h, w = frame.shape[:2]
        cx, cy = w - margin - radius, margin + radius

        overlay = frame.copy()
        cv2.circle(overlay, (cx, cy), radius, (255, 255, 255), -1, cv2.LINE_AA)
        cv2.addWeighted(overlay, 0.88, frame, 0.12, 0, frame)
        cv2.circle(frame, (cx, cy), radius, (210, 210, 210), 2, cv2.LINE_AA)
        self._draw_compass_ticks(frame, cx, cy, radius)
        self._draw_compass_needle(frame, cx, cy, radius)

        # "N" label above the disc.
        label = "N"
        font_scale = radius / 34.0 * 0.55
        (label_w, label_h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_DUPLEX, font_scale, 2)
        cv2.putText(
            frame, label, (cx - label_w // 2, cy - radius - 8),
            cv2.FONT_HERSHEY_DUPLEX, font_scale, (60, 60, 60), 2, cv2.LINE_AA,
        )

    @staticmethod
    def _draw_compass_ticks(frame: np.ndarray, cx: int, cy: int, radius: int) -> None:
        for angle_deg, is_north in ((270, True), (0, False), (90, False), (180, False)):
            rad = math.radians(angle_deg)
            outer = (cx + radius * 0.92 * math.cos(rad), cy + radius * 0.92 * math.sin(rad))
            inner_r = radius * (0.68 if is_north else 0.76)
            inner = (cx + inner_r * math.cos(rad), cy + inner_r * math.sin(rad))
            cv2.line(
                frame, (int(inner[0]), int(inner[1])), (int(outer[0]), int(outer[1])),
                (150, 150, 150), 2 if is_north else 1, cv2.LINE_AA,
            )

    @staticmethod
    def _draw_compass_needle(frame: np.ndarray, cx: int, cy: int, radius: int) -> None:
        needle_len = radius * 0.62
        needle_w = radius * 0.16
        north_tip = (cx, int(cy - needle_len))
        south_tip = (cx, int(cy + needle_len))
        left_pt = (int(cx - needle_w), cy)
        right_pt = (int(cx + needle_w), cy)
        cv2.fillConvexPoly(
            frame, np.array([north_tip, right_pt, south_tip, left_pt], dtype=np.int32),
            (60, 60, 60), cv2.LINE_AA,
        )
        cv2.fillConvexPoly(
            frame, np.array([north_tip, right_pt, left_pt], dtype=np.int32),
            (60, 55, 210), cv2.LINE_AA,
        )
        cv2.circle(frame, (cx, cy), max(2, int(radius * 0.08)), (255, 255, 255), -1, cv2.LINE_AA)

    def draw_frame_border(
        self,
        frame: np.ndarray,
        color: Tuple[int, int, int] = (255, 255, 255),
        thickness: int = 4,
    ) -> None:
        h, w = frame.shape[:2]
        half = max(1, thickness // 2)
        cv2.rectangle(
            frame,
            (half, half),
            (w - half - 1, h - half - 1),
            color,
            thickness,
            cv2.LINE_AA,
        )
