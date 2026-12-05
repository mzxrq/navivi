"""Route line and waypoint pin drawing."""

import math
from typing import Any, Final, List, Optional, Tuple

import cv2
import numpy as np

from services import tuning

from .pinimage import blit_pin, load_pin

# Vertical distance from the pin's round head to its tip (cx,cy),
# expressed as a multiple of the marker radius so the tail lengthens or
# shortens proportionally as marker_radius changes.
_PIN_HEAD_OFFSET_RATIO: Final[float] = 1.5
# An image pin fits a square this many radii wide: about the teardrop's own height (2.5r + halo).
_IMAGE_PIN_BOX_RATIO: Final[float] = 3.0


def _draw_pin_ground_shadow(frame: np.ndarray, cx: int, cy: int, radius: float) -> None:
    """Soft dark ellipse under a pin's tip, where it "touches" the map —
    a cheap per-frame substitute for a blurred shadow sprite (pins redraw
    every frame, so a Gaussian blur here would be too costly); just an
    alpha-blended ellipse on the small region around the tip."""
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
    """A classic teardrop/balloon-pin outline: the round head plus the two
    lines TANGENT to it down to the tip, rather than a separate triangle
    drawn from the head's bottom edge — a tangent-line tail meets the
    circle smoothly (no visible seam/notch at the neck), reading as one
    continuous teardrop shape instead of a circle with a triangle stuck
    onto it."""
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
        # Group consecutive points into same-mode runs so each leg (e.g. a
        # ferry crossing) can be drawn in its own color, matching the
        # transport icon shown for that leg.
        # [NOTE] [Animation] Groups consecutive same-mode points into segments so each leg (e.g. a ferry crossing) draws in its own color.
        if mode_history and len(mode_history) == len(path_history):
            raw_segments: List[Tuple[str, List[Tuple[int, int]]]] = []
            for point, mode in zip(path_history, mode_history):
                if raw_segments and raw_segments[-1][0] == mode:
                    raw_segments[-1][1].append(point)
                else:
                    # Include the last point of the previous segment so the
                    # drawn line has no gap at the mode boundary.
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
        """Draws a classic Google-Maps-style teardrop map-pin marker with
        its TIP anchored at (cx, cy) — the actual waypoint coordinate —
        and the round head above it: one continuous teardrop silhouette
        (round head + tail TANGENT to it, see _pin_silhouette) rather than
        a circle with a separate triangle stuck onto it. The head's
        center always shows a white circle with `number` (if given —
        usually a 1-based visit order, or "S"/"E" for the route's actual
        start/end) drawn inside it in dark, readable text. Pass `color`
        to override self.engine.marker_color for this pin only (e.g. arrived
        waypoints, or one of tuning.py's
        START/END/DRAWN/STOPBY_PIN_COLOR).

        `split_color`, if given, fills the RIGHT half of the pin body with
        this color instead of `color` (the left half) — used for a loop
        route's "E" pin, which sits on the exact same spot as "S": half
        `color` (the start's green) and half `split_color` (the end's
        red) reads as "this one point is both" instead of just showing
        one color and losing that it's the same place as the departure.

        `scale` sizes the pin about its tip (a pin popping in grows from the
        spot it marks); below 0.6 its label is left off - too small to read.

        `image`: path of the user's own pin picture (see pinimage.py). It replaces
        the teardrop (and its label) for numbered/S/E pins; a stop-by dot, or an
        image that cannot be read, keeps the teardrop."""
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
        """A plain disc pin (a stop-by dot) with a white ring, its right half in `split_color` when given.
        Returns (its radius, its centre y)."""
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
        # White halo (slightly larger all round, including a bit past the
        # tip) so the pin reads against busy map tiles.
        cv2.fillPoly(
            frame, [_pin_silhouette(cx, head_cy, radius + 4, cy + 4)],
            (255, 255, 255), cv2.LINE_AA,
        )

        if split_color is not None:
            # Fill the WHOLE silhouette with the left color first, then
            # overwrite only the right half (x >= cx) with the split
            # color — via a mask rather than two separately-clipped
            # fillPoly calls, so the teardrop's own curved/tapered outline
            # (not a plain rectangle) is respected on both halves without
            # having to intersect it with a half-plane by hand.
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
        """The white centre, with `number` inside it when given, in `text_color` (the pin's own color: a blue
        pin's number is blue, a red one's red; tuning.PIN_NUMBER_TEXT_COLOR when none is given)."""
        # White center — always drawn (not just when there's no number) so
        # every numbered pin gets the same dark-on-white number. Smaller
        # than before (0.65 vs 0.8) so more of the pin's own color shows
        # through around it.
        # [HACK] [Animation] Hole/font ratios (0.65, radius/26.0) are hand-tuned magic numbers to keep two-digit labels and "S"/"E" from overflowing the white center.
        hole_radius = max(2, int(radius * 0.65))
        cv2.circle(frame, (cx, head_cy), hole_radius, (255, 255, 255), -1, cv2.LINE_AA)

        if number is None:
            return
        label = str(number)
        # radius/26 — sized back down to fit the smaller white center
        # above (was radius/22, tuned for the previous 0.8 hole).
        font_scale = max(0.45, radius / 26.0)
        thickness = max(2, round(radius / 7))
        # Two-plus-character labels ("10", "11", ...) are visibly
        # wider than a single digit/letter at the same font_scale —
        # shrinking both a notch keeps them from crowding the white
        # center's edge the way a single character never does.
        if len(label) > 1:
            font_scale *= 0.7
            thickness = max(2, round(thickness * 0.75))
        (tw, th), baseline = cv2.getTextSize(label, self.engine.font_cv, font_scale, thickness)
        if label.startswith("+") and tw > hole_radius * 1.5:  # a stop-by's "+12": kept inside the white centre
            shrink = hole_radius * 1.5 / tw
            font_scale *= shrink
            thickness = max(1, int(thickness * shrink))
            (tw, th), baseline = cv2.getTextSize(label, self.engine.font_cv, font_scale, thickness)
        # Center on the glyph's own visual bounding box (th tall, plus
        # baseline for any descenders) rather than assuming no
        # descenders — round() instead of integer-divide keeps this
        # accurate at small radii too. getTextSize's box alone still
        # measurably undershoots upward — cv2.LINE_AA's stroke
        # rendering bleeds the visible ink down by roughly half the
        # stroke thickness beyond what getTextSize accounts for
        # (verified empirically across marker sizes 14-44px: without
        # this the number sits ~1-5px below true center, scaling with
        # thickness) — so pull it back up by that amount too.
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
        """Draws a static north-up compass badge in the top-right corner
        — a white circular disc, a red/gray "N"-up needle, and the four
        cardinal tick marks. Static (never rotates) because every map
        this renders is itself always north-up (pitch=0/bearing=0
        throughout this codebase — see pydeck_overview.py's own comment
        on why), so there's nothing for it to actually track; it's purely
        an orientation cue for the viewer, the same static role a
        Google-Maps-style compass plays when north-up lock is on. Drawn
        in-place, directly on the background, so it's automatically
        present on every frame copied from it afterward — same
        convention draw_frame_border uses."""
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
        """Cardinal ticks — short lines just inside the disc's own edge at N/E/S/W, N drawn slightly
        bolder/longer than the other three so it still reads as "the important one" even though the
        needle itself already points there."""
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
        """The needle itself: a two-tone diamond (red tip pointing north, gray tail pointing south) — the
        classic compass-rose needle silhouette, rather than a plain arrow."""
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
        """Draws a solid frame border inset from the image edges — used to
        give a zoomed-in residential map a distinct "picture frame" look
        rather than bleeding to the video's own edges. Drawn in-place,
        directly on the background, so it's automatically present on every
        frame copied from it afterward."""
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
