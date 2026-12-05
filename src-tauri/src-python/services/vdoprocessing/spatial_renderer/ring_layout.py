"""Cards placed round their pins, one size for a whole video."""

import math
from functools import partial
from typing import Dict, List, Optional, Sequence, Tuple
import numpy as np
from scipy.optimize import linear_sum_assignment
from services import tuning
from services.logger.logger import setup_logger
from . import spotlight
from .card_spots import place_cards
from services.vdoprocessing.overview_model import (
    BadgeStyle, CardSpot, CardStyle, Place, known,
)

logger = setup_logger("SpatialRenderer")


class RingLayout:
    """Cards placed round their pins, one size for a whole video."""

    def __init__(self, owner) -> None:
        self.owner = owner

    def _layout_ring_cards(
        self,
        popups: List[Dict],
        w: int,
        h: int,
        reserved_boxes: Optional[List[Tuple[float, float, float, float]]] = None,
        route_obstacles: Optional[np.ndarray] = None,
        max_scale: Optional[float] = None,
        others: Sequence[Tuple[float, float]] = (),
        route_line: Optional[np.ndarray] = None,
    ) -> List[Dict]:
        """The overview's cards, every one the same size: placed freely round their pins with short
        leaders (card_spots), or - where no size down to OVERVIEW_CARD_FREE_MIN_SCALE fits that way -
        at the nearest free spots (_layout_ring_search). Stamps "beside_box",
        "card_scale" and "recap_line_color" and returns the cards placed. Sizing each card on its
        own would read as a mistake — one stop's photo bigger than its neighbour's for no reason a
        viewer can see."""
        if not popups:
            return []
        pins = [Place.from_popup(p).pin for p in popups]
        reserved_boxes = spotlight.clear_of_badges(reserved_boxes, h)  # a card's pin badge sticks out of its corner
        found = self._free_search(pins, w, h, reserved_boxes, route_obstacles, max_scale, others, route_line,
                                  [known(CardStyle.from_popup(p).name_w, 0) for p in popups])
        if found is None:  # the fallback search knows one card size only
            for p in popups:
                CardStyle.clear(p, name_w=True)
        scale, chosen = found or self._layout_ring_search(pins, w, h, reserved_boxes, route_obstacles, max_scale)
        placed = []
        for i, x0, y0 in chosen:
            CardSpot.stamp(popups[i], beside_box=(int(x0), int(y0)), card_scale=scale)
            placed.append(popups[i])
        palette = tuning.RECAP_LINE_COLOR_PALETTE
        for j, popup in enumerate(sorted(placed, key=lambda p: p.get("index", 0))):
            BadgeStyle.stamp(popup, recap_line_color=palette[j % len(palette)])
        return placed

    def _free_search(
        self, pins: List[Tuple[float, float]], w: int, h: int, reserved_boxes, route_obstacles,
        max_scale: Optional[float] = None, others: Sequence[Tuple[float, float]] = (),
        route_line: Optional[np.ndarray] = None, min_widths: Sequence[int] = (),
    ) -> Optional[Tuple[float, List[Tuple[int, float, float]]]]:
        """(card scale, [(pin index, x, y)]) of the free layout at the largest size that has one, or None. Every size
        is tried from the largest down: a size can fit where a smaller one does not."""
        scale = (max_scale or tuning.OVERVIEW_CARD_MAX_SCALE) * h / 1080
        while scale >= tuning.OVERVIEW_CARD_FREE_MIN_SCALE * h / 1080:
            card_w, card_h = self.owner.graphics.cards.beside_card_footprint(scale)
            if any(wide > card_w for wide in min_widths):
                card_w = [max(card_w, wide) for wide in min_widths]
            boxes = place_cards(pins, w, h, reserved_boxes, route_obstacles, float(self.owner.graphics.marker_radius),
                                card_w, card_h, others=others, route_line=route_line,
                                **({"max_leader": tuning.OVERVIEW_NAMED_CARD_MAX_LEADER_PX}
                                   if getattr(self.owner.graphics.cards, "name_inside", False) else {}))
            if boxes is not None:
                logger.info("Free layout: %d card(s) at scale %.2f.", len(pins), scale)
                return scale, [(i, b[0], b[1]) for i, b in enumerate(boxes)]
            scale *= tuning.OVERVIEW_CARD_FREE_SHRINK_STEP
        return None

    def _layout_ring_search(
        self, pins: List[Tuple[float, float]], w: int, h: int, reserved_boxes, route_obstacles,
        max_scale: Optional[float] = None,
    ) -> Tuple[float, List[Tuple[int, float, float]]]:
        """(card scale, [(pin index, x, y)]): each card at the nearest free spot around its OWN pin — any
        direction — over no route line, no pin, no HUD panel and no card already placed. The size is the largest at
        which they ALL fit (from OVERVIEW_CARD_MAX_SCALE down, with no minimum), then smaller while leaders still
        pass under a card.

        Everything to keep off goes into one occupancy grid (`_RING_CELL_PX` per cell), with
        each card stamped into it as it is placed, so a candidate box is one array slice."""
        # The most hemmed-in stop picks first: left to last it has nothing but the far side of
        # the frame, while a stop on its own can take a late spot and still hug its pin.
        order = sorted(
            range(len(pins)),
            key=lambda i: -sum(
                1 for j, q in enumerate(pins)
                if j != i and math.hypot(q[0] - pins[i][0], q[1] - pins[i][1]) < 220
            ),
        )
        fixed, route_layer = self._ring_grids(w, h, reserved_boxes, route_obstacles)

        # A card may sit anywhere in the frame (a leader line joins it to its pin): size comes first, then
        # leaders that pass under no other card (down to OVERVIEW_CARD_CLEAR_LINES_MIN_SHARE of that size).
        steps = int(math.hypot(w, h) // self.owner._RING_STEP_PX)
        scale = (max_scale or tuning.OVERVIEW_CARD_MAX_SCALE) * h / 1080
        best, floor = None, 0.0  # best: (leaders under a card, scale, spots)
        while scale >= floor:
            chosen = self._ring_attempt(scale, True, w, h, pins, order, fixed, route_layer, steps)
            if chosen is not None:
                chosen, under = self._ring_untangle(pins, chosen, *self.owner.graphics.cards.beside_card_footprint(scale))
                floor = floor or scale * tuning.OVERVIEW_CARD_CLEAR_LINES_MIN_SHARE
                if best is None or under < best[0]:
                    best = (under, scale, chosen)
                if not under:
                    break
            elif self.owner.graphics.cards.beside_card_footprint(scale)[0] < self.owner._RING_CELL_PX:  # the frame has no room at all
                best = (0, scale, self._ring_attempt(scale, False, w, h, pins, order, fixed, route_layer, steps))
                logger.warning("Ring layout: only %d of %d cards fit anywhere.", len(best[2]), len(pins))
                break
            scale *= tuning.OVERVIEW_CARD_SHRINK_STEP
        under, scale, chosen = best
        logger.info("Ring layout: %d card(s) at scale %.2f, %d leader(s) under a card.", len(chosen), scale, under)
        return scale, chosen

    def _ring_stamp(
        self, grid: np.ndarray, x0: float, y0: float, x1: float, y1: float
    ) -> None:
        """Mark the cells a pixel box touches as occupied."""
        cell = self.owner._RING_CELL_PX
        gh, gw = grid.shape
        c0, r0 = max(0, int(x0 // cell)), max(0, int(y0 // cell))
        c1, r1 = min(gw, int(x1 // cell) + 1), min(gh, int(y1 // cell) + 1)
        if c1 > c0 and r1 > r0:
            grid[r0:r1, c0:c1] = True

    def _ring_grids(
        self,
        w: int,
        h: int,
        reserved_boxes: Optional[List[Tuple[float, float, float, float]]],
        route_obstacles: Optional[np.ndarray],
    ) -> Tuple[np.ndarray, np.ndarray]:
        """The occupancy grids shared by every attempt: the panels, and the route line."""
        cell = self.owner._RING_CELL_PX
        gw, gh = int(math.ceil(w / cell)), int(math.ceil(h / cell))
        fixed = np.zeros((gh, gw), dtype=bool)
        for box in reserved_boxes or ():
            self._ring_stamp(fixed, *box)
        route_layer = np.zeros_like(fixed)
        if route_obstacles is not None and len(route_obstacles):
            cols = np.clip((route_obstacles[:, 0] // cell).astype(int), 0, gw - 1)
            rows = np.clip((route_obstacles[:, 1] // cell).astype(int), 0, gh - 1)
            route_layer[rows, cols] = True
        return fixed, route_layer

    def _ring_find_spot(
        self, px: float, py: float, cw: int, ch: int, free, steps: int, rules: Tuple = (True, False)
    ) -> Optional[Tuple[float, float, float]]:
        """The nearest (r, x0, y0) around a pin where `free` accepts a cw x ch card. `rules` are handed to
        `free` strictest first: a looser one is tried only once nothing anywhere satisfies the one before."""
        pin_r = float(self.owner.graphics.marker_radius)
        angles = [
            2 * math.pi * i / self.owner._RING_ANGLE_STEPS for i in range(self.owner._RING_ANGLE_STEPS)
        ]
        spot = None
        # A card over the route beats no card at all, so each rule is dropped only once
        # nothing anywhere around the pin fits with it.
        for rule in rules:
            for step in range(steps):
                if spot is not None and step * self.owner._RING_STEP_PX > spot[0]:
                    break  # every farther ring scores worse than the spot in hand
                for angle in angles:
                    ca, sa = math.cos(angle), math.sin(angle)
                    # Far enough out that the card clears the pin in THIS direction,
                    # so every angle rests against the marker rather than on it.
                    reach = abs(ca) * cw / 2 + abs(sa) * ch / 2
                    r = pin_r + self.owner._RING_PIN_GAP + reach + step * self.owner._RING_STEP_PX
                    x0, y0 = px + ca * r - cw / 2, py + sa * r - ch / 2
                    # A card above its pin costs _RING_UP_PX more than one below: a crowded harbour then
                    # spreads its cards down the frame instead of piling them up over the route.
                    r += max(0.0, -sa) * self.owner._RING_UP_PX
                    if (spot is None or r < spot[0]) and free(x0, y0, rule):
                        spot = (r, x0, y0)
            if spot is not None:
                return spot  # every ring compared, so a spot below can beat a nearer one above
        return None

    @staticmethod
    def _ring_untangle(
        pins: List[Tuple[float, float]], chosen: List[Tuple[int, float, float]], cw: int, ch: int,
    ) -> Tuple[List[Tuple[int, float, float]], int]:
        """The same card spots dealt out to the pins again (every card is one size, so any card can take any spot):
        fewest leaders passing under another card first, then the shortest leaders. Returns (spots, how many
        leader-under-card crossings are left)."""
        if not chosen:
            return chosen, 0
        corners = np.array([(x, y) for _, x, y in chosen], dtype=float)
        ends = corners + (cw, ch)
        at = np.array([pins[i] for i, _, _ in chosen], dtype=float)
        t = np.linspace(0.02, 0.98, 60)[:, None]
        under = np.zeros((len(at), len(corners)))
        length = np.zeros_like(under)
        for i, pin in enumerate(at):
            for b in range(len(corners)):
                nearest = np.clip(pin, corners[b], ends[b])
                points = pin + (nearest - pin) * t
                inside = ((points[:, None, :] > corners) & (points[:, None, :] < ends)).all(axis=2).any(axis=0)
                inside[b] = False
                under[i, b], length[i, b] = inside.sum(), math.dist(pin, nearest)
        # Squared lengths: the cheapest deal then avoids crossed leaders as well as long ones.
        rows, spots = linear_sum_assignment(under * 1e9 + length ** 2)
        out = [(chosen[i][0], chosen[b][1], chosen[b][2]) for i, b in zip(rows, spots)]
        return out, int(under[rows, spots].sum())

    def _ring_attempt(
        self,
        scale: float,
        must_place_all: bool,
        w: int,
        h: int,
        pins: List[Tuple[float, float]],
        order: List[int],
        fixed: np.ndarray,
        route_layer: np.ndarray,
        steps: int,
    ) -> Optional[List[Tuple[int, float, float]]]:
        """Every card at this one size, or None if one of them has nowhere to go within `steps` rings.
        A card's leader (straight, pin to its nearest point) passes under no other card, and a card covers no
        earlier leader, unless nowhere in the frame allows it."""
        cell = self.owner._RING_CELL_PX
        margin = self.owner._RECAP_CARD_MARGIN
        half_gap = self.owner._RECAP_CARD_GAP / 2
        blocked = fixed.copy()
        cards, leaders = np.zeros_like(fixed), np.zeros_like(fixed)  # the placed cards; their leader lines
        reach = float(self.owner.graphics.marker_radius) / 2
        for px, py in pins:  # a covered pin's leader would start under that card: count each pin as a line already
            self._ring_stamp(leaders, px - reach, py - reach, px + reach, py + reach)
        gh, gw = fixed.shape
        cw, ch = self.owner.graphics.cards.beside_card_footprint(scale)

        def leader(px: float, py: float, x0: float, y0: float) -> Tuple[np.ndarray, np.ndarray]:
            ax, ay = min(max(px, x0), x0 + cw), min(max(py, y0), y0 + ch)
            t = np.linspace(0.0, 1.0, int(max(abs(ax - px), abs(ay - py)) * 2 // cell) + 2)
            return (np.clip(((py + (ay - py) * t) // cell).astype(int), 0, gh - 1),
                    np.clip(((px + (ax - px) * t) // cell).astype(int), 0, gw - 1))

        def free(px: float, py: float, x0: float, y0: float, rule: Tuple[bool, bool]) -> bool:
            with_route, clear_leaders = rule
            if x0 < margin or y0 < margin or x0 + cw > w - margin or y0 + ch > h - margin:
                return False
            c0, r0 = int(x0 // cell), int(y0 // cell)
            c1, r1 = int((x0 + cw) // cell) + 1, int((y0 + ch) // cell) + 1
            if blocked[r0:r1, c0:c1].any() or (with_route and route_layer[r0:r1, c0:c1].any()):
                return False
            return not (clear_leaders and (leaders[r0:r1, c0:c1].any() or cards[leader(px, py, x0, y0)].any()))

        # Clear leaders matter more than a clear route.
        rules = ((True, True), (False, True), (True, False), (False, False))
        out: List[Tuple[int, float, float]] = []
        for i in order:
            spot = self._ring_find_spot(*pins[i], cw, ch, partial(free, *pins[i]), steps, rules)
            if spot is None:
                if must_place_all:
                    return None
                continue
            _, x0, y0 = spot
            out.append((i, x0, y0))
            self._ring_stamp(
                blocked, x0 - half_gap, y0 - half_gap, x0 + cw + half_gap, y0 + ch + half_gap
            )
            self._ring_stamp(cards, x0, y0, x0 + cw, y0 + ch)
            leaders[leader(*pins[i], x0, y0)] = True
        return out
