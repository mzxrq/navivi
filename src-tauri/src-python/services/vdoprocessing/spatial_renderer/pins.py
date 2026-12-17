# Notes: .agents/pymap/services/vdoprocessing/spatial_renderer/pins.md
"""Waypoint pin coloring and drawing."""

import math
from typing import Callable, Dict, List, Optional

import cv2
import numpy as np

from services import tuning
from services.vdoprocessing.overview_model import BadgeStyle, Place, PlaceTiming, known


def _nearest_on_route(px: float, py: float, route: np.ndarray) -> tuple:
    """(x, y, distance) of the point on the polyline `route` (N x 2) closest to (px, py)."""
    a, ab = route[:-1], np.diff(route, axis=0)
    t = np.clip(((px - a[:, 0]) * ab[:, 0] + (py - a[:, 1]) * ab[:, 1]) / np.maximum((ab ** 2).sum(axis=1), 1e-9), 0.0, 1.0)
    q = a + ab * t[:, None]
    d2 = (q[:, 0] - px) ** 2 + (q[:, 1] - py) ** 2
    i = int(np.argmin(d2))
    return float(q[i, 0]), float(q[i, 1]), math.sqrt(float(d2[i]))


class PinPainter:
    """Colors, places and draws the waypoint pins."""

    def __init__(self, graphics, config: Optional[Dict] = None, is_loop_route: Callable[[], bool] = lambda: False):
        self.graphics = graphics
        self._is_loop_route = is_loop_route  # asked per draw: the project is read only when an end pin needs it
        # Role colors, per project through settings (BGR already, see render_look._project_color).
        config = config or {}
        self.start_color = tuple(config.get("start_pin_color") or tuning.START_PIN_COLOR)
        self.end_color = tuple(config.get("end_pin_color") or tuning.END_PIN_COLOR)
        self.drawn_color = tuple(config.get("drawn_pin_color") or tuning.DRAWN_PIN_COLOR)
        self.stopby_color = tuple(config.get("stopby_pin_color") or tuning.STOPBY_PIN_COLOR)

    def color(self, wp: Dict):
        return self.graphics.arrived_marker_color if wp["data"].get("arrived") else None

    def obstacle_points(
        self, pins: List[Dict], cols: int = 3, rows: int = 4
    ) -> np.ndarray:
        if not pins:
            return np.empty((0, 2), dtype=float)
        radius = float(self.graphics.marker_radius)
        half_w = radius + 4.0
        points = []
        for wp in pins:
            cx, cy = (float(v) for v in Place.from_popup(wp).pin)
            x0, x1 = cx - half_w, cx + half_w
            y0, y1 = cy - (2.5 * radius + 4.0), cy + 4.0
            for i in range(cols):
                fx = i / (cols - 1) if cols > 1 else 0.5
                for j in range(rows):
                    fy = j / (rows - 1) if rows > 1 else 0.5
                    points.append((x0 + (x1 - x0) * fx, y0 + (y1 - y0) * fy))
        return np.asarray(points, dtype=float)

    _PIN_DECLUTTER_MAX_SHIFT_RATIO = 1.5
    # Extra clear space between two pins' drawn silhouettes, in pixels.
    _PIN_DECLUTTER_PADDING = 2.0
    _PIN_DECLUTTER_ITERATIONS = 24
    _PIN_SAME_PLACE_PX = 2.0
    # A stop this close to the drawn route (px) is on it, and its pin stays on it when nudged.
    _PIN_ON_ROUTE_PX = 12.0

    def _half_width(self, wp: Dict) -> float:
        radius = float(self.graphics.marker_radius)
        return radius + 4.0

    def declutter(self, active_popups: List[Dict], route=None) -> None:
        n = len(active_popups)
        pos = [[float(wp["x"]), float(wp["y"])] for wp in active_popups]  # worked on here, stamped once at the end

        def stamp_pins() -> None:
            for wp, (px, py) in zip(active_popups, pos):
                Place.stamp(wp, pin_x=px, pin_y=py)

        if n < 2:
            stamp_pins()
            return
        route = np.asarray(route, dtype=float) if route is not None and len(route) > 1 else None
        on_line = [
            route is not None and _nearest_on_route(wp["x"], wp["y"], route)[2] <= self._PIN_ON_ROUTE_PX
            for wp in active_popups
        ]

        half_w = [self._half_width(wp) for wp in active_popups]
        max_shift = float(self.graphics.marker_radius) * self._PIN_DECLUTTER_MAX_SHIFT_RATIO
        pad = self._PIN_DECLUTTER_PADDING

        for _ in range(self._PIN_DECLUTTER_ITERATIONS):
            moved = False
            for i in range(n):
                for j in range(i + 1, n):
                    a, b = active_popups[i], active_popups[j]
                    need = half_w[i] + half_w[j] + pad
                    dx = pos[j][0] - pos[i][0]
                    dy = pos[j][1] - pos[i][1]
                    dist = math.hypot(dx, dy)
                    if dist >= need:
                        continue
                    if (
                        math.hypot(a["x"] - b["x"], a["y"] - b["y"])
                        <= self._PIN_SAME_PLACE_PX
                    ):
                        continue
                    push = (need - dist) / 2.0
                    ux, uy = dx / dist, dy / dist
                    pos[i][0] -= ux * push
                    pos[i][1] -= uy * push
                    pos[j][0] += ux * push
                    pos[j][1] += uy * push
                    moved = True
            for k, (wp, stays_on_line) in enumerate(zip(active_popups, on_line)):
                ox, oy = pos[k][0] - wp["x"], pos[k][1] - wp["y"]
                shift = math.hypot(ox, oy)
                if shift > max_shift:
                    scale = max_shift / shift
                    pos[k] = [wp["x"] + ox * scale, wp["y"] + oy * scale]
                if stays_on_line and shift:
                    pos[k][0], pos[k][1], _ = _nearest_on_route(pos[k][0], pos[k][1], route)
            if not moved:
                break
        stamp_pins()

    @staticmethod
    def pop_scale(wp: Dict, now_frame: int, fps: float) -> float:
        start = known(PlaceTiming.from_popup(wp).pop_frame)
        if start is None:
            return 1.0
        duration = max(1.0, tuning.PIN_POP_SECONDS * fps)
        t = (now_frame - start) / duration
        if t >= 1.0:
            return 1.0
        t = max(0.0, t)
        c1 = 1.2  # gentler settle than the standard back-ease 1.70158 — less "app marker", more editorial
        return 1 + (c1 + 1) * (t - 1) ** 3 + c1 * (t - 1) ** 2

    def draw(
        self, frame: np.ndarray, wp: Dict, total_points: int, scale: float = 1.0,
    ) -> None:
        label, pin_color, split_color = self.label_and_color(wp, total_points)
        px, py = (int(v) for v in Place.from_popup(wp).pin)
        is_circle = bool(wp.get("data", {}).get("inaccessible"))
        self.graphics.draw.draw_marker(
            frame, px, py, number=label, color=pin_color, split_color=split_color, is_circle=is_circle,
            scale=scale, image=wp.get("data", {}).get("pin_image"),
        )

    def draw_dot_color(
        self, frame: np.ndarray, px: int, py: int, color, scale: float = 1.0,
    ) -> None:
        radius = max(2, int(self.graphics.marker_radius * 0.45 * scale))
        cv2.circle(frame, (int(px), int(py)), radius, color, -1, cv2.LINE_AA)
        cv2.circle(frame, (int(px), int(py)), radius, (255, 255, 255), 2, cv2.LINE_AA)

    def draw_dot(
        self, frame: np.ndarray, wp: Dict, total_points: int, scale: float = 1.0,
    ) -> None:
        if known(BadgeStyle.from_popup(wp).badge_far):
            self.draw(frame, wp, total_points, scale=scale)
            return
        _, pin_color, _ = self.label_and_color(wp, total_points)
        px, py = (int(v) for v in Place.from_popup(wp).pin)
        self.draw_dot_color(frame, px, py, pin_color, scale)

    def label_and_color(self, wp: Dict, total_points: int):
        if wp["data"].get("inaccessible"):
            return "×", tuning.CLOSED_PIN_COLOR, None
        if wp["data"].get("is_stopby"):
            color = tuning.PERMIT_PIN_COLOR if wp["data"].get("permit_note") else self.stopby_color
            return wp["data"].get("stopby_label") or "・", color, None
        if wp["index"] == 0:
            return "S", self.start_color, None
        if wp["index"] == total_points - 1:
            if wp.get("order") == 1:
                return 1, self.end_color, None
            if self._is_loop_route():
                return "E", self.start_color, self.end_color
            return "E", self.end_color, None
        # `pin_color`: its recap badge's own color (PillLattice._recap_cards_match_pin_colors).
        return wp.get("order"), known(BadgeStyle.from_popup(wp).pin_color) or self.color(wp), None
