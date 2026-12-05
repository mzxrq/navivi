"""Sprite blitting and cached procedural walker/vehicle icon sprites."""

import math
from typing import Dict, Final, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from services import tuning

from .glyphs import drawable

# Horizontal gap between a marker's own radius and its landmark label
# chip — how far the chip's near edge sits from the pin's anchor point.
_LABEL_CHIP_GAP: Final[int] = 4

# The flat ferry pictogram, in the same normalized 0..1 coordinates as icons.py's _draw_ship_icon: a slanted
# bow pennant, a two-tier funnel, the deckhouse block and the wider hull trapezoid below it.
_FERRY_SHAPES: Final = (
    ((0.431, 0.250), (0.4625, 0.250), (0.369, 0.3375)),
    ((0.621, 0.1875), (0.735, 0.1875), (0.735, 0.255), (0.621, 0.255)),
    ((0.621, 0.271), (0.735, 0.271), (0.735, 0.3375), (0.621, 0.3375)),
    ((0.294, 0.3375), (0.819, 0.3375), (0.819, 0.4375), (0.8625, 0.4375), (0.8625, 0.481), (0.95, 0.481),
     (0.95, 0.5375), (0.156, 0.5375)),
    ((0.0, 0.575), (1.0, 0.575), (0.8625, 0.8125), (0.1375, 0.8125)),
)
_FERRY_WINDOW_X: Final = (0.365, 0.4525, 0.54, 0.6275)  # the four square windows, along the deckhouse


class Sprites:
    """Sprite blitting and the cached walker / vehicle sprites."""

    def __init__(self, engine) -> None:
        self.engine = engine

    def prebake_landmark_sprite(
        self, label: str, side: str = "right"
    ) -> Tuple[np.ndarray, Tuple[int, int]]:
        """Builds just the label chip for a waypoint — draw_marker()
        already draws the actual numbered pin at this same anchor point, so
        this no longer duplicates it with its own circle. Drawn as a small
        rounded, soft-shadowed card (matching the popup cards' look)
        instead of a plain hard-edged rectangle. Supports side="right" (chip
        to the right of the pin anchor) or side="left" (chip to the left)."""
        font_size = max(13, int(self.engine.font_size * tuning.WAYPOINT_LABEL_FONT_SCALE))
        # Bold, not regular — at this small a size on a busy map tile,
        # Noto Sans's regular weight reads as too thin/hard to make out.
        font = self.engine._load_font(self.engine.FONT_CANDIDATES_BOLD, font_size)
        label = drawable(label)
        measure_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        bbox = measure_draw.textbbox((0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad_x, pad_y = 10, 6
        chip_w = tw + pad_x * 2
        chip_h = th + pad_y * 2
        pin_gap = int(self.engine.marker_radius + _LABEL_CHIP_GAP)
        sprite_w = int(pin_gap + chip_w + pin_gap)
        sprite_h = int(max(2 * (self.engine.marker_radius + 3), chip_h) + 8)

        cy = sprite_h // 2
        by1 = cy - (th // 2) - pad_y
        by2 = cy + (th // 2) + pad_y

        if side == "left":
            cx = sprite_w - pin_gap
            bx2 = cx - pin_gap
            bx1 = bx2 - chip_w
        else:
            cx = pin_gap
            bx1 = cx + pin_gap
            bx2 = bx1 + chip_w

        canvas = Image.new("RGBA", (sprite_w, sprite_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle(
            [bx1 - 2, by1, bx2 + 2, by2 + 4], radius=8, fill=(0, 0, 0, 40)
        )
        canvas = canvas.filter(ImageFilter.GaussianBlur(radius=2))
        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle(
            [bx1, by1, bx2, by2],
            radius=8,
            fill=(255, 255, 255, 235),
            outline=(220, 220, 220, 255),
            width=1,
        )
        draw.text(
            (bx1 + pad_x, by1 + pad_y - bbox[1]), label, font=font, fill=(45, 45, 45, 255)
        )

        sprite = cv2.cvtColor(np.array(canvas), cv2.COLOR_RGBA2BGRA)
        return sprite, (cx, cy)

    def blit_sprite(
        self,
        frame: np.ndarray,
        sprite_bgra: np.ndarray,
        anchor: Tuple[int, int],
        x: int,
        y: int,
    ):
        # [NOTE] [Animation] Clips the sprite rect to the frame bounds first so a sprite anchored near an edge doesn't index out of range below.
        h, w = frame.shape[:2]
        sh, sw = sprite_bgra.shape[:2]
        ox, oy = x - anchor[0], y - anchor[1]
        x0, y0 = max(0, ox), max(0, oy)
        x1, y1 = min(w, ox + sw), min(h, oy + sh)
        if x0 >= x1 or y0 >= y1:
            return
        sx0, sy0 = x0 - ox, y0 - oy
        region = sprite_bgra[sy0 : sy0 + (y1 - y0), sx0 : sx0 + (x1 - x0)]
        alpha = region[:, :, 3:4].astype(np.float32) / 255.0
        frame[y0:y1, x0:x1] = (
            region[:, :, :3] * alpha + frame[y0:y1, x0:x1] * (1 - alpha)
        ).astype(np.uint8)

    def draw_walking_human(
        self, frame: np.ndarray, cx: int, cy: int, frame_count: int, angle: float
    ):
        if hasattr(self, "walk_sprites") and self.walk_sprites:
            sprite_idx = (frame_count // 5) % len(self.walk_sprites)
            sprite = self.walk_sprites[sprite_idx]
            anchor_x, anchor_y = sprite.shape[1] // 2, sprite.shape[0]
            self.blit_sprite(frame, sprite, (anchor_x, anchor_y), cx, cy)
            return

        # No sprite images loaded via load_walking_sprites() — draw a small
        # two-pose vector walker (legs alternate) instead of falling back to
        # a plain marker.
        sprite = self._get_walking_sprite(frame_count)
        anchor = (sprite.shape[1] // 2, sprite.shape[0] - 2)
        self.blit_sprite(frame, sprite, anchor, cx, cy)

    def _mode_icon_cache(self) -> Dict[str, np.ndarray]:
        if not hasattr(self, "_mode_icons"):
            self._mode_icons: Dict[str, np.ndarray] = {}
        return self._mode_icons

    def _get_walking_sprite(self, frame_count: int) -> np.ndarray:
        """Builds (and caches per walk-cycle phase) a simple stick-figure
        walker with alternating leg spread, upright regardless of heading."""
        # [NOTE] [Animation] Caches by walk-cycle phase (0/1) rather than per-call so the same two poses are reused across every frame/marker.
        cache = self._mode_icon_cache()
        phase = (frame_count // 6) % 2
        key = f"walking_{phase}"
        if key in cache:
            return cache[key]

        size = max(24, int(self.engine.marker_radius * 2.4))
        canvas = np.zeros((size, size, 4), dtype=np.uint8)
        color = (*self.engine.marker_color, 255)
        white = (255, 255, 255, 255)
        cx, cy = size // 2, size - 2
        head_r = max(3, size // 8)
        hip = (cx, cy - size // 2)
        head_c = (cx, hip[1] - head_r - 2)
        leg_spread = size // 4 if phase == 0 else size // 8
        thickness = max(2, size // 12)
        arm_y = hip[1] + size // 6

        # White halo pass first (thicker), then the colored figure on top.
        for col, extra in ((white, 3), (color, 0)):
            cv2.circle(canvas, head_c, head_r + extra, col, -1, cv2.LINE_AA)
            cv2.line(canvas, hip, head_c, col, thickness + extra, cv2.LINE_AA)
            cv2.line(canvas, hip, (cx - leg_spread, cy), col, thickness + extra, cv2.LINE_AA)
            cv2.line(canvas, hip, (cx + leg_spread // 2, cy), col, thickness + extra, cv2.LINE_AA)
            cv2.line(
                canvas, (cx, arm_y), (cx - size // 5, arm_y + size // 8),
                col, max(2, thickness - 1) + extra, cv2.LINE_AA,
            )
            cv2.line(
                canvas, (cx, arm_y), (cx + size // 5, arm_y - size // 8),
                col, max(2, thickness - 1) + extra, cv2.LINE_AA,
            )

        cache[key] = canvas
        return canvas

    @staticmethod
    def _vehicle_body(mode: str, size: int, cx: int, cy: int) -> np.ndarray:
        """The vehicle's body polygon: an arrowhead for "airplane", a top-down rounded rectangle for a car."""
        if mode == "airplane":
            return np.array(
                [
                    [cx + int(size * 0.46), cy],
                    [cx - int(size * 0.30), cy - int(size * 0.32)],
                    [cx - int(size * 0.10), cy],
                    [cx - int(size * 0.30), cy + int(size * 0.32)],
                ],
                dtype=np.int32,
            )
        # car / driving — top-down rounded-rectangle silhouette
        return np.array(
            [
                [cx + int(size * 0.42), cy - int(size * 0.10)],
                [cx + int(size * 0.32), cy - int(size * 0.22)],
                [cx - int(size * 0.32), cy - int(size * 0.22)],
                [cx - int(size * 0.42), cy - int(size * 0.10)],
                [cx - int(size * 0.42), cy + int(size * 0.10)],
                [cx - int(size * 0.32), cy + int(size * 0.22)],
                [cx + int(size * 0.32), cy + int(size * 0.22)],
                [cx + int(size * 0.42), cy + int(size * 0.10)],
            ],
            dtype=np.int32,
        )

    def _get_vehicle_sprite(self, mode: str) -> np.ndarray:
        """Builds (and caches) a simple top-down vehicle silhouette pointing
        east (angle=0), for draw_transport_icon to rotate to heading. Not
        used for "ferry" — see _get_ferry_flat_sprite."""
        cache = self._mode_icon_cache()
        if mode in cache:
            return cache[mode]

        size = max(28, int(self.engine.marker_radius * 3.2))
        canvas = np.zeros((size, size, 4), dtype=np.uint8)
        color = (*self.engine.MODE_COLORS.get(mode, self.engine.marker_color), 255)
        white = (255, 255, 255, 255)
        cx, cy = size // 2, size // 2
        body = self._vehicle_body(mode, size, cx, cy)

        # [NOTE] [Animation] Draws a white halo by scaling the same body polygon up 22% from its own centroid, then draws the real (smaller) colored body on top — cheaper than a stroke/outline pass and keeps the halo's shape identical to the body's.
        outline = ((body - [cx, cy]) * 1.22 + [cx, cy]).astype(np.int32)
        cv2.fillPoly(canvas, [outline], white, cv2.LINE_AA)
        cv2.fillPoly(canvas, [body], color, cv2.LINE_AA)

        if mode != "airplane":
            # Windshield accent so the car silhouette doesn't read as just
            # a generic rounded rectangle.
            cv2.rectangle(
                canvas,
                (cx + int(size * 0.06), cy - int(size * 0.16)),
                (cx + int(size * 0.24), cy + int(size * 0.16)),
                white,
                -1,
                cv2.LINE_AA,
            )

        cache[mode] = canvas
        return canvas

    def _get_ferry_flat_sprite(self) -> np.ndarray:
        """A flat, side-view ferry silhouette that never rotates to heading
        — unlike every other vehicle mode. A top-down heading-rotated hull
        silhouette (this sprite's old approach) only had a thin sliver of a
        profile to work with at actual on-map icon sizes, so it read as a
        generic directional arrow rather than a recognizable ship no matter
        how much its proportions were tuned. A flat profile pictogram,
        shown at a fixed orientation regardless of the ferry's true
        heading, stays legible at any size — the same convention transit
        maps use for a boat icon on a ferry line.

        Traced (not hand-tuned by eye) from a specific reference ferry
        glyph the user supplied — same shape and same normalized 0..1
        coordinates as icons.py's _draw_ship_icon, just rasterized here via
        cv2 instead of PIL: a solid deckhouse block (slanted bow pennant,
        four square windows, a stacked two-tier funnel) floating above a
        separate, wider hull trapezoid, with a visible gap between the two
        pieces.

        A themed overview sets `ferry_art` (BGRA), shown instead at the same width."""
        cache = self._mode_icon_cache()
        size = max(28, int(self.engine.marker_radius * 4.6))
        art = getattr(self, "ferry_art", None)
        if art is not None:
            if "ferry_art" not in cache:
                height = max(1, round(art.shape[0] * size / art.shape[1]))
                cache["ferry_art"] = cv2.resize(art, (size, height), interpolation=cv2.INTER_AREA)
            return cache["ferry_art"]
        if "ferry_flat" in cache:
            return cache["ferry_flat"]

        canvas = np.zeros((size, size, 4), dtype=np.uint8)
        color = (*self.engine.MODE_COLORS.get("ferry", self.engine.marker_color), 255)
        white = (255, 255, 255, 255)
        cx, cy = size / 2, size / 2

        def pt(nx: float, ny: float, scale: float = 1.0):
            return (cx + (nx - 0.5) * size * scale, cy + (ny - 0.5) * size * scale)

        def polys(scale: float):
            return [np.array([pt(nx, ny, scale) for nx, ny in shape], dtype=np.int32) for shape in _FERRY_SHAPES]

        # No white halo: it read as an odd border around the ferry on the map.
        for poly in polys(1.0):
            cv2.fillPoly(canvas, [poly], color, cv2.LINE_AA)

        win = 0.045 * size
        win_y = pt(0, 0.4375)[1]
        for wx_n in _FERRY_WINDOW_X:
            wx = pt(wx_n, 0)[0]
            cv2.rectangle(
                canvas,
                (int(wx - win / 2), int(win_y - win / 2)),
                (int(wx + win / 2), int(win_y + win / 2)),
                white, -1, cv2.LINE_AA,
            )

        cache["ferry_flat"] = canvas
        return canvas

    @staticmethod
    def _rotate_sprite(sprite: np.ndarray, angle_deg: float) -> np.ndarray:
        h, w = sprite.shape[:2]
        # atan2(dy, dx) on a y-down image is clockwise-positive; cv2's
        # rotation angle is counter-clockwise-positive, hence the negation.
        m = cv2.getRotationMatrix2D((w / 2, h / 2), -angle_deg, 1.0)
        return cv2.warpAffine(
            sprite, m, (w, h),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0, 0, 0, 0),
        )

    def transport_icon_sprite(
        self, frame_count: int, angle: float, mode: str, target_h: int,
    ) -> Optional[np.ndarray]:
        """The traveler marker as a small BGRA sprite `target_h` px tall — the same walker,
        ferry or vehicle the map shows, shrunk to ride the progress rail. draw_transport_icon
        paints straight onto a BGR frame, so it is drawn twice (over black and over white)
        and the difference gives the alpha, the way the course overlay recovers its own."""
        box = 240
        c = box // 2
        on_black = np.zeros((box, box, 3), dtype=np.uint8)
        on_white = np.full((box, box, 3), 255, dtype=np.uint8)
        self.draw_transport_icon(on_black, c, c, frame_count, angle, mode)
        self.draw_transport_icon(on_white, c, c, frame_count, angle, mode)
        alpha = np.clip(
            1.0 - (on_white.astype(np.float32) - on_black.astype(np.float32)).mean(axis=2) / 255.0,
            0.0, 1.0,
        )
        ys, xs = np.nonzero(alpha > 0.02)
        if not len(ys) or target_h < 4:
            return None
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        a = alpha[y0:y1, x0:x1]
        # on_black is the colour already multiplied by the coverage: divide it back out.
        rgb = on_black[y0:y1, x0:x1].astype(np.float32) / np.maximum(a, 1e-3)[..., None]
        sprite = np.dstack([np.clip(rgb, 0, 255), a * 255.0]).astype(np.uint8)
        k = target_h / sprite.shape[0]
        return cv2.resize(
            sprite, (max(1, int(round(sprite.shape[1] * k))), target_h), interpolation=cv2.INTER_AREA,
        )

    def draw_transport_icon(
        self,
        frame: np.ndarray,
        cx: int,
        cy: int,
        frame_count: int,
        angle: float,
        mode: str = "walking",
    ):
        """Draws the traveler marker for the current leg's travel mode: an
        animated stick-figure walker for walking, a heading-rotated vehicle
        silhouette for airplane/car(driving) legs, and a flat (never
        rotated) side-view ship pictogram for ferry legs — see
        _get_ferry_flat_sprite for why ferry doesn't rotate like the
        others. Any other unrecognized mode falls back to a mode-colored
        marker with a heading arrow."""
        mode = (mode or "walking").lower()
        if mode == "walking":
            self.draw_walking_human(frame, cx, cy, frame_count, angle)
            return

        if mode == "ferry":
            sprite = self._get_ferry_flat_sprite()
            anchor = (sprite.shape[1] // 2, sprite.shape[0] // 2)
            self.blit_sprite(frame, sprite, anchor, cx, cy)
            return

        if mode in ("airplane", "car", "driving"):
            sprite = self._rotate_sprite(self._get_vehicle_sprite(mode), angle)
            anchor = (sprite.shape[1] // 2, sprite.shape[0] // 2)
            self.blit_sprite(frame, sprite, anchor, cx, cy)
            return

        # [NOTE] [Animation] Any mode not walking/airplane/ferry/car/driving falls back to a plain colored dot with a heading arrow instead of a dedicated sprite.
        color = self.engine.MODE_COLORS.get(mode, self.engine.marker_color)
        radius = int(self.engine.marker_radius)

        if self.engine.line_border_thickness:
            cv2.circle(frame, (cx, cy), radius + 6, (255, 255, 255), -1, cv2.LINE_AA)
            cv2.circle(frame, (cx, cy), radius + 6, (200, 200, 200), 1, cv2.LINE_AA)
        cv2.circle(frame, (cx, cy), radius, color, -1, cv2.LINE_AA)

        # Heading arrow so unrecognized modes still show travel direction.
        rad = math.radians(angle)
        tip = (cx + int(radius * 0.9 * math.cos(rad)), cy + int(radius * 0.9 * math.sin(rad)))
        back_rad_l = rad + math.radians(150)
        back_rad_r = rad - math.radians(150)
        left = (cx + int(radius * 0.6 * math.cos(back_rad_l)), cy + int(radius * 0.6 * math.sin(back_rad_l)))
        right = (cx + int(radius * 0.6 * math.cos(back_rad_r)), cy + int(radius * 0.6 * math.sin(back_rad_r)))
        cv2.fillPoly(frame, [np.array([tip, left, right], dtype=np.int32)], (255, 255, 255), cv2.LINE_AA)
