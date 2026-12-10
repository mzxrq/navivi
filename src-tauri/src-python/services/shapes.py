"""The shape of a banner or page section, in fractions of its box. No shape = rectangle.

`{"kind": "ellipse"}` or `{"kind": "polygon", "points": [[x, y], ...], "round": r}`; `round` is a share of the box's
shorter side. src/features/page/shapes.ts is the same rule for the editor."""
from __future__ import annotations

import math
from typing import List, Optional, Tuple

_CORNER_STEPS = 8
_ELLIPSE_POINTS = 64


def _number(value, top: float) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= top


def problem(shape) -> Optional[str]:
    """What is wrong with `shape`, or None when it can be used."""
    if not isinstance(shape, dict) or shape.get("kind") not in ("ellipse", "polygon"):
        return "shape must be an ellipse or a polygon"
    if shape["kind"] == "ellipse":
        return None
    points = shape.get("points")
    if not isinstance(points, list) or not 3 <= len(points) <= 8:
        return "a polygon needs 3 to 8 points"
    if not all(isinstance(p, list) and len(p) == 2 and _number(p[0], 1) and _number(p[1], 1) for p in points):
        return "every point must be [x, y], each 0-1"
    if not _number(shape.get("round", 0), 0.5):
        return "round must be 0-0.5"
    return None


def outline(shape: dict, width: float, height: float) -> List[Tuple[float, float]]:
    """The px points round a valid `shape` in a `width` x `height` box."""
    if shape["kind"] == "ellipse":
        angles = (2 * math.pi * i / _ELLIPSE_POINTS - math.pi / 2 for i in range(_ELLIPSE_POINTS))
        return [_px(width / 2 * (1 + math.cos(a)), height / 2 * (1 + math.sin(a))) for a in angles]
    corners = [(x * width, y * height) for x, y in shape["points"]]
    radius = shape.get("round", 0) * min(width, height)
    if not radius:
        return [_px(*p) for p in corners]
    out = []
    for i, corner in enumerate(corners):
        before, after = corners[i - 1], corners[(i + 1) % len(corners)]
        cut = min(radius, math.dist(corner, before) / 2, math.dist(corner, after) / 2)
        a, b = _toward(corner, before, cut), _toward(corner, after, cut)
        for step in range(_CORNER_STEPS + 1):
            t = step / _CORNER_STEPS
            out.append(_px(*((1 - t) ** 2 * a[k] + 2 * t * (1 - t) * corner[k] + t ** 2 * b[k] for k in (0, 1))))
    return out


def _toward(start, end, distance: float):
    length = math.dist(start, end)
    share = distance / length if length else 0
    return start[0] + (end[0] - start[0]) * share, start[1] + (end[1] - start[1]) * share


def _px(x: float, y: float) -> Tuple[float, float]:
    return round(x, 2) + 0.0, round(y, 2) + 0.0  # + 0.0: no -0.0
