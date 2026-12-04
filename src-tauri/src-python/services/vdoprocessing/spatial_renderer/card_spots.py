"""The overview's cards placed freely round their pins (docs/OVERVIEW_RULES.md 8.18, approved 2026-11-27).

Every card is one given size. No card covers the route line, a pin, a panel or another card. A leader (a straight line
from a pin to the nearest point of its card) is at most OVERVIEW_CARD_MAX_LEADER_PX long, crosses or lies on no other
leader, passes under no card and over no other pin. A leader runs over the drawn route (`route_line`) only when no
arrangement is found without it (_keep_off_route). A card prefers the side facing away
from its group of pins. `place_cards` returns None when it finds no such arrangement at that size.

The search is deterministic and bounded by counts (never by time: the same inputs must give the same video)."""
import math
from typing import List, Optional, Sequence, Tuple

import numpy as np

from services import tuning

Point = Tuple[float, float]
Box = Tuple[float, float, float, float]

_CELL = 4  # the occupancy grid's resolution, px
_STEP = 8  # px between the card spots tried
_TRIES = 40  # spots tried for one pin before the order is changed
_RESTARTS = 10  # orders tried at one size
_FORCE_TRIES = 2  # cards forced back onto a clear leader after the arrangement, at most (_keep_off_route)
_SAME_PIN_PX = 26  # leaders from pins this close may meet where they start
_OWN_PIN_PX = 45  # a leader's start, never tested against other pins
_SHORT_LEADER_PX = 65  # a leader this short is not tested against other pins at all


def _point_to_segment(p, a, b) -> np.ndarray:
    ab = b - a
    n = (ab ** 2).sum(-1)
    t = np.clip(((p - a) * ab).sum(-1) / np.where(n == 0, 1, n), 0, 1)
    v = p - a - t[..., None] * ab
    return np.hypot(v[..., 0], v[..., 1])


def _side(a, b, c) -> np.ndarray:
    return (b[..., 0] - a[..., 0]) * (c[..., 1] - a[..., 1]) - (b[..., 1] - a[..., 1]) * (c[..., 0] - a[..., 0])


def _proper_cross(p1, q1, p2, q2) -> np.ndarray:
    return (_side(p1, q1, p2) * _side(p1, q1, q2) < 0) & (_side(p2, q2, p1) * _side(p2, q2, q1) < 0)


def _crosses(p1: np.ndarray, q1: np.ndarray, p2: np.ndarray, q2: np.ndarray) -> np.ndarray:
    """Which of the leaders p1-q1[k] cross, or run within a few px of, the leader p2-q2. Leaders from pins that are
    close together anyway are compared only away from their starts."""
    gap = math.dist(p1, p2)
    p1 = np.broadcast_to(p1, q1.shape)
    hit = _proper_cross(p1, q1, p2, q2) if gap >= _SAME_PIN_PX else np.zeros(len(q1), bool)
    compared = np.ones(len(q1), bool)
    clear = 2.5 * _SAME_PIN_PX
    if gap < clear:
        d2 = math.dist(p2, q2)
        if d2 <= clear:
            return hit
        d1 = np.hypot(*(q1 - p1).T)
        compared = d1 > clear
        p2 = p2 + (q2 - p2) * clear / d2
        p1 = p1 + (q1 - p1) * (clear / np.where(compared, d1, 1))[:, None]
        hit |= compared & _proper_cross(p1, q1, p2, q2)
    near = np.minimum.reduce([_point_to_segment(p1, p2, q2), _point_to_segment(q1, p2, q2),
                              _point_to_segment(p2, p1, q1), _point_to_segment(q2, p1, q1)]) < 6
    return hit | (compared & near)


def crossing(p1: Point, q1: Point, p2: Point, q2: Point) -> bool:
    """Whether the leaders p1-q1 and p2-q2 cross, or run within a few px of each other."""
    p1, q1, p2, q2 = (np.array(v, float) for v in (p1, q1, p2, q2))
    return bool(_crosses(p1, q1[None], p2, q2)[0])


def _under(pin: np.ndarray, end: np.ndarray, box: np.ndarray) -> np.ndarray:
    """Which leaders pin-end enter which boxes (grown 3 px), broadcast over either."""
    t0, t1, outside = 0.0, 0.98, False
    for k in (0, 1):
        p, d = pin[..., k], end[..., k] - pin[..., k]
        lo, hi = box[..., k] - 3, box[..., k + 2] + 3
        flat = np.abs(d) < 1e-9
        div = np.where(flat, 1.0, d)
        a, b = (lo - p) / div, (hi - p) / div
        t0 = np.maximum(t0, np.where(flat, 0.0, np.minimum(a, b)))
        t1 = np.minimum(t1, np.where(flat, 0.98, np.maximum(a, b)))
        outside = outside | (flat & ((p <= lo) | (p >= hi)))
    return (t0 < t1) & ~outside


class _Grid:
    """What a card must keep off, as a grid of occupied cells."""

    def __init__(self, cells: np.ndarray):
        self.cells = cells
        self._sums: Optional[np.ndarray] = None

    @classmethod
    def empty(cls, w: int, h: int) -> "_Grid":
        return cls(np.zeros((h // _CELL + 1, w // _CELL + 1), dtype=np.int32))

    def stamp(self, x0: float, y0: float, x1: float, y1: float) -> None:
        rows, cols = self.cells.shape
        c0, r0 = max(0, int(x0 // _CELL)), max(0, int(y0 // _CELL))
        c1, r1 = min(cols, int(math.ceil(x1 / _CELL))), min(rows, int(math.ceil(y1 / _CELL)))
        if c1 > c0 and r1 > r0:
            self.cells[r0:r1, c0:c1] = 1
            self._sums = None

    def clear(self, x: np.ndarray, y: np.ndarray, cw: float, ch: float) -> np.ndarray:
        """Which of the cw x ch boxes at (x, y) - all inside the frame - cover no occupied cell."""
        if self._sums is None:
            self._sums = np.pad(self.cells.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        c0, r0 = (x // _CELL).astype(int), (y // _CELL).astype(int)
        c1, r1 = np.ceil((x + cw) / _CELL).astype(int), np.ceil((y + ch) / _CELL).astype(int)
        s = self._sums
        return s[r1, c1] - s[r0, c1] - s[r1, c0] + s[r0, c0] == 0


def densify(path, step: float = 6.0) -> np.ndarray:
    """A drawn route resampled every `step` px: a ferry leg is one long segment whose own points are only its ends,
    so a card on the middle of it counted as covering no route."""
    path = np.asarray(path, dtype=float)
    if len(path) < 2:
        return path
    along = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])
    at = np.append(np.arange(0.0, along[-1], step), along[-1])
    return np.column_stack([np.interp(at, along, path[:, i]) for i in (0, 1)])


def _groups(pins: List[Point], link: float) -> List[List[int]]:
    """Pins chained together by gaps under `link`, the biggest group first."""
    left, out = list(range(len(pins))), []
    while left:
        group, queue = [], [left.pop(0)]
        while queue:
            i = queue.pop()
            group.append(i)
            near = [j for j in left if math.dist(pins[i], pins[j]) < link]
            left = [j for j in left if j not in near]
            queue += near
        out.append(sorted(group))
    return sorted(out, key=len, reverse=True)


def place_cards(
    pins: Sequence[Point], w: int, h: int, reserved: Optional[Sequence[Box]], route: Optional[np.ndarray],
    marker_radius: float, card_w: int, card_h: int, others: Sequence[Point] = (),
    route_line: Optional[np.ndarray] = None, max_leader: Optional[int] = None,
) -> Optional[List[Box]]:
    """One card_w x card_h box per pin (card_w: one width, or one per pin), in pin order, or None. `reserved` are the frame's panels; `route` the
    route line's pixel points, dense enough that none of it hides between two; `others` the pins that get no card
    here, which cards and leaders keep off all the same."""
    pins = [(float(x), float(y)) for x, y in pins]
    if not pins:
        return []
    groups = _groups(pins, tuning.OVERVIEW_CARD_GROUP_LINK_PX * h / 1080)
    if len(groups[0]) > tuning.OVERVIEW_CARD_FREE_MAX_PINS:  # the biggest group comes first
        return None
    scale, r = h / 1080, float(marker_radius)
    gap = tuning.OVERVIEW_CARD_GAP_PX * scale
    grid = _Grid.empty(w, h)
    lane = _Grid.empty(w, h)  # the route line alone, for the leaders' sake
    for box in reserved or ():
        grid.stamp(*box)
    if route is not None:
        pad = tuning.OVERVIEW_CARD_ROUTE_PAD_PX * scale
        for x, y in np.asarray(route, dtype=float):
            grid.stamp(x - pad, y - pad, x + pad, y + pad)
    # The leaders keep off the DRAWN line only: `route` also carries keep-off points that are not on the map.
    if route_line is not None:
        for x, y in np.asarray(route_line, dtype=float):
            lane.stamp(x - 3 * scale, y - 3 * scale, x + 3 * scale, y + 3 * scale)
    pad = 6 * scale
    extra = np.array([(float(x), float(y)) for x, y in others]).reshape(-1, 2)
    for x, y in pins + extra.tolist():  # a teardrop stands above its point
        grid.stamp(x - 1.2 * r - pad, y - 3.0 * r - pad, x + 1.2 * r + pad, y + 0.5 * r + pad)

    at = np.array(pins)
    heads = at - (0, 1.8 * r)
    middle, alone = np.zeros_like(at), np.zeros(len(pins), bool)
    for group in groups:
        middle[group], alone[group] = at[group].mean(0), len(group) == 1
    widths = np.broadcast_to(card_w, len(pins))
    spots = []
    for i, pin in enumerate(at):
        apart = extra[np.hypot(*(extra - pin).T) >= _SAME_PIN_PX]  # one on its own spot cannot be avoided
        keep_off = np.vstack([np.delete(heads, i, 0), apart - (0, 1.8 * r)])
        boxes, ends = _spots(grid, pin, keep_off, r, w, h, int(widths[i]), int(card_h),
                             max_leader or tuning.OVERVIEW_CARD_MAX_LEADER_PX)
        if not len(boxes):
            return None
        spots.append(_preferred(pin, None if alone[i] else pin - middle[i], boxes, ends, scale, lane))

    placed, _ = _arrange(at, spots, gap)
    if placed is not None and route_line is not None:
        placed = _keep_off_route(at, spots, [_crosses_route(p, e, lane, scale) for p, (_, e) in zip(at, spots)],
                                 gap) or placed
    return None if placed is None else [tuple(float(v) for v in placed[i]) for i in range(len(pins))]


def _arrange(pins: np.ndarray, spots: list, gap: float) -> Tuple[Optional[dict], Optional[int]]:
    """`_deal` over a few orders, the most hemmed-in pin first; (None, the pin last left with none) when all fail."""
    order, stuck = sorted(range(len(pins)), key=lambda i: len(spots[i][0])), None
    for _ in range(_RESTARTS):
        placed, stuck = _deal(pins, spots, order, gap)
        if placed is not None:
            return placed, None
        order.remove(stuck)
        order.insert(0, stuck)
    return None, stuck


def _keep_off_route(pins: np.ndarray, spots: list, crossed: List[np.ndarray], gap: float) -> Optional[dict]:
    """`_relax_onto_route`, then each card still across the route in turn forced onto a clear leader, kept whenever
    fewer leaders cross that way: relaxing one card at a time can give up on the wrong one."""
    def across(found: dict) -> List[int]:
        return [i for i in sorted(found) if crossed[i][(spots[i][0] == found[i]).all(1)].any()]

    best = _relax_onto_route(pins, spots, crossed, gap)
    forced: set = set()
    tries = _FORCE_TRIES  # a count, not a time: the same inputs must give the same video
    while best is not None and tries > 0:
        for i in across(best):
            if crossed[i].all() or tries <= 0:
                continue
            tries -= 1
            keep = forced | {i}
            fixed = [(b[~crossed[k]], e[~crossed[k]]) if k in keep else (b, e) for k, (b, e) in enumerate(spots)]
            left = [crossed[k][~crossed[k]] if k in keep else crossed[k] for k in range(len(spots))]
            found = _relax_onto_route(pins, fixed, left, gap) or _arrange(pins, fixed, gap)[0]
            if found is not None and len(across(found)) < len(across(best)):
                best, forced = found, keep
                break
        else:
            break
    return best


def _relax_onto_route(pins: np.ndarray, spots: list, crossed: List[np.ndarray], gap: float) -> Optional[dict]:
    """An arrangement where every card that has a spot with a leader clear of the route uses one. A card is let
    across the route again, one at a time, only while no arrangement is found without it."""
    held = {i: (boxes[~hit], ends[~hit]) for i, ((boxes, ends), hit) in enumerate(zip(spots, crossed))
            if hit.any() and not hit.all()}
    while held:
        placed, stuck = _arrange(pins, [held.get(i, spots[i]) for i in range(len(pins))], gap)
        if placed is not None:
            return placed
        del held[stuck if stuck in held else min(held, key=lambda i: len(held[i][0]))]
    return None


def _spots(grid: _Grid, pin: np.ndarray, others: np.ndarray, r: float, w: int, h: int, cw: int, ch: int, max_leader: int):
    """(boxes, leader ends) of every clear card spot within a leader's reach of `pin` whose leader passes over none
    of the `others` pin heads."""
    reach = max_leader * h / 1080
    margin = tuning.OVERVIEW_CARD_EDGE_PX * h / 1080
    px, py = pin
    xs = np.arange(max(margin, px - reach - cw), min(w - margin - cw, px + reach) + 1, _STEP)
    ys = np.arange(max(margin, py - reach - ch), min(h - margin - ch, py + reach) + 1, _STEP)
    x, y = (v.ravel() for v in np.meshgrid(xs, ys))
    ends = np.stack([np.clip(px, x, x + cw), np.clip(py, y, y + ch)], 1)
    length = np.hypot(ends[:, 0] - px, ends[:, 1] - py)
    keep = length <= reach
    keep[keep] = grid.clear(x[keep], y[keep], cw, ch)
    x, y, ends, length = x[keep], y[keep], ends[keep], length[keep]
    start = pin + (ends - pin) * np.minimum(1, _OWN_PIN_PX / np.maximum(length, 1e-9))[:, None]
    over = np.zeros(len(length), bool)
    for head in others:
        over |= (length > _SHORT_LEADER_PX) & (_point_to_segment(head, start, ends) < r)
    return np.stack([x, y, x + cw, y + ch], 1)[~over], ends[~over]


def _crosses_route(pin: np.ndarray, ends: np.ndarray, lane: _Grid, scale: float) -> np.ndarray:
    """Which leaders (pin to each of `ends`) run over the route line: sampled along their length, past the pin's own
    start (the pin stands on the line)."""
    length = np.hypot(*(ends - pin).T)
    start = pin + (ends - pin) * np.minimum(1, _OWN_PIN_PX * scale / np.maximum(length, 1e-9))[:, None]
    hit = np.zeros(len(ends), bool)
    rows, cols = lane.cells.shape
    # sampled no further apart than a cell, or a leader could step right over the line and pass for clear
    for t in np.linspace(0.0, 1.0, int(math.ceil(float(length.max(initial=0.0)) / _CELL)) + 1):
        p = start + (ends - start) * t
        r = np.clip((p[:, 1] // _CELL).astype(int), 0, rows - 1)
        c = np.clip((p[:, 0] // _CELL).astype(int), 0, cols - 1)
        hit |= (lane.cells[r, c] > 0) & (length > _OWN_PIN_PX * scale)
    return hit


def _preferred(
    pin: np.ndarray, outward: Optional[np.ndarray], boxes: np.ndarray, ends: np.ndarray, scale: float,
    lane: Optional[_Grid] = None,
):
    """The spots best first: the shortest leader, plus a charge for pointing back toward the group's middle and a
    big one for a leader over the route line (a card goes round to the other side while it can)."""
    cost = np.hypot(*(ends - pin).T)
    if lane is not None:
        cost = cost + tuning.OVERVIEW_CARD_LEADER_ROUTE_PX * scale * _crosses_route(pin, ends, lane, scale)
    if outward is not None and np.hypot(*outward) >= 1:
        toward = (boxes[:, :2] + boxes[:, 2:]) / 2 - pin
        cos = (toward @ outward) / (np.hypot(*toward.T) * np.hypot(*outward) + 1e-9)
        cost = cost + tuning.OVERVIEW_CARD_OUTWARD_PX * scale * (1 - cos)
    order = np.argsort(cost, kind="stable")
    return boxes[order], ends[order]


def _deal(pins: np.ndarray, spots: list, order: List[int], gap: float) -> Tuple[Optional[dict], Optional[int]]:
    """({pin: box}, None) with each pin, in `order`, on its best spot that leaves every later pin a spot; or
    (None, the first pin left with none)."""
    alive = [np.ones(len(boxes), bool) for boxes, _ in spots]
    placed: dict = {}
    for i in order:
        for c in np.flatnonzero(alive[i])[:_TRIES]:
            box, end = spots[i][0][c], spots[i][1][c]
            left = {}
            for k in order:
                if k in placed or k == i:
                    continue
                mask = alive[k].copy()
                live = np.flatnonzero(mask)
                boxes, ends = spots[k][0][live], spots[k][1][live]
                ok = ~((boxes[:, 0] < box[2] + gap) & (box[0] < boxes[:, 2] + gap)
                       & (boxes[:, 1] < box[3] + gap) & (box[1] < boxes[:, 3] + gap))
                ok &= ~_under(pins[k], ends, box)
                ok &= ~_under(pins[i], end, boxes)
                mask[live] = ok & ~_crosses(pins[k], ends, pins[i], end)
                if not mask.any():
                    break
                left[k] = mask
            else:
                placed[i] = box
                for k, mask in left.items():
                    alive[k] = mask
                break
        else:
            return None, i
    return placed, None
