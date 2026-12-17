# Notes: .agents/pymap/services/vdoprocessing/spatial_renderer/pill_lattice.md
"""The recap's pill badges on one frame-wide lattice (SpatialRenderer.layout.pills)."""

import math
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy.optimize import linear_sum_assignment

from services import tuning
from services.logger.logger import setup_logger
from services.vdoprocessing.route_inputs import is_stopby_label

from services.vdoprocessing.overview_model import (
    BadgeStyle, CardSpot, CardStyle, LeaderStyle, known,
)
from .layout_geometry import (
    _RecapCardsGeom,
    _anchor_point,
    _card_bottom_limit,
    _cluster_points_by_distance,
    _leader_crosses_route,
    _leader_over_route,
    _recap_cards_pin_of,
    _segment_hits_box,
)

logger = setup_logger("SpatialRenderer")


class PillLattice:
    """Matches each place's badge to a cell of the lattice and untangles them."""

    def __init__(self, layout) -> None:
        self.layout = layout

    _ROUTE_CROSS_PENALTY = 250.0 ** 2

    _CLUSTER_ROOM = 1.6

    _PAIR_DISTANCE_MARKERS = 3.0

    # How far apart two badges' tops may be and still count as the same row of the lattice.
    _SAME_ROW_PX = 6

    _CLUTTER_PULL_PX = 120.0

    _CLUTTER_REACH_PX = 260.0

    _BADGE_BESIDE_PIN = 0.8

    _ROUTE_COVER_PULL_PX = 180.0

    _ROUTE_COVER_MAX = 2.0

    _BADGE_FAR_PX = 90.0

    _RECAP_BADGE_GAP = 55

    _RECAP_BADGE_TOUCH_GAP = 0

    _RING_STEPS = 10

    def _recap_cards_badge_slots(
        self, w, h, card_w, card_h, reserved_boxes, obstacles, all_pins, leaders, wanted, slots,
    ) -> List[Tuple[int, int]]:
        gaps = (
            (self._RECAP_BADGE_GAP, self.layout._RECAP_CARD_GAP) if leaders
            else (self._RECAP_BADGE_TOUCH_GAP,)
        )
        for badge_gap in gaps:
            candidate = self.layout.slots._recap_card_slots(
                w, h, card_w, card_h, reserved_boxes, obstacles,
                centers=all_pins, gap=badge_gap,
                near_free_r=card_h * self._BADGE_BESIDE_PIN,
            )
            if len(candidate) > len(slots):
                slots = candidate
            if len(slots) >= wanted:
                break
        return slots

    def _recap_cards_pick_slots(self, popups, w, h, reserved_boxes, route_obstacles, leaders, all_pins):
        """The lattice for this layout: (card_w, card_h, slots)."""
        foots = [
            self.layout.graphics.cards.beside_card_footprint(
                is_pill_badge=True, pill_name_chars=len(str(p.get("label") or "")),
            )
            for p in popups
        ]
        card_w = max(fw for fw, _ in foots)
        card_h = max(fh for _, fh in foots)
        slots: List[Tuple[int, int]] = []
        for obstacles in (route_obstacles, None):
            slots = self._recap_cards_badge_slots(
                w, h, card_w, card_h, reserved_boxes, obstacles, all_pins, leaders, len(popups), slots,
            )
            if len(slots) >= len(popups):
                break
        return card_w, card_h, slots

    @staticmethod
    def _recap_cards_reveal_order(popups, all_pins) -> List[Dict]:
        cx = sum(p[0] for p in all_pins) / len(all_pins)
        cy = sum(p[1] for p in all_pins) / len(all_pins)
        return sorted(
            popups,
            key=lambda p: math.atan2(
                _recap_cards_pin_of(p)[1] - cy, _recap_cards_pin_of(p)[0] - cx
            ),
        )

    def _recap_cards_geom(self, slots, card_w, card_h, leaders, route_obstacles, ordered):
        geom = _RecapCardsGeom(
            slots, card_w, card_h, leaders, route_obstacles, self.layout.graphics.marker_radius
        )
        geom.card_hs = [
            self.layout.graphics.cards.beside_card_footprint(
                is_pill_badge=True, pill_name_chars=len(str(p.get("label") or "")),
            )[1]
            for p in ordered
        ]
        return geom

    def _recap_cards_cost(self, geom, pins_xy, background, clutter_pull, kinds=None):
        """The pin-by-slot cost matrix, and each slot's clutter penalty (for the cluster costs)."""
        slots = geom.slots
        pin_arr = np.asarray(pins_xy, dtype=float)
        slot_arr = np.asarray(slots, dtype=float) + np.array(
            [geom.card_w / 2.0, geom.card_h / 2.0]
        )
        cost = (
            (slot_arr[None, :, 0] - pin_arr[:, None, 0]) ** 2
            + (slot_arr[None, :, 1] - pin_arr[:, None, 1]) ** 2
        )
        clutter_pen = np.zeros(len(slots))
        if background is not None and len(slots):
            pull = self._CLUTTER_PULL_PX if clutter_pull is None else clutter_pull
            clutter_pen = (
                self.layout._clutter_cost(background, slots, geom.card_w, geom.card_h) * pull
            ) ** 2
            per_pin = np.repeat(clutter_pen[None, :], len(pins_xy), axis=0)
            per_pin[cost > self._CLUTTER_REACH_PX ** 2] = pull ** 2
            cost = cost + per_pin
        geom.pin_pen = self._recap_cards_pin_cover(geom, pins_xy)
        cover = self._recap_cards_route_cover(geom)
        geom.route_pen = cover + geom.pin_pen
        cost = cost + geom.route_pen[None, :]
        near2 = (geom.card_h * self._BADGE_BESIDE_PIN) ** 2
        for j, kind in enumerate(kinds or ()):
            if kind:
                d2 = (slot_arr[:, 0] - pin_arr[j, 0]) ** 2 + (slot_arr[:, 1] - pin_arr[j, 1]) ** 2
                cost[j, d2 <= near2] -= cover[d2 <= near2]
        return cost, clutter_pen

    def _recap_cards_pin_cover(self, geom, pins_xy) -> np.ndarray:
        r = float(self.layout.graphics.marker_radius)
        pen = np.zeros(len(geom.slots))
        for s, (x, y) in enumerate(geom.slots):
            hidden = sum(
                1 for px_, py_ in pins_xy
                if x < px_ + 1.2 * r and px_ - 1.2 * r < x + geom.card_w
                and y < py_ + 0.5 * r and py_ - 3 * r < y + geom.card_h
            )
            pen[s] = hidden * (2 * self._ROUTE_COVER_PULL_PX) ** 2
        return pen

    def _recap_cards_route_cover(self, geom) -> np.ndarray:
        pen = np.zeros(len(geom.slots))
        if geom.grid is None:
            return pen
        c = geom.cell
        for s, (x, y) in enumerate(geom.slots):
            box = geom.grid[int(y // c):int((y + geom.card_h) // c) + 1, int(x // c):int((x + geom.card_w) // c) + 1]
            # The grid is grown a cell all round, so a line runs ~3 cells wide.
            covered = np.count_nonzero(box) * c / 3.0
            # Per badge WIDTH: a line straight across a slim pill is a full crossing.
            pen[s] = (min(self._ROUTE_COVER_MAX, covered / min(geom.card_w, geom.card_h))
                      * self._ROUTE_COVER_PULL_PX) ** 2
        return pen

    def _recap_cards_route_penalty(self, geom, cost, pins_xy) -> None:
        if geom.grid is None or not geom.leaders:
            return
        beside2 = (geom.card_h * self._BADGE_BESIDE_PIN) ** 2
        for j, (px_, py_) in enumerate(pins_xy):
            for sidx in range(len(geom.slots)):
                if cost[j, sidx] <= beside2:
                    continue
                if geom.leader_hits(px_, py_, sidx):
                    cost[j, sidx] += self._ROUTE_CROSS_PENALTY

    @staticmethod
    def _recap_cards_kind(popup: Dict) -> int:
        data = popup.get("data") or {}
        return 2 if data.get("inaccessible") else 1 if data.get("is_stopby") else 0

    def _recap_cards_clusters(self, kinds, pins_xy) -> List[List[int]]:
        link_dist = self.layout.graphics.marker_radius * self._PAIR_DISTANCE_MARKERS
        clusters = []
        for k in sorted(set(kinds)):
            rows = [j for j, kj in enumerate(kinds) if kj == k]
            clusters += [
                [rows[i] for i in grp]
                for grp in _cluster_points_by_distance([pins_xy[j] for j in rows], link_dist)
            ]
        return clusters

    def _recap_cards_claim_cluster(self, geom, idxs, pins_xy, walked, clutter_pen, free, slot_for):
        slots = geom.slots
        ax = sum(pins_xy[i][0] for i in idxs) / len(idxs)
        ay = sum(pins_xy[i][1] for i in idxs) / len(idxs)

        def shared_cost(s: int) -> float:
            return geom.d2(s, (ax, ay)) + clutter_pen[s] + geom.route_pen[s] + (
                self._ROUTE_CROSS_PENALTY if geom.leader_hits(ax, ay, s) else 0.0
            )

        def block(head: int) -> List[int]:
            return [head] + sorted(
                (s for s in free if s != head),
                key=lambda s: (
                    slots[s][1] != slots[head][1],  # the cell beside it on its own row first
                    geom.d2(s, geom.centre(head)) + clutter_pen[s] + geom.pin_pen[s]
                    + (self._ROUTE_CROSS_PENALTY if geom.leader_hits(ax, ay, s) else 0.0),
                ),
            )[: len(idxs) - 1]

        heads = sorted(free, key=shared_cost)[:12]
        near = min((block(hd) for hd in heads),
                   key=lambda b: shared_cost(b[0]) + sum(geom.pin_pen[s] for s in b[1:]))
        # Earliest stop to the left-most box, so a cluster reads in the order it was walked.
        for i, sidx in zip(
            sorted(idxs, key=lambda i: walked[i]),
            sorted(near, key=lambda s: slots[s]),
        ):
            slot_for[i] = sidx
        claimed = set(near)
        card_w, card_h = geom.card_w, geom.card_h
        free = [
            s for s in free
            if s not in claimed
            and not any(
                slots[s][0] < slots[c][0] + card_w and slots[s][0] + card_w > slots[c][0]
                and slots[s][1] < slots[c][1] + card_h and slots[s][1] + card_h > slots[c][1]
                for c in claimed
            )
        ]
        return claimed, free

    def _recap_cards_lock_clusters(self, geom, clusters, pins_xy, walked, clutter_pen, slot_for, total, kinds=None):
        free = list(range(len(geom.slots)))
        locked = set()
        for idxs in clusters:
            if len(idxs) < 2:
                continue
            if not geom.leaders and kinds is not None and kinds[idxs[0]] == 0:
                continue
            claimed, free = self._recap_cards_claim_cluster(
                geom, idxs, pins_xy, walked, clutter_pen, free, slot_for
            )
            locked.update(idxs)
            edge = (geom.card_w + self.layout._RECAP_CARD_GAP) * self._CLUSTER_ROOM
            buffer = {
                sidx for sidx in free
                if any(math.dist(geom.centre(sidx), geom.centre(c)) < edge for c in claimed)
            } if geom.leaders else set()
            if len(free) - len(buffer) >= total - len(locked):
                free = [sidx for sidx in free if sidx not in buffer]
        return locked, free

    @staticmethod
    def _recap_cards_match_kinds(kinds, locked, cost, free, slot_for) -> None:
        for k in sorted(set(kinds)):
            rows = [j for j, kj in enumerate(kinds) if kj == k and j not in locked]
            if not rows:
                continue
            picked = linear_sum_assignment(cost[np.ix_(rows, free)])[1]
            for j, c in zip(rows, picked):
                slot_for[j] = free[c]
            taken = {free[c] for c in picked}
            free = [s for s in free if s not in taken]

    @staticmethod
    def _recap_cards_lock_start(walked, locked, cost, free, slot_for) -> Optional[int]:
        start = next((j for j, wk in enumerate(walked) if wk == 0), None)
        if start is None or start in locked or not free:
            return None
        cell = min(free, key=lambda s: cost[start, s])
        slot_for[start] = cell
        free.remove(cell)
        locked.add(start)
        return start

    @staticmethod
    def _recap_cards_crosses(a1, a2, b1, b2) -> bool:
        def turn(p, q, r):
            return (r[1] - p[1]) * (q[0] - p[0]) - (q[1] - p[1]) * (r[0] - p[0])

        return (
            (turn(b1, b2, a1) > 0) != (turn(b1, b2, a2) > 0)
            and (turn(a1, a2, b1) > 0) != (turn(a1, a2, b2) > 0)
        )

    def _recap_cards_untangle(self, geom, slot_for, pins_xy, kinds, locked) -> None:
        n = len(kinds)

        def leader(j: int) -> Tuple[Tuple[float, float], Tuple[float, float]]:
            sx, sy = geom.slots[slot_for[j]]
            px, py = pins_xy[j]
            return (px, py), _anchor_point(px, py, sx, sy, geom.card_w, geom.card_hs[j])

        for _ in range(n * n if geom.leaders else 0):
            swapped = False
            for a in range(n):
                for b in range(a + 1, n):
                    if kinds[a] != kinds[b] or a in locked or b in locked:
                        continue  # trading here would scatter the kinds or a cluster
                    if not self._recap_cards_crosses(*leader(a), *leader(b)):
                        continue
                    if geom.leader_hits(*pins_xy[a], slot_for[b]) or geom.leader_hits(
                        *pins_xy[b], slot_for[a]
                    ):
                        continue  # untangling these two would put one over the route
                    slot_for[a], slot_for[b] = slot_for[b], slot_for[a]
                    swapped = True
            if not swapped:
                break

    def _recap_cards_order_runs(self, geom, slot_for, kinds, walked, keep=frozenset()) -> None:
        slots = geom.slots
        xs_used = sorted({slots[s][0] for s in slot_for})
        pitch = min((b - a for a, b in zip(xs_used, xs_used[1:])), default=geom.card_w) or geom.card_w
        run_gap = pitch * 2
        rows: Dict[int, List[int]] = {}
        for j in range(len(slot_for)):
            y = slots[slot_for[j]][1]
            near_row = next((r for r in rows if abs(r - y) <= self._SAME_ROW_PX), y)
            rows.setdefault(near_row, []).append(j)
        for row in rows.values():
            run: List[int] = []
            for j in sorted(row, key=lambda j: slots[slot_for[j]][0]) + [None]:
                if run and (j is None or slots[slot_for[j]][0] - slots[slot_for[run[-1]]][0] > run_gap):
                    if len({kinds[i] for i in run}) == 1:
                        run = [i for i in run if i not in keep]
                    cells = sorted((slot_for[i] for i in run), key=lambda s: slots[s][0])
                    for i, s in zip(sorted(run, key=lambda i: (kinds[i], walked[i])), cells):
                        slot_for[i] = s
                    run = []
                if j is not None:
                    run.append(j)

    def _recap_cards_free_spot(self, pin, cw, ch, others, reserved_boxes, obstacles, bounds, pins=()):
        left, top, right, bottom = bounds
        half = self.layout._RECAP_CARD_GAP / 2
        pad = self.layout._RECAP_CARD_OBSTACLE_PAD
        r = float(self.layout.graphics.marker_radius) + pad
        boxes = [(b[0] - half, b[1] - half, b[2] + half, b[3] + half) for b in others] + list(reserved_boxes or ())

        def free(x0: float, y0: float, with_route: bool) -> bool:
            if x0 < left or y0 < top or x0 + cw > right or y0 + ch > bottom:
                return False
            if any(x0 < x1 and x0 + cw > x0_ and y0 < y1 and y0 + ch > y0_ for x0_, y0_, x1, y1 in boxes):
                return False
            if not with_route:
                return not any(x0 - r <= qx <= x0 + cw + r and y0 - r <= qy <= y0 + ch + r for qx, qy in pins)
            return not (obstacles is not None and len(obstacles) and bool(np.any(
                (obstacles[:, 0] >= x0 - pad) & (obstacles[:, 0] <= x0 + cw + pad)
                & (obstacles[:, 1] >= y0 - pad) & (obstacles[:, 1] <= y0 + ch + pad))))

        spot = self.layout.ring._ring_find_spot(pin[0], pin[1], cw, ch, free, self._RING_STEPS)
        return None if spot is None else (int(spot[1]), int(spot[2]))

    def _recap_cards_pull_in(self, geom, slot_for, pins_xy, locked, kinds, w, h, reserved_boxes, route_obstacles) -> None:
        margin = self.layout._RECAP_CARD_MARGIN
        bounds = (margin, max(margin, tuning.OVERVIEW_TOP_CARD_CLEARANCE), w - margin, _card_bottom_limit(h, margin))
        cw = geom.card_w
        boxes = {j: (*geom.slots[s], geom.slots[s][0] + cw, geom.slots[s][1] + geom.card_hs[j]) for j, s in enumerate(slot_for)}

        def gap(j: int, box) -> float:
            px, py = pins_xy[j]
            return math.hypot(max(box[0] - px, 0, px - box[2]), max(box[1] - py, 0, py - box[3]))

        def cut_off(j: int, box) -> bool:
            """The straight line from the pin to the badge runs over the route (the badge is across it from its stop)."""
            if geom.grid is None:
                return False
            px, py = pins_xy[j]
            ax, ay = _anchor_point(px, py, box[0], box[1], cw, box[3] - box[1])
            return _leader_over_route(px, py, ax, ay, geom.grid, geom.gw, geom.gh, geom.cell, geom.skip)

        far = [j for j, b in boxes.items()
               if kinds[j] and j not in locked and gap(j, b) > self._BADGE_FAR_PX and cut_off(j, b)]
        for j in sorted(far, key=lambda j: -gap(j, boxes[j])):
            ch = geom.card_hs[j]
            spot = self._recap_cards_free_spot(
                pins_xy[j], cw, ch, [b for k, b in boxes.items() if k != j], reserved_boxes, route_obstacles, bounds,
                pins_xy)
            if spot is None:
                continue
            moved = (spot[0], spot[1], spot[0] + cw, spot[1] + ch)
            if gap(j, moved) + 40 < gap(j, boxes[j]):
                geom.slots.append(spot)
                slot_for[j] = len(geom.slots) - 1
                boxes[j] = moved

    @staticmethod
    def _recap_cards_shared_leaders(geom, clusters, pins_xy, slot_for, leaders):
        cluster_anchor: Dict[int, Tuple[float, float]] = {}
        suppressed = set(range(len(slot_for))) if not leaders else set()
        for idxs in clusters if leaders else ():
            if len(idxs) < 2:
                continue
            ccx = sum(pins_xy[i][0] for i in idxs) / len(idxs)
            ccy = sum(pins_xy[i][1] for i in idxs) / len(idxs)
            rep = min(
                idxs,
                key=lambda i: math.hypot(
                    geom.slots[slot_for[i]][0] + geom.card_w / 2.0 - ccx,
                    geom.slots[slot_for[i]][1] + geom.card_hs[i] / 2.0 - ccy,
                ),
            )
            cluster_anchor[rep] = (ccx, ccy)
            suppressed.update(i for i in idxs if i != rep)
        return cluster_anchor, suppressed

    @staticmethod
    def _recap_cards_leader_via(geom, slot_for, j, pin, anchor, route_x, route_y):
        px, py = pin
        ax, ay = anchor
        if px == ax or py == ay:
            return None
        via_h, via_v = (ax, py), (px, ay)
        boxes = [
            (geom.slots[slot_for[i]][0], geom.slots[slot_for[i]][1],
             geom.slots[slot_for[i]][0] + geom.card_w,
             geom.slots[slot_for[i]][1] + geom.card_hs[i])
            for i in range(len(slot_for)) if i != j
        ]

        def bend_cost(via: Tuple[float, float]) -> Tuple[int, int]:
            legs = ((px, py, via[0], via[1]), (via[0], via[1], ax, ay))
            return (
                sum(_segment_hits_box(*leg, box) for leg in legs for box in boxes),
                sum(_leader_crosses_route(*leg, route_x, route_y) for leg in legs),
            )

        # The default elbow (no leader_via) is via_h, so only switch on a strict win.
        return via_v if bend_cost(via_v) < bend_cost(via_h) else None

    def _recap_cards_stamp(
        self, ordered, geom, slot_for, pins_xy, cluster_anchor, suppressed, route_obstacles,
    ) -> None:
        """Writes each badge's box, line color and leader onto its popup."""
        route_x = route_obstacles[:, 0] if route_obstacles is not None else None
        route_y = route_obstacles[:, 1] if route_obstacles is not None else None
        palette = tuning.RECAP_LINE_COLOR_PALETTE
        for j, popup in enumerate(ordered):
            sx, sy = geom.slots[slot_for[j]]
            CardSpot.stamp(popup, beside_box=(int(sx), int(sy)))
            CardStyle.stamp(popup, is_pill_badge=True)  # what the recap draws
            BadgeStyle.stamp(popup, recap_line_color=palette[j % len(palette)])
            if j in suppressed:
                CardStyle.stamp(popup, suppress_leader_line=True)
                LeaderStyle.clear(popup, leader_via=True)
                continue
            CardStyle.clear(popup, suppress_leader_line=True)
            LeaderStyle.clear(popup, leader_from=True)
            if j in cluster_anchor:
                LeaderStyle.stamp(popup, leader_from=cluster_anchor[j])
            px, py = cluster_anchor.get(j, pins_xy[j])
            anchor = _anchor_point(px, py, sx, sy, geom.card_w, geom.card_hs[j])
            LeaderStyle.clear(popup, leader_via=True)
            via = self._recap_cards_leader_via(
                geom, slot_for, j, (px, py), anchor, route_x, route_y
            )
            if via is not None:
                LeaderStyle.stamp(popup, leader_via=via)

    def _layout_recap_cards(
        self,
        popups: List[Dict],
        w: int,
        h: int,
        reserved_boxes: Optional[List[Tuple[float, float, float, float]]] = None,
        route_obstacles: Optional[np.ndarray] = None,
        background: Optional[np.ndarray] = None,
        leaders: bool = True,
        clutter_pull: Optional[float] = None,
        total_points: Optional[int] = None,
    ) -> List[Dict]:
        if not popups:
            return []

        all_pins = [_recap_cards_pin_of(p) for p in popups]
        card_w, card_h, slots = self._recap_cards_pick_slots(
            popups, w, h, reserved_boxes, route_obstacles, leaders, all_pins,
        )

        ordered = self._recap_cards_reveal_order(popups, all_pins)

        if len(slots) < len(ordered):
            logger.warning(
                "Recap layout: only %d free pill-badge slots for %d popup cards — "
                "showing %d of them.",
                len(slots), len(ordered), len(slots),
            )
            ordered = ordered[: len(slots)]
        if not ordered:
            return []

        pins_xy = [_recap_cards_pin_of(p) for p in ordered]
        geom = self._recap_cards_geom(slots, card_w, card_h, leaders, route_obstacles, ordered)
        cost, clutter_pen = self._recap_cards_cost(
            geom, pins_xy, background, clutter_pull, [self._recap_cards_kind(p) for p in ordered])
        self._recap_cards_route_penalty(geom, cost, pins_xy)

        kinds = [self._recap_cards_kind(p) for p in ordered]
        walked = [p.get("index", 0) for p in ordered]
        slot_for = [0] * len(ordered)
        clusters = self._recap_cards_clusters(kinds, pins_xy)
        locked, free = self._recap_cards_lock_clusters(
            geom, clusters, pins_xy, walked, clutter_pen, slot_for, len(ordered), kinds
        )
        start = self._recap_cards_lock_start(walked, locked, cost, free, slot_for)
        self._recap_cards_match_kinds(kinds, locked, cost, free, slot_for)
        self._recap_cards_untangle(geom, slot_for, pins_xy, kinds, locked)
        self._recap_cards_order_runs(geom, slot_for, kinds, walked, keep={start} - {None})
        self._recap_cards_pull_in(geom, slot_for, pins_xy, locked, kinds, w, h, reserved_boxes, route_obstacles)
        cluster_anchor, suppressed = self._recap_cards_shared_leaders(
            geom, clusters, pins_xy, slot_for, leaders
        )
        self._recap_cards_stamp(ordered, geom, slot_for, pins_xy, cluster_anchor, suppressed, route_obstacles)
        for p, (px_, py_), bh in zip(ordered, pins_xy, geom.card_hs):
            bx, by = known(CardSpot.from_popup(p).beside_box) or (px_, py_)
            gap = math.hypot(max(bx - px_, 0, px_ - bx - geom.card_w), max(by - py_, 0, py_ - by - bh))
            BadgeStyle.stamp(p, badge_far=gap > self._BADGE_FAR_PX)
        self._recap_cards_match_pin_colors(ordered, total_points)
        return ordered

    def _recap_cards_match_pin_colors(self, ordered: List[Dict], total_points: Optional[int]) -> None:
        total = total_points if total_points is not None else 1 << 30
        for p in ordered:
            if known(LeaderStyle.from_popup(p).border_color) is not None:
                continue  # the caller coloured this one itself (the finale: its dot and badge already match)
            label, color, _ = self.layout.pins.label_and_color(
                {**p, "data": p.get("data") or {}, "index": p.get("index", -1)}, total)
            if label in ("S", "E", "×") or is_stopby_label(label):
                BadgeStyle.stamp(p, recap_line_color=tuple(color))
            else:
                BadgeStyle.stamp(p, pin_color=BadgeStyle.from_popup(p).recap_line_color)
