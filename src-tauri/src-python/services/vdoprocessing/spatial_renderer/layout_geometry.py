"""Geometry helpers of the card layouts: leader crossings, route cells, clusters."""

import math
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy.spatial import ConvexHull, QhullError

from services import tuning

from services.vdoprocessing.overview_model import (
    Place,
)


# Archimedean-spiral search step sizes used by _layout_beside_popups's
# free_spot — how far the radius grows and the angle advances per
# iteration while probing outward for a free card spot.
_SPIRAL_RADIUS_STEP_PX = 5.0
_SPIRAL_ANGLE_STEP_RAD = 0.45
CARD_STAYS_SECONDS = 3600.0  # "until the end" for a card that stays
# How close a candidate leader line may pass to a route point before it's
# treated as visibly crossing the route (px) — see _leader_crosses_route.
_ROUTE_CROSS_TOLERANCE_PX = 6.0
# A small buffer on top of the raw rectangles so two cards end up with a visible gap between
# them instead of just touching edge-to-edge (which, at video resolution, reads as overlapping
# even though it technically isn't).
_BESIDE_CARD_GAP = 14
# The pin's own drawn silhouette sits this far below its centre (see _BesideSpace.above_is_clear).
_BESIDE_PIN_FOOT_PX = 4.0


def zoom_card_alphas(ease: float) -> Tuple[float, float]:
    """(opacity at its whole-map spot, opacity at its zoomed spot) of a standing card while a camera zoom is `ease`
    (0..1) of the way in: it fades out at one and in at the other, so cards never slide across each other. A card
    whose pin is out of the zoomed view has no zoomed spot: it is gone until the camera is back."""
    return max(0.0, 1.0 - 2.0 * ease), max(0.0, 2.0 * ease - 1.0)


def _anchor_point(
    pin_x: float, pin_y: float, bx: float, by: float, card_w: float, card_h: float
) -> Tuple[float, float]:
    """Where a leader line actually meets its card: the pin clamped onto
    the card box's nearest edge — matches render_popup_box's own anchor
    exactly (popup_box.py's anchor_x/anchor_y). Shared (module-level, not
    a method) so both layout functions below check crossings against the
    same line the frame will actually draw, not an approximation (e.g. the
    box center) that could clear a crossing check the real drawn line
    doesn't."""
    return (
        min(max(pin_x, bx), bx + card_w),
        min(max(pin_y, by), by + card_h),
    )


def _segments_intersect(
    ax0: float, ay0: float, ax1: float, ay1: float,
    bx0: float, by0: float, bx1: float, by1: float,
) -> bool:
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    p, q, r, s = (ax0, ay0), (ax1, ay1), (bx0, by0), (bx1, by1)
    d1, d2 = cross(r, s, p), cross(r, s, q)
    d3, d4 = cross(p, q, r), cross(p, q, s)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def _leader_crosses_placed(
    polyline: List[Tuple[float, float]],
    placed: List[Tuple[float, float, float, float]],
    placed_lines: List[List[Tuple[float, float]]],
) -> bool:
    """Checks every segment of a candidate leader-line polyline (pin -> its
    own card's real anchor point) against every OTHER already-placed
    card's box edges AND every other already-placed popup's own leader-
    line polyline — a candidate whose line would visually cut across a
    different card, or simply cross another line out in the open, should
    be deprioritized by the caller even when the candidate box itself
    doesn't overlap anything. Takes a polyline (not just a single
    straight segment) so a caller with a multi-point leader line (pin ->
    an intermediate routing point -> card) can still be checked the same
    way as a plain 2-point pin -> card line."""
    for (ax0, ay0), (ax1, ay1) in zip(polyline[:-1], polyline[1:]):
        for (rx0, ry0, rx1, ry1) in placed:
            edges = (
                (rx0, ry0, rx1, ry0), (rx1, ry0, rx1, ry1),
                (rx1, ry1, rx0, ry1), (rx0, ry1, rx0, ry0),
            )
            if any(
                _segments_intersect(ax0, ay0, ax1, ay1, ex0, ey0, ex1, ey1)
                for ex0, ey0, ex1, ey1 in edges
            ):
                return True
        for placed_poly in placed_lines:
            for (bx0, by0), (bx1, by1) in zip(placed_poly[:-1], placed_poly[1:]):
                if _segments_intersect(ax0, ay0, ax1, ay1, bx0, by0, bx1, by1):
                    return True
    return False


def _segment_hits_box(
    x0: float, y0: float, x1: float, y1: float,
    box: Tuple[float, float, float, float],
) -> bool:
    """Whether a leader's straight leg runs into a card's box. Only the horizontal and vertical
    legs an elbow is made of (see render_popup_box), so an overlap test on the leg's own
    bounding box is exact — no general segment/rectangle clipping needed."""
    bx0, by0, bx1, by1 = box
    return (
        min(x0, x1) < bx1 and max(x0, x1) > bx0
        and min(y0, y1) < by1 and max(y0, y1) > by0
    )


def _leader_crosses_route(
    ax0: float, ay0: float, ax1: float, ay1: float,
    route_x: Optional[np.ndarray], route_y: Optional[np.ndarray],
) -> bool:
    """Whether a candidate leader line (pin -> card anchor) passes close to
    the route line itself. `route_obstacles` is a decimated point array,
    not a polyline, so this samples points along the candidate segment and
    checks each one against every route point's proximity — the same
    "sample points, check proximity" idea free_spot's own overlaps() already
    uses for its box-vs-route check, applied to the line instead of the
    box. Deliberately out of scope until now (see _layout_beside_popups'
    own docstring) — this is what fixes leader lines visibly crossing the
    route line on the map."""
    if route_x is None or len(route_x) == 0:
        return False
    length = math.hypot(ax1 - ax0, ay1 - ay0)
    if length < 1.0:
        return False
    steps = max(1, int(length / _ROUTE_CROSS_TOLERANCE_PX))
    t = np.linspace(0.0, 1.0, steps + 1)
    pts_x = ax0 + (ax1 - ax0) * t
    pts_y = ay0 + (ay1 - ay0) * t
    close = (
        (np.abs(pts_x[:, None] - route_x[None, :]) <= _ROUTE_CROSS_TOLERANCE_PX)
        & (np.abs(pts_y[:, None] - route_y[None, :]) <= _ROUTE_CROSS_TOLERANCE_PX)
    )
    return bool(np.any(close))


def _route_cells(
    route_x: np.ndarray, route_y: np.ndarray, cell: float
) -> Tuple[np.ndarray, int, int]:
    """The route painted into a coarse boolean grid, one cell per
    _ROUTE_CROSS_TOLERANCE_PX and grown by a cell all round. Scoring every
    pin-to-slot leader against every route point directly is tens of
    millions of comparisons on a real route; a lookup per sampled point is
    a few thousand."""
    gw = int(route_x.max() / cell) + 3
    gh = int(route_y.max() / cell) + 3
    grid = np.zeros((gh, gw), dtype=bool)
    grid[
        np.clip((route_y / cell).astype(int), 0, gh - 1),
        np.clip((route_x / cell).astype(int), 0, gw - 1),
    ] = True
    grown = grid.copy()
    grown[:, :-1] |= grid[:, 1:]
    grown[:, 1:] |= grid[:, :-1]
    grown[:-1] |= grown[1:].copy()
    grown[1:] |= grown[:-1].copy()
    return grown, gw, gh


def _segment_hits_route(
    grid: np.ndarray, gw: int, gh: int, cell: float,
    x0: float, y0: float, x1: float, y1: float,
) -> bool:
    """Whether the straight line from (x0, y0) to (x1, y1) runs over the
    route, read off _route_cells' grid."""
    length = math.hypot(x1 - x0, y1 - y0)
    if length < 1.0:
        return False
    t = np.linspace(0.0, 1.0, max(2, int(length / cell) + 1))
    gx = np.clip(((x0 + (x1 - x0) * t) / cell).astype(int), 0, gw - 1)
    gy = np.clip(((y0 + (y1 - y0) * t) / cell).astype(int), 0, gh - 1)
    return bool(grid[gy, gx].any())


def _leader_over_route(
    px: float, py: float, ax: float, ay: float,
    grid: np.ndarray, gw: int, gh: int, cell: float, skip: float,
) -> bool:
    """Whether the leader drawn from a pin at (px, py) to a card anchor at
    (ax, ay) would run over the route. The drawn line is an ELBOW, not a
    straight line (see _layout_recap_cards' leader_via), and it is the
    elbow's long leg that ends up running ALONG the route — so both of the
    two bends the draw chooses between are tested, and only a leader where
    neither is clear counts. The first `skip` pixels out of the pin are
    ignored: a stop sits ON the route, so its own spot always reads as
    "over the line"."""

    def bend(vx: float, vy: float) -> bool:
        leg = math.hypot(vx - px, vy - py)
        t0 = min(1.0, skip / leg) if leg > skip else 1.0
        return _segment_hits_route(
            grid, gw, gh, cell, px + (vx - px) * t0, py + (vy - py) * t0, vx, vy
        ) or _segment_hits_route(grid, gw, gh, cell, vx, vy, ax, ay)

    return bend(ax, py) and bend(px, ay)


def _cluster_points_by_distance(
    points: List[Tuple[float, float]], link_dist: float
) -> List[List[int]]:
    """Groups point INDICES into clusters via union-find: two points join
    the same cluster if within `link_dist` of each other, directly or
    transitively through a chain of other points — so a tight run of
    waypoints (e.g. several attractions on the same small island) forms
    one cluster even though the two farthest-apart members of it might
    exceed link_dist on their own. Used to detect the "many pins packed
    into a small area" case where individual straight leader lines
    tangle no matter how carefully each one is placed (see
    _padded_boundary's own docstring for the fix)."""
    n = len(points)
    parent = list(range(n))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for i in range(n):
        for j in range(i + 1, n):
            if math.hypot(points[i][0] - points[j][0], points[i][1] - points[j][1]) <= link_dist:
                union(i, j)

    groups: Dict[int, List[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())


def _padded_boundary(points: List[Tuple[float, float]], padding: float) -> List[Tuple[float, float]]:
    """A closed polygon comfortably wrapping every point in `points` plus
    `padding` px of clearance on every side — the convex hull of the
    cluster, pushed outward from its own centroid. Falls back to a
    padded circle around the centroid when the points are collinear (a
    degenerate hull ConvexHull can't wrap) or when there are fewer than
    3 points to hull at all.

    Every line in a tight cluster first travels to the NEAREST point on
    this shared outer boundary (see _nearest_point_on_polygon), then out
    to its card from there, instead of anchoring straight at the pin —
    measured (on a real dense cluster) to reduce total leader-line
    crossings across the whole map from 6 to 4 versus anchoring every
    line straight at its own pin."""
    pts = np.asarray(points, dtype=float)
    centroid = pts.mean(axis=0)
    if len(pts) >= 3:
        try:
            hull = ConvexHull(pts)
            hull_pts = pts[hull.vertices]
            if len(hull_pts) >= 3:
                polygon = []
                for p in hull_pts:
                    direction = p - centroid
                    norm = float(np.hypot(direction[0], direction[1]))
                    pushed = p if norm < 1e-6 else p + (direction / norm) * padding
                    polygon.append((float(pushed[0]), float(pushed[1])))
                return polygon
        except QhullError:
            pass
    max_r = max(float(np.hypot(p[0] - centroid[0], p[1] - centroid[1])) for p in pts) + padding
    max_r = max(max_r, padding)
    n_samples = 16
    return [
        (
            float(centroid[0] + max_r * math.cos(2 * math.pi * i / n_samples)),
            float(centroid[1] + max_r * math.sin(2 * math.pi * i / n_samples)),
        )
        for i in range(n_samples)
    ]


def _closest_point_on_segment(
    ax: float, ay: float, bx: float, by: float, px: float, py: float
) -> Tuple[float, float]:
    dx, dy = bx - ax, by - ay
    len_sq = dx * dx + dy * dy
    if len_sq < 1e-9:
        return (ax, ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len_sq))
    return (ax + t * dx, ay + t * dy)


def _nearest_point_on_polygon(
    polygon: List[Tuple[float, float]], target: Tuple[float, float]
) -> Tuple[float, float]:
    tx, ty = target
    best_pt, best_dist = polygon[0], float("inf")
    n = len(polygon)
    for i in range(n):
        ax, ay = polygon[i]
        bx, by = polygon[(i + 1) % n]
        pt = _closest_point_on_segment(ax, ay, bx, by, tx, ty)
        d = math.hypot(pt[0] - tx, pt[1] - ty)
        if d < best_dist:
            best_dist, best_pt = d, pt
    return best_pt


def _card_bottom_limit(h: float, margin: float) -> float:
    """The lowest y a card may reach: above the margin and the band kept free for the captions."""
    return h * (1.0 - tuning.OVERVIEW_BOTTOM_CARD_CLEARANCE) - margin


def _recap_cards_pin_of(popup: Dict) -> Tuple[float, float]:
    return Place.from_popup(popup).pin


def _recap_popups_pin(popup: Dict) -> Tuple[float, float]:
    return Place.from_popup(popup).pin


def _recap_popups_clusters(
    group: List[Dict], marker_radius: float
) -> Tuple[Dict[int, Tuple[float, float]], Dict[int, Tuple[float, float]]]:
    """Tight-cluster detection: route lines around the cluster's own outer
    edge instead of straight through its middle. Returns (hull anchor,
    cluster centroid) keyed by id(popup)."""
    pin_positions: List[Tuple[float, float]] = [_recap_popups_pin(bp["popup"]) for bp in group]
    link_dist = marker_radius * 3.0
    hull_padding = marker_radius + 24.0
    hull_anchor_by_id: Dict[int, Tuple[float, float]] = {}
    cluster_centroid_by_id: Dict[int, Tuple[float, float]] = {}
    for idxs in _cluster_points_by_distance(pin_positions, link_dist):
        if len(idxs) < 3:
            continue
        cluster_pts = [pin_positions[i] for i in idxs]
        boundary = _padded_boundary(cluster_pts, hull_padding)
        cx = sum(p[0] for p in cluster_pts) / len(cluster_pts)
        cy = sum(p[1] for p in cluster_pts) / len(cluster_pts)
        for i in idxs:
            popup_id = id(group[i]["popup"])
            hull_anchor_by_id[popup_id] = _nearest_point_on_polygon(boundary, pin_positions[i])
            cluster_centroid_by_id[popup_id] = (cx, cy)
    return hull_anchor_by_id, cluster_centroid_by_id


def _recap_popups_angular_order(group: List[Dict], w: int, h: int) -> List[Dict]:
    pins = [_recap_popups_pin(bp["popup"]) for bp in group]
    xs = [p[0] for p in pins]
    ys = [p[1] for p in pins]
    centroid_x = sum(xs) / len(xs) if xs else w / 2
    centroid_y = sum(ys) / len(ys) if ys else h / 2
    return sorted(
        group,
        key=lambda bp: math.atan2(
            _recap_popups_pin(bp["popup"])[1] - centroid_y,
            _recap_popups_pin(bp["popup"])[0] - centroid_x,
        ),
    )


def _recap_popups_search_origin(
    via: Tuple[float, float], centroid: Tuple[float, float], marker_radius: float
) -> Tuple[float, float]:
    """Push the search's own starting point further outward from the
    cluster centroid, past the padded hull, so cards seed OUTSIDE the
    boundary (a halo around the cluster) rather than right on its edge."""
    dx, dy = via[0] - centroid[0], via[1] - centroid[1]
    norm = math.hypot(dx, dy) or 1.0
    push = marker_radius + 20.0
    return (via[0] + dx / norm * push, via[1] + dy / norm * push)


class _RecapCardsGeom:
    """The lattice cells one `_layout_recap_cards` call works in, and the route's cell
    grid its leaders are tested against. `card_hs` (each card's own height) is set
    once the cards to place are known."""

    def __init__(self, slots, card_w, card_h, leaders, route_obstacles, marker_radius):
        self.slots = slots
        self.card_w = card_w
        self.card_h = card_h
        self.leaders = leaders
        self.card_hs: List[float] = []
        self.route_pen = self.pin_pen = np.zeros(len(slots))
        self.cell = _ROUTE_CROSS_TOLERANCE_PX
        self.skip = float(marker_radius) + self.cell
        self.grid = self.gw = self.gh = None
        if route_obstacles is not None and len(route_obstacles):
            self.grid, self.gw, self.gh = _route_cells(
                route_obstacles[:, 0], route_obstacles[:, 1], self.cell
            )

    def centre(self, s: int) -> Tuple[float, float]:
        return self.slots[s][0] + self.card_w / 2.0, self.slots[s][1] + self.card_h / 2.0

    def d2(self, s: int, to: Tuple[float, float]) -> float:
        cx_, cy_ = self.centre(s)
        return (cx_ - to[0]) ** 2 + (cy_ - to[1]) ** 2

    def leader_hits(self, px_: float, py_: float, sidx: int) -> bool:
        """Whether the leader from (px_, py_) to this slot would be drawn
        over the route (see _leader_over_route). No leader, nothing to hit."""
        if self.grid is None or not self.leaders:
            return False
        sx_, sy_ = self.slots[sidx]
        ax_, ay_ = _anchor_point(px_, py_, sx_, sy_, self.card_w, self.card_h)
        return _leader_over_route(
            px_, py_, ax_, ay_, self.grid, self.gw, self.gh, self.cell, self.skip
        )
