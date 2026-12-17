# Notes: .agents/pymap/services/mapfetcher/graphicengine/icons.md
"""Small vector mode icons (walking/ruler/ship/car/plane) drawn on PIL canvases."""

import math
import re
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import ImageDraw

_ICON_DIR = Path(__file__).resolve().parents[3] / "assets" / "image" / "icon"
_WALKING_SVG_PATH = _ICON_DIR / "walking.svg"
_FERRY_SVG_PATH = _ICON_DIR / "ferry.svg"
_CAR_SVG_PATH = _ICON_DIR / "car.svg"
_ROUTE_SVG_PATH = _ICON_DIR / "route.svg"

_SVG_COMMAND_CHARS = set("MmLlHhVvCcZz")
_SVG_TOKEN_RE = re.compile(r"[MmLlHhVvCcZz]|-?\d+\.?\d*(?:[eE][+-]?\d+)?")
_SVG_TRANSFORM_RE = re.compile(r"(translate|scale)\(\s*([-\d.eE]+)[ ,]+([-\d.eE]+)\s*\)")
_BEZIER_STEPS = 10  # a cubic Bezier is sampled into this many straight segments

Point = Tuple[float, float]


class _SvgPathParser:
    """Walks the tokens of an SVG path (M/L/H/V/C/Z, absolute or relative) into closed polygons."""

    def __init__(self, tokens: List[str]):
        self.tokens = tokens
        self.pos = 0
        self.cur: Point = (0.0, 0.0)
        self.start: Point = (0.0, 0.0)
        self.cmd: Optional[str] = None
        self.polygons: List[List[Point]] = []
        self.poly: List[Point] = []

    def _read_float(self) -> float:
        value = float(self.tokens[self.pos])
        self.pos += 1
        return value

    def _close(self) -> None:
        if self.poly:
            self.polygons.append(self.poly)
        self.cur = self.start
        self.poly = []
        self.cmd = None

    def _move(self) -> None:
        x, y = self._read_float(), self._read_float()
        if self.cmd == "m":
            x, y = self.cur[0] + x, self.cur[1] + y
        self.cur = (x, y)
        self.start = self.cur
        if self.poly:
            self.polygons.append(self.poly)
        self.poly = [self.cur]
        self.cmd = "L" if self.cmd == "M" else "l"

    def _cubic(self) -> None:
        cur = self.cur
        x1, y1 = self._read_float(), self._read_float()
        x2, y2 = self._read_float(), self._read_float()
        x, y = self._read_float(), self._read_float()
        if self.cmd == "c":
            x1, y1 = cur[0] + x1, cur[1] + y1
            x2, y2 = cur[0] + x2, cur[1] + y2
            x, y = cur[0] + x, cur[1] + y
        steps = _BEZIER_STEPS
        for step in range(1, steps + 1):
            t = step / steps
            mt = 1 - t
            bx = mt**3 * cur[0] + 3 * mt**2 * t * x1 + 3 * mt * t**2 * x2 + t**3 * x
            by = mt**3 * cur[1] + 3 * mt**2 * t * y1 + 3 * mt * t**2 * y2 + t**3 * y
            self.poly.append((bx, by))
        self.cur = (x, y)

    def _segment(self) -> None:
        """One drawing command's worth of tokens (L/H/V/C), appended to the current polygon."""
        cmd, cur = self.cmd, self.cur
        if cmd in ("L", "l"):
            x, y = self._read_float(), self._read_float()
            if cmd == "l":
                x, y = cur[0] + x, cur[1] + y
            self.cur = (x, y)
            self.poly.append(self.cur)
        elif cmd in ("H", "h"):
            x = self._read_float()
            self.cur = (cur[0] + x if cmd == "h" else x, cur[1])
            self.poly.append(self.cur)
        elif cmd in ("V", "v"):
            y = self._read_float()
            self.cur = (cur[0], cur[1] + y if cmd == "v" else y)
            self.poly.append(self.cur)
        elif cmd in ("C", "c"):
            self._cubic()
        else:
            self.pos += 1  # an unrecognized leading token — skip it defensively

    def parse(self) -> List[List[Point]]:
        while self.pos < len(self.tokens):
            tok = self.tokens[self.pos]
            if tok in _SVG_COMMAND_CHARS:
                self.cmd = tok
                self.pos += 1
                if self.cmd in "Zz":
                    self._close()
                    continue
                if self.cmd in "Mm":
                    self._move()
                    continue
            self._segment()
        if self.poly:
            self.polygons.append(self.poly)
        return self.polygons


def _parse_svg_path_polygons(d: str) -> List[List[Tuple[float, float]]]:
    return _SvgPathParser(_SVG_TOKEN_RE.findall(d)).parse()


def _svg_group_transform(svg_text: str) -> Tuple[float, float, float, float]:
    """(tx, ty, sx, sy) of the file's <g transform="translate(...) scale(...)">; (0, 0, 1, 1) when it has none."""
    group_match = re.search(r"<g\s+transform=\"([^\"]+)\"", svg_text)
    tx = ty = 0.0
    sx = sy = 1.0
    if group_match:
        for name, a, b in _SVG_TRANSFORM_RE.findall(group_match.group(1)):
            if name == "translate":
                tx, ty = float(a), float(b)
            elif name == "scale":
                sx, sy = float(a), float(b)
    return tx, ty, sx, sy


def _normalized_polygons(polygons: List[List[Point]]) -> Tuple[Tuple[Point, ...], ...]:
    """The polygons scaled into 0..1 (aspect ratio kept, longest side spanning 0..1, centered on the shorter one)."""
    xs = [x for poly in polygons for x, _ in poly]
    ys = [y for poly in polygons for _, y in poly]
    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
    span = max(max_x - min_x, max_y - min_y) or 1.0
    off_x = (span - (max_x - min_x)) / 2
    off_y = (span - (max_y - min_y)) / 2
    return tuple(
        tuple(((x - min_x + off_x) / span, (y - min_y + off_y) / span) for x, y in poly)
        for poly in polygons
    )


@lru_cache(maxsize=None)
def _load_svg_icon_polygons(
    svg_path: Path, filled_only: bool = False
) -> Tuple[Tuple[Tuple[float, float], ...], ...]:
    try:
        svg_text = svg_path.read_text(encoding="utf-8")
    except OSError:
        return ()

    tx, ty, sx, sy = _svg_group_transform(svg_text)
    polygons: List[List[Tuple[float, float]]] = []
    for attrs in re.findall(r"<path\b([^>]*)>", svg_text):
        d_match = re.search(r'\bd="([^"]+)"', attrs)
        if not d_match:
            continue
        if filled_only:
            fill = re.search(r'\bfill="([^"]*)"', attrs)
            if not fill or fill.group(1).strip().lower() in ("", "none"):
                continue
        for poly in _parse_svg_path_polygons(d_match.group(1)):
            polygons.append([(x * sx + tx, y * sy + ty) for x, y in poly])
    if not polygons:
        return ()
    return _normalized_polygons(polygons)


def _signed_area(poly) -> float:
    total = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return total / 2


class ModeIcons:
    """The small travel-mode icons of the summary cards."""

    def __init__(self, engine) -> None:
        self.engine = engine

    @staticmethod
    def _draw_svg_icon(
        draw: ImageDraw.ImageDraw, polygons, cx: int, cy: int, size: int, color: Tuple
    ) -> bool:
        if not polygons:
            return False
        main_sign = max(polygons, key=lambda p: abs(_signed_area(p)))
        main_sign = _signed_area(main_sign) >= 0
        white = (255, 255, 255, 255) if len(color) == 4 else (255, 255, 255)
        left, top = cx - size / 2, cy - size / 2
        holes = []
        for poly in polygons:
            points = [(left + nx * size, top + ny * size) for nx, ny in poly]
            if (_signed_area(poly) >= 0) != main_sign:
                holes.append(points)
            else:
                draw.polygon(points, fill=color)
        for points in holes:
            draw.polygon(points, fill=white)
        return True

    def _draw_walking_icon(
        self, draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, color: Tuple
    ):
        polygons = _load_svg_icon_polygons(_WALKING_SVG_PATH)
        if not self._draw_svg_icon(draw, polygons, cx, cy, size, color):
            self._draw_walking_stick_figure(draw, cx, cy, size, color)

    def _draw_walking_stick_figure(
        self, draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, color: Tuple
    ):
        r = size // 5
        width = max(2, round(size * 0.11))
        draw.ellipse(
            [cx - r, cy - size // 2, cx + r, cy - size // 2 + 2 * r], fill=color
        )
        torso_top = (cx, cy - size // 2 + 2 * r)
        torso_bottom = (cx - size // 10, cy + size // 10)
        draw.line([torso_top, torso_bottom], fill=color, width=width, joint="curve")
        draw.line(
            [torso_bottom, (cx - size // 3, cy + size // 2)],
            fill=color,
            width=width,
            joint="curve",
        )
        draw.line(
            [torso_bottom, (cx + size // 3, cy + size // 2 - r // 3)],
            fill=color,
            width=width,
            joint="curve",
        )
        draw.line(
            [torso_top, (cx + size // 4, cy - size // 10)],
            fill=color,
            width=max(2, round(width * 0.8)),
            joint="curve",
        )

    def _draw_total_icon(
        self, draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, color: Tuple
    ):
        polygons = _load_svg_icon_polygons(_ROUTE_SVG_PATH, filled_only=True)
        if not polygons:
            self._draw_ruler_icon(draw, cx, cy, size, color)
            return
        left, top = cx - size / 2, cy - size / 2
        for poly in polygons:
            draw.polygon([(left + nx * size, top + ny * size) for nx, ny in poly], fill=color)

    def _draw_ruler_icon(
        self, draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, color: Tuple
    ):
        half = size / 2
        width = max(3, round(size * 0.12))
        p1 = (cx - half, cy + half * 0.5)
        p2 = (cx + half, cy - half * 0.5)
        draw.line([p1, p2], fill=color, width=width, joint="curve")
        tick_half = size * 0.14
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        length = math.hypot(dx, dy) or 1.0
        perp_x, perp_y = -dy / length, dx / length
        for t in (0.28, 0.5, 0.72):
            tx, ty = p1[0] + dx * t, p1[1] + dy * t
            draw.line(
                [
                    (tx - tick_half * perp_x, ty - tick_half * perp_y),
                    (tx + tick_half * perp_x, ty + tick_half * perp_y),
                ],
                fill=color,
                width=max(2, round(width * 0.6)),
            )

    def _draw_ship_icon(
        self, draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, color: Tuple
    ):
        polygons = _load_svg_icon_polygons(_FERRY_SVG_PATH)
        if not self._draw_svg_icon(draw, polygons, cx, cy, size, color):
            self._draw_ship_icon_fallback(draw, cx, cy, size, color)

    # [NOTE] [Animation] Car/plane silhouettes below (and this ship fallback) are all hand-tuned polygons expressed as fractions of `half` (size/2) around (cx, cy) — proportions were chosen by eye to read as a recognizable icon at small sizes, not derived from any real vehicle geometry.
    def _draw_ship_icon_fallback(
        self, draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, color: Tuple
    ):
        left, top = cx - size / 2, cy - size / 2

        def pt(nx: float, ny: float) -> Tuple[float, float]:
            return (left + nx * size, top + ny * size)

        white = (255, 255, 255, 255) if len(color) == 4 else (255, 255, 255)

        draw.polygon(
            [pt(0.431, 0.250), pt(0.4625, 0.250), pt(0.369, 0.3375)], fill=color
        )
        draw.polygon(
            [pt(0.621, 0.1875), pt(0.735, 0.1875), pt(0.735, 0.255), pt(0.621, 0.255)],
            fill=color,
        )
        draw.polygon(
            [pt(0.621, 0.271), pt(0.735, 0.271), pt(0.735, 0.3375), pt(0.621, 0.3375)],
            fill=color,
        )
        draw.polygon(
            [
                pt(0.294, 0.3375), pt(0.819, 0.3375), pt(0.819, 0.4375),
                pt(0.8625, 0.4375), pt(0.8625, 0.481), pt(0.95, 0.481),
                pt(0.95, 0.5375), pt(0.156, 0.5375),
            ],
            fill=color,
        )
        draw.polygon(
            [pt(0.0, 0.575), pt(1.0, 0.575), pt(0.8625, 0.8125), pt(0.1375, 0.8125)],
            fill=color,
        )

        win = 0.045 * size
        win_y = pt(0, 0.4375)[1]
        for wx_n in (0.365, 0.4525, 0.54, 0.6275):
            wx = pt(wx_n, 0)[0]
            draw.rectangle(
                [wx - win / 2, win_y - win / 2, wx + win / 2, win_y + win / 2],
                fill=white,
            )

    def _draw_car_icon(
        self, draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, color: Tuple
    ):
        polygons = _load_svg_icon_polygons(_CAR_SVG_PATH)
        if not self._draw_svg_icon(draw, polygons, cx, cy, size, color):
            self._draw_car_icon_fallback(draw, cx, cy, size, color)

    def _draw_car_icon_fallback(
        self, draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, color: Tuple
    ):
        half = size / 2
        width = max(2, size // 12)
        draw.rounded_rectangle(
            [cx - half, cy - half * 0.2, cx + half, cy + half * 0.4],
            radius=size // 8,
            outline=color,
            width=width,
        )
        wheel_r = size / 8
        for wx in (cx - half * 0.55, cx + half * 0.55):
            draw.ellipse(
                [
                    wx - wheel_r, cy + half * 0.4 - wheel_r,
                    wx + wheel_r, cy + half * 0.4 + wheel_r,
                ],
                fill=color,
            )

    def _draw_plane_icon(
        self, draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, color: Tuple
    ):
        half = size / 2
        width = max(2, size // 12)
        draw.line([(cx - half, cy), (cx + half * 0.6, cy)], fill=color, width=width)
        draw.line(
            [(cx - half * 0.1, cy - half * 0.7), (cx - half * 0.1, cy + half * 0.7)],
            fill=color,
            width=width,
        )
        draw.polygon(
            [
                (cx + half, cy),
                (cx + half * 0.45, cy - half * 0.35),
                (cx + half * 0.45, cy + half * 0.35),
            ],
            fill=color,
        )

    def _draw_mode_icon(
        self,
        draw: ImageDraw.ImageDraw,
        mode: str,
        cx: int,
        cy: int,
        size: int,
        color: Tuple,
    ):
        # [NOTE] [Animation] Unrecognized/empty modes silently fall back to the walking icon rather than raising or drawing nothing.
        key = (mode or "").lower()
        if key in ("ferry", "ship", "boat"):
            self._draw_ship_icon(draw, cx, cy, size, color)
        elif key in ("car", "driving"):
            self._draw_car_icon(draw, cx, cy, size, color)
        elif key == "airplane":
            self._draw_plane_icon(draw, cx, cy, size, color)
        else:
            self._draw_walking_icon(draw, cx, cy, size, color)
