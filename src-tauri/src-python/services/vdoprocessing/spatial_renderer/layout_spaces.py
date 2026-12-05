"""The occupied-space bookkeeping of the flowing and beside-the-pin card layouts."""

import math
from typing import Dict, List, Optional, Tuple

import numpy as np

from services import tuning

from services.vdoprocessing.overview_model import (
    CardSpot,
)
from .layout_geometry import (
    _BESIDE_CARD_GAP,
    _BESIDE_PIN_FOOT_PX,
    _SPIRAL_ANGLE_STEP_RAD,
    _SPIRAL_RADIUS_STEP_PX,
    _anchor_point,
    _card_bottom_limit,
    _leader_crosses_placed,
    _leader_crosses_route,
    _recap_popups_pin,
)


class _RecapPopupsSpace:
    """The state and spot search behind CardLayout._layout_recap_popups:
    the frame, the card size, every box already placed and every placed
    card's own leader line."""

    # Wider than the flow-through popups' own gap (14px) — the recap
    # shows every card at once, so a tight 14px pack read as one solid,
    # cramped block. Was 34px, brought down to 26: 34px let cards run out
    # of nearby packed spots sooner, forcing the spiral search to travel
    # much further out (longest line 929px, only 8 of a dense cluster's
    # cards fitting); 26px gives longest 646px and 11 shown, at the cost
    # of more total crossings (7 vs 4) — shorter/more-cards was the priority.
    CARD_GAP = 26

    def __init__(
        self,
        w: int,
        h: int,
        card_w: float,
        card_h: float,
        margin: int,
        pin_r: float,
        placed: List[Tuple[float, float, float, float]],
        route_obstacles: Optional[np.ndarray],
    ) -> None:
        self.w, self.h = w, h
        self.card_w, self.card_h = card_w, card_h
        self.margin = margin
        self.pin_r = pin_r
        self.placed = placed
        # Every already-placed popup's OWN leader line (pin -> its card's
        # nearest edge, same anchor formula render_popup_box draws with),
        # checked alongside `placed` so a candidate can't cut across a line
        # that isn't touching any box directly.
        self.placed_lines: List[List[Tuple[float, float]]] = []
        self.route_x = route_obstacles[:, 0] if route_obstacles is not None else None
        self.route_y = route_obstacles[:, 1] if route_obstacles is not None else None
        self.top = max(margin, tuning.OVERVIEW_TOP_CARD_CLEARANCE)
        self.left_zone = w / 3.0
        self.right_zone = w * 2.0 / 3.0
        self.top_zone = h / 3.0
        self.bottom_zone = h * 2.0 / 3.0

    def overlaps(self, bx: float, by: float) -> bool:
        gap = self.CARD_GAP
        rx0, ry0, rx1, ry1 = (
            bx - gap, by - gap, bx + self.card_w + gap, by + self.card_h + gap,
        )
        if any(
            rx0 < px1 and rx1 > px0 and ry0 < py1 and ry1 > py0
            for (px0, py0, px1, py1) in self.placed
        ):
            return True
        if self.route_x is None or len(self.route_x) == 0:
            return False
        return bool(
            np.any(
                (self.route_x >= rx0) & (self.route_x <= rx1)
                & (self.route_y >= ry0) & (self.route_y <= ry1)
            )
        )

    def clamp(self, bx: float, by: float) -> Tuple[float, float]:
        return (
            max(self.margin, min(bx, self.w - self.card_w - self.margin)),
            max(self.top, min(by, _card_bottom_limit(self.h, self.margin) - self.card_h)),
        )

    def _polyline(
        self, pin_x: float, pin_y: float, bx: float, by: float,
        via: Optional[Tuple[float, float]],
    ) -> List[Tuple[float, float]]:
        if via is not None:
            ax, ay = _anchor_point(via[0], via[1], bx, by, self.card_w, self.card_h)
            return [(pin_x, pin_y), via, (ax, ay)]
        ax, ay = _anchor_point(pin_x, pin_y, bx, by, self.card_w, self.card_h)
        return [(pin_x, pin_y), (ax, ay)]

    def leader_crosses_placed(
        self, pin_x: float, pin_y: float, bx: float, by: float,
        via: Optional[Tuple[float, float]] = None,
    ) -> bool:
        return _leader_crosses_placed(
            self._polyline(pin_x, pin_y, bx, by, via), self.placed, self.placed_lines
        )

    def side_for(self, x: float) -> str:
        if x < self.left_zone:
            return "left"
        if x > self.right_zone:
            return "right"
        # A middle-third pin isn't tied to either side of its own map
        # position — pick whichever side of the FRAME currently has more
        # untouched room, so a center cluster spreads into whichever
        # direction actually has space instead of always defaulting to one.
        return "left" if (x - self.margin) >= (self.w - self.margin - x) else "right"

    def vside_for(self, y: float) -> str:
        # Same thirds rule as side_for, on the vertical axis — a pin near
        # the top or bottom of the frame gets the same above/below lock a
        # left/right-zone pin gets horizontally.
        if y < self.top_zone:
            return "top"
        if y > self.bottom_zone:
            return "bottom"
        return "top" if (y - self.margin) >= (self.h - self.margin - y) else "bottom"

    def quadrant_ok(
        self, hside: str, vside: str, cbx: float, cby: float, pin_x: float, pin_y: float
    ) -> bool:
        # Hard rule: a card must sit entirely on its required side of ITS
        # OWN pin on BOTH axes — never past it horizontally OR vertically.
        # The leader line's length is unconstrained, only its direction.
        horiz_ok = (cbx + self.card_w <= pin_x + 1) if hside == "left" else (cbx >= pin_x - 1)
        vert_ok = (cby + self.card_h <= pin_y + 1) if vside == "top" else (cby >= pin_y - 1)
        return horiz_ok and vert_ok

    def covers_pin(self, bx: float, by: float, pin_x: float, pin_y: float) -> bool:
        pin_r = self.pin_r
        # the pin's head sits above its tip (pin_x, pin_y)
        return (
            bx - 8 < pin_x + pin_r and bx + self.card_w + 8 > pin_x - pin_r
            and by - 8 < pin_y + 4 and by + self.card_h + 8 > pin_y - 2.6 * pin_r
        )

    def near_spot(
        self, x: float, y: float, ox: float, oy: float, hside: str, vside: str,
        via: Optional[Tuple[float, float]],
    ) -> Optional[Tuple[float, float]]:
        """The spot round (ox, oy) with the shortest leader line: rings of
        candidates (tuning.POPUP_NEAR_DIRECTIONS directions, out to
        tuning.POPUP_NEAR_MAX_LEADER_PX), each card placed so the edge
        nearest the pin faces it. A card may not overlap another card or
        the route, cover its own pin, or cut across another card's line;
        one on the far side of its pin from its frame side costs a
        little more (tuning.POPUP_NEAR_OFF_SIDE_PX). None when nothing
        fits that close."""
        card_w, card_h, pin_r = self.card_w, self.card_h, self.pin_r
        best, best_cost = None, float("inf")
        steps = int(tuning.POPUP_NEAR_DIRECTIONS)
        gap = pin_r + 14.0
        while gap <= tuning.POPUP_NEAR_MAX_LEADER_PX:
            for k in range(steps):
                theta = 2 * math.pi * k / steps
                cos_t, sin_t = math.cos(theta), math.sin(theta)
                ax, ay = ox + gap * cos_t, oy - pin_r + gap * sin_t  # round the pin's head
                bx, by = self.clamp(
                    ax - card_w / 2 + cos_t * card_w / 2, ay - card_h / 2 + sin_t * card_h / 2
                )
                if self.covers_pin(bx, by, x, y) or self.overlaps(bx, by):
                    continue
                if self.leader_crosses_placed(x, y, bx, by, via):
                    continue
                start = via if via is not None else (x, y)
                anchor = _anchor_point(start[0], start[1], bx, by, card_w, card_h)
                cost = math.hypot(anchor[0] - start[0], anchor[1] - start[1])
                if not self.quadrant_ok(hside, vside, bx, by, x, y):
                    cost += tuning.POPUP_NEAR_OFF_SIDE_PX
                if cost < best_cost:
                    best, best_cost = (bx, by), cost
            if best is not None and best_cost <= gap:
                break  # nothing further out can be shorter
            gap += 16.0
        return best

    def _start_point(
        self, ox: float, oy: float, hside: str, vside: str
    ) -> Tuple[float, float]:
        """Anchor gap scales with how much genuinely open room this pin's
        required side actually has, rather than a flat 50px — a pin well
        into a spacious empty region used to anchor its card right up
        against itself, leaving the open space unused. Capped so it doesn't
        stretch absurdly far on a huge frame."""
        avail_x = (ox - self.margin) if hside == "left" else (self.w - self.margin - ox)
        gap_x = max(50.0, min(avail_x * 0.35, 200.0))
        start_x = ox - self.card_w - gap_x if hside == "left" else ox + gap_x
        avail_y = (oy - self.margin) if vside == "top" else (self.h - self.margin - oy)
        gap_y = max(50.0, min(avail_y * 0.35, 200.0))
        start_y = oy - self.card_h - gap_y if vside == "top" else oy + gap_y
        return start_x, start_y

    def _masonry_candidates(
        self, start_x: float, start_y: float, hside: str, vside: str, x: float, y: float
    ) -> List[Tuple[float, float]]:
        """A uniform grid made every card across the frame snap onto the
        same rows/columns (unrelated clusters ended up ruler-straight with
        each other), so pack like masonry tiles instead: the pin's own near
        spot plus snapping against the edges of cards already placed — a
        new card butts up against a real neighbor's organic, pin-derived
        position, keeping the pack tight without looking like a table.
        Every candidate is filtered by quadrant_ok: packing against a
        neighbor on the WRONG side of this pin is exactly the "left pin's
        card popped up on the right" bug."""
        gap = self.CARD_GAP
        candidates: List[Tuple[float, float]] = [(start_x, start_y)]
        for (px0, py0, px1, py1) in self.placed:
            candidates.append((px1 + gap, py0))
            candidates.append((px0 - self.card_w - gap, py0))
            candidates.append((px0, py1 + gap))
            candidates.append((px0, py0 - self.card_h - gap))
        seen = set()
        deduped: List[Tuple[float, float]] = []
        for cx, cy in candidates:
            cbx, cby = self.clamp(cx, cy)
            if not self.quadrant_ok(hside, vside, cbx, cby, x, y):
                continue
            key = (round(cbx), round(cby))
            if key in seen:
                continue
            seen.add(key)
            deduped.append((cbx, cby))
        deduped.sort(key=lambda p: (p[0] - start_x) ** 2 + (p[1] - start_y) ** 2)
        return deduped

    def _spiral_spots(self, start_x: float, start_y: float):
        """Clamped points on a continuous spiral round the start."""
        angle, radius = 0.0, 0.0
        max_radius = float(max(self.w, self.h)) * 1.5
        while radius < max_radius:
            radius += _SPIRAL_RADIUS_STEP_PX
            angle += _SPIRAL_ANGLE_STEP_RAD
            yield self.clamp(
                start_x + radius * math.cos(angle), start_y + radius * math.sin(angle)
            )

    def free_spot(
        self,
        x: float, y: float,
        origin: Optional[Tuple[float, float]] = None,
        via: Optional[Tuple[float, float]] = None,
    ) -> Optional[Tuple[float, float]]:
        # `origin` overrides WHERE THE SEARCH STARTS (a cluster's pin uses
        # its outward-pushed hull anchor, so cards ring the cluster's
        # outside) — `x, y` (the true pin) still governs side_for /
        # vside_for / quadrant_ok, so the "never cross to the wrong side of
        # your OWN pin" guarantee doesn't depend on where the search starts.
        ox, oy = origin if origin is not None else (x, y)
        hside = self.side_for(x)
        vside = self.vside_for(y)
        start_x, start_y = self._start_point(ox, oy, hside, vside)

        # Nearest first: a card as close round its own pin as it fits (any
        # side - the side rules are only a preference here), so the leader
        # line stays short. The searches below, which keep to the pin's
        # side of the frame, are the fallback for a pin with nothing free
        # close by.
        near = self.near_spot(x, y, ox, oy, hside, vside, via)
        if near is not None:
            return near

        # Two passes: first only accept a spot whose own leader line
        # doesn't cut across another card. `fallback` (the closest
        # merely-non-overlapping spot) is NOT returned yet — giving up on
        # crossing-avoidance the moment the small masonry set runs dry
        # would skip the far larger spiral search, which routinely finds a
        # crossing-free spot the masonry set never considered. Both passes
        # share one fallback, used only once NEITHER finds a crossing-free spot.
        fallback: Optional[Tuple[float, float]] = None
        for cbx, cby in self._masonry_candidates(start_x, start_y, hside, vside, x, y):
            if self.overlaps(cbx, cby):
                continue
            if fallback is None:
                fallback = (cbx, cby)
            if not self.leader_crosses_placed(x, y, cbx, cby, via):
                return cbx, cby

        # Still confined to the required quadrant (violators are skipped,
        # not deprioritized — the leader grows as long as it needs to
        # rather than cross to the wrong side), still preferring a
        # non-crossing spot over the masonry pass's own fallback.
        for bx, by in self._spiral_spots(start_x, start_y):
            if not self.quadrant_ok(hside, vside, bx, by, x, y):
                continue
            if self.overlaps(bx, by):
                continue
            if fallback is None:
                fallback = (bx, by)
            if not self.leader_crosses_placed(x, y, bx, by, via):
                return bx, by
        if fallback is not None:
            return fallback

        # A pin so close to the frame's edge that there's no room for a
        # full card in its required quadrant — showing the card
        # off-quadrant beats not showing it at all, so this last resort
        # drops quadrant_ok (no overlap still applies).
        for bx, by in self._spiral_spots(start_x, start_y):
            if not self.overlaps(bx, by):
                return bx, by
        return None

    def reserve(self, popup: Dict, via: Optional[Tuple[float, float]]) -> None:
        pin_x, pin_y = _recap_popups_pin(popup)
        box_x, box_y = CardSpot.from_popup(popup).beside_box
        self.placed.append((box_x, box_y, box_x + self.card_w, box_y + self.card_h))
        self.placed_lines.append(self._polyline(pin_x, pin_y, box_x, box_y, via))


class _BesideSpace:
    """What `_layout_beside_popups` searches against: every card and leader line already
    placed (threaded across the whole call, so a card still searching this frame cannot
    cross one that is settled and visible), the route and the pins' silhouettes."""

    def __init__(
        self, marker_radius, w, h, card_w, card_h, margin, max_radius,
        placed, route_obstacles, pin_pts,
    ):
        self.w, self.h = w, h
        self.card_w, self.card_h = card_w, card_h
        self.margin = margin
        self.max_radius = max_radius
        self.placed = placed
        self.placed_lines: List[List[Tuple[float, float]]] = []
        self.route_x = route_obstacles[:, 0] if route_obstacles is not None else None
        self.route_y = route_obstacles[:, 1] if route_obstacles is not None else None
        # Leader-line length: how far the card starts from its pin before any avoidance
        # kicks in — tied to the pin's own drawn size (rather than a flat pixel constant)
        # so the card starts right at its edge plus a small gap, long enough that a route
        # line passing close to the pin (very common, it just arrived there) doesn't get
        # planted on immediately, but no longer than that.
        self.lead_offset = marker_radius + 20
        # Every pin's drawn silhouette (overview.py sets it), kept apart from the route line
        # so "straight above the pin" can ignore the line but never cover another pin.
        self.pin_pts = pin_pts
        self.own_half_w = float(marker_radius) + 4.0
        # own_head (2.5*radius + 4 ≈ 54px) is the gap between card bottom and pin centre so
        # the card clears the pin's drawn head.
        self.own_head = 2.5 * float(marker_radius) + 4.0

    def reserve(self, pin_x, pin_y, box_x, box_y) -> None:
        """Take a card's box and its leader line (pin -> the card's real anchor point)."""
        self.placed.append((box_x, box_y, box_x + self.card_w, box_y + self.card_h))
        anchor_x, anchor_y = _anchor_point(pin_x, pin_y, box_x, box_y, self.card_w, self.card_h)
        self.placed_lines.append([(pin_x, pin_y), (anchor_x, anchor_y)])

    def clamp(self, bx: float, by: float, top_margin: float, bottom_limit: float):
        return (
            max(self.margin, min(bx, self.w - self.card_w - self.margin)),
            max(top_margin, min(by, bottom_limit - self.card_h)),
        )

    def _hits_card(self, bx: float, by: float):
        """The padded rectangle for a card at (bx, by), and whether it hits a placed card."""
        rx0, ry0, rx1, ry1 = (
            bx - _BESIDE_CARD_GAP, by - _BESIDE_CARD_GAP,
            bx + self.card_w + _BESIDE_CARD_GAP, by + self.card_h + _BESIDE_CARD_GAP,
        )
        hit = any(
            rx0 < px1 and rx1 > px0 and ry0 < py1 and ry1 > py0
            for (px0, py0, px1, py1) in self.placed
        )
        return (rx0, ry0, rx1, ry1), hit

    def overlaps(self, bx: float, by: float) -> bool:
        (rx0, ry0, rx1, ry1), hit = self._hits_card(bx, by)
        if hit:
            return True
        if self.route_x is not None and len(self.route_x) > 0:
            return bool(
                np.any(
                    (self.route_x >= rx0) & (self.route_x <= rx1)
                    & (self.route_y >= ry0) & (self.route_y <= ry1)
                )
            )
        return False

    def crosses(self, x: float, y: float, bx: float, by: float) -> bool:
        ax, ay = _anchor_point(x, y, bx, by, self.card_w, self.card_h)
        return _leader_crosses_placed([(x, y), (ax, ay)], self.placed, self.placed_lines)

    def crosses_route(self, x: float, y: float, bx: float, by: float) -> bool:
        # Route-avoidance on top of `crosses` — kept as a separate check (not folded into
        # `crosses` itself) so the straight-above shortcut can keep ignoring the route: that
        # short stretch always sits close to the pin's own line anyway.
        ax, ay = _anchor_point(x, y, bx, by, self.card_w, self.card_h)
        if _leader_crosses_route(x, y, ax, ay, self.route_x, self.route_y):
            return True
        return self.crosses(x, y, bx, by)

    def above_is_clear(self, bx: float, by: float, pin_x: float, pin_y: float) -> bool:
        (rx0, ry0, rx1, ry1), hit = self._hits_card(bx, by)
        if hit:
            return False
        if self.pin_pts is None or not len(self.pin_pts):
            return True
        px, py = self.pin_pts[:, 0], self.pin_pts[:, 1]
        inside = (px >= rx0) & (px <= rx1) & (py >= ry0) & (py <= ry1)
        own = (
            (np.abs(px - pin_x) <= self.own_half_w)
            & (py >= pin_y - self.own_head) & (py <= pin_y + _BESIDE_PIN_FOOT_PX)
        )
        return not bool(np.any(inside & ~own))

    def free_spot(self, x: float, y: float) -> Optional[Tuple[float, float]]:
        """Seed the search directly above the pin (centered on it) rather than beside it — a
        card beside the pin routinely sat right on top of the route line leading into/out of
        that same pin, since the route passes close by on either side of where it just
        arrived. A pin near the top of the frame (where "above" would run off-screen) seeds
        below instead."""
        # top_margin keeps a card off the very top edge of the frame.
        top_margin = tuning.OVERVIEW_TOP_CARD_CLEARANCE
        # Likewise the bottom band, where the narration captions are burned in.
        bottom_limit = _card_bottom_limit(self.h, self.margin)
        start_x = x - self.card_w / 2
        start_y = (
            y - self.card_h - self.own_head
            if y - self.card_h - self.own_head >= top_margin
            else y + self.lead_offset
        )
        # Two passes: prefer a spot whose leader line crosses nothing, but track the first
        # merely-non-overlapping spot as a fallback in case nothing crossing-free turns up
        # before the spiral runs out.
        fallback: Optional[Tuple[float, float]] = None

        bx, by = self.clamp(start_x, start_y, top_margin, bottom_limit)
        # The photo belongs on top of its pin: straight above wins even when it lies over the
        # route line, as long as it covers no other card and no OTHER pin (its own pin's head
        # sits just below it).
        if start_y < y and self.above_is_clear(bx, by, x, y) and not self.crosses(x, y, bx, by):
            return bx, by
        if not self.overlaps(bx, by):
            fallback = (bx, by)
            if not self.crosses_route(x, y, bx, by):
                return bx, by

        # [NOTE] [Animation] Archimedean-spiral search outward from the pin until a non-overlapping (and preferably non-crossing) spot is found or max_radius is exhausted.
        angle, radius = 0.0, 0.0
        while radius < self.max_radius:
            radius += _SPIRAL_RADIUS_STEP_PX
            angle += _SPIRAL_ANGLE_STEP_RAD
            bx, by = self.clamp(
                start_x + radius * math.cos(angle),
                start_y + radius * math.sin(angle),
                top_margin, bottom_limit,
            )
            if not self.overlaps(bx, by):
                if fallback is None:
                    fallback = (bx, by)
                if not self.crosses_route(x, y, bx, by):
                    return bx, by

        return fallback  # crossing-free spot never found; None if not even a fallback exists — too crowded nearby, sit this frame out
