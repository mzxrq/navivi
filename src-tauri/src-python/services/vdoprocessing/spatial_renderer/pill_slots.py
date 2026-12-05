"""The candidate cells of the pill lattice (SpatialRenderer.layout.slots)."""

import math
from typing import Dict, List, Optional, Tuple

import numpy as np

from services import tuning

from .layout_geometry import (
    _card_bottom_limit,
)


class PillSlots:
    """Cells covering the whole frame, off the route, pins and reserved boxes."""

    def __init__(self, layout) -> None:
        self.layout = layout

    def _recap_card_slots(
        self,
        w: int,
        h: int,
        card_w: int,
        card_h: int,
        reserved_boxes: Optional[List[Tuple[float, float, float, float]]] = None,
        route_obstacles: Optional[np.ndarray] = None,
        centers: Optional[List[Tuple[float, float]]] = None,
        gap: Optional[float] = None,
        near_free_r: float = 0.0,
    ) -> List[Tuple[int, int]]:
        """Candidate card positions on a disjoint lattice covering the WHOLE
        frame — not just its border — minus any that would cover the route
        line, a pin, or `reserved_boxes` (the summary card's own corner,
        composited over the recap afterwards).

        `near_free_r` (with `centers`) is how far from a pin the keep-off-
        the-route rule is waived. Every stop SITS on the route, so that rule
        leaves no slot at all beside a pin on a route that hugs a coast or a
        street: each badge is then placed in the nearest open space, which
        is across the water, and the frame fills with long crossing leader
        lines. A badge resting against its own stop, over a few pixels of
        line, reads better than a line chasing it across the map.

        Spanning the interior is what lets a card sit in open space near
        its own pin instead of being pushed out to the frame edge: a route
        with a big empty region in the middle (open water, say) has plenty
        of room there, and leaving it unused both wastes the frame and
        makes every leader line longer than it needs to be. The lattice
        pitch is the card's own size plus a gap, so two slots can never
        overlap however many cards end up placed, and it is centred in the
        leftover space so the arrangement doesn't bias to one side."""
        margin = self.layout._RECAP_CARD_MARGIN
        gap = self.layout._RECAP_CARD_GAP if gap is None else gap
        pad = self.layout._RECAP_CARD_OBSTACLE_PAD
        ox = oy = None
        if route_obstacles is not None and len(route_obstacles):
            ox, oy = route_obstacles[:, 0], route_obstacles[:, 1]

        def slot_ok(x: int, y: int, over_route_ok: bool = False) -> bool:
            if (
                x < margin or y < margin or x + card_w > w - margin
                or y + card_h > _card_bottom_limit(h, margin)
            ):
                return False
            if any(
                x < rx2 and x + card_w > rx1 and y < ry2 and y + card_h > ry1
                for rx1, ry1, rx2, ry2 in (reserved_boxes or ())
            ):
                return False
            if not over_route_ok and ox is not None and bool(
                np.any(
                    (ox >= x - pad) & (ox <= x + card_w + pad)
                    & (oy >= y - pad) & (oy <= y + card_h + pad)
                )
            ):
                return False
            return True

        xs = self._slots_axis(w - 2 * margin, card_w, gap, margin)
        # Rows are laid out in the band slot_ok actually allows — below the top clearance, above
        # the caption band — not across the whole frame height. Measured over the frame, the last
        # row came out just below the caption band and every cell in it was then thrown away: a
        # tall badge (the lattice is pitched for the longest NAME) lost a whole row of the frame
        # to nine pixels, and the stops down there had no cell within reach of their pins.
        #
        # And per COLUMN, against whatever is reserved below it (the summary card's corner, the
        # stop-by notice): those columns' rows stop above it, so their bottom row lands where a
        # full-height badge still clears. One row for the whole frame instead put that row where
        # only a short name fitted, and the longest name on the route — the one whose badge is
        # tallest — was pushed out of the block of stops it belongs to and left on its own.
        band_top = max(margin, tuning.OVERVIEW_TOP_CARD_CLEARANCE)
        band_bottom = _card_bottom_limit(h, margin)

        rows_for = {
            x: self._slots_column_rows(
                x, card_w, card_h, gap, band_top, band_bottom, reserved_boxes
            )
            for x in xs
        }
        self._slots_slide_bands(rows_for, card_w, card_h, gap, band_top, band_bottom, reserved_boxes, slot_ok)
        ys = sorted({y for col in rows_for.values() for y in col})
        if not xs or not ys:
            return []
        if centers is not None:
            return self._slots_by_pin(xs, rows_for, centers, card_w, card_h, near_free_r, slot_ok)
        return [(int(x), int(y)) for x in xs for y in rows_for[x] if slot_ok(x, y)]

    @staticmethod
    def _slots_axis(available: int, size: int, gap: float, start: float) -> List[int]:
        """Evenly pitched cell origins along one axis, centred in the leftover space."""
        pitch = size + gap
        count = int((available + gap) // pitch)
        if count <= 0:
            return []
        slack = available - (count * size + (count - 1) * gap)
        first = start + slack // 2
        return [int(first + i * pitch) for i in range(count)]

    def _slots_column_rows(
        self,
        x: int,
        card_w: int,
        card_h: int,
        gap: float,
        band_top: float,
        band_bottom: float,
        reserved_boxes: Optional[List[Tuple[float, float, float, float]]],
    ) -> List[int]:
        """Row origins for the column at `x`.

        A reserved box over the TOP of the band (the course style's headline, as wide as
        its longest line) shortens the column from above; one below it from below. Cutting
        the bottom back to a top box's own top edge left those columns with no rows at
        all, and the headline spans half the frame: every badge was crowded into the
        right-hand columns, a long way from its own pin."""
        top, bottom = band_top, band_bottom
        for rx1, ry1, rx2, ry2 in reserved_boxes or ():
            if x < rx2 and x + card_w > rx1 and ry2 > top:
                if ry1 <= top:
                    top = ry2
                else:
                    bottom = min(bottom, ry1)
        return self._slots_axis(int(bottom - top), card_h, gap, top)

    def _slots_slide_bands(self, rows_for, card_w, card_h, gap, band_top, band_bottom, reserved_boxes, slot_ok) -> None:
        """Columns sharing one band (the same reserved boxes above and below) move their rows together within the
        band's spare height: up, centred or down, whichever leaves the most cells clear of the route and pins (centred
        on a tie), so the rows stay aligned. Centred only, the course style's one row under its headline sat on the
        closed places and the ferry line right of Tomogashima, and 9, 10, 11 had no cell beside the island."""
        bands: Dict[Tuple[float, float], List[int]] = {}
        for x in rows_for:
            top, bottom = band_top, band_bottom
            for rx1, ry1, rx2, ry2 in reserved_boxes or ():
                if x < rx2 and x + card_w > rx1 and ry2 > top:
                    if ry1 <= top:
                        top = ry2
                    else:
                        bottom = min(bottom, ry1)
            bands.setdefault((top, bottom), []).append(x)
        for (top, bottom), cols in bands.items():
            rows = rows_for[cols[0]]
            if not rows:
                continue
            slack = int(bottom - top) - (len(rows) * card_h + (len(rows) - 1) * gap)
            lo, hi = -(int(slack) // 2), int(slack) - int(slack) // 2
            best = max((0, lo, hi), key=lambda d: (sum(slot_ok(x, y + d) for x in cols for y in rows), d == 0))
            if best:
                for x in cols:
                    rows_for[x] = [int(y + best) for y in rows_for[x]]

    @staticmethod
    def _slots_by_pin(
        xs: List[int],
        rows_for: Dict[int, List[int]],
        centers: List[Tuple[float, float]],
        card_w: int,
        card_h: int,
        near_free_r: float,
        slot_ok,
    ) -> List[Tuple[int, int]]:
        """Every slot still comes off the one frame-wide lattice, so badges
        line up in columns and rows however they are matched; what
        `centers` changes is WHICH cells are offered: the cell each pin
        sits in and the ring around it, nearest pin first. A cell beside
        its own pin may cover the route (near_free_r) — that is the
        point of asking for it."""
        taken: set = set()
        slots = []
        for cx, cy in centers:
            for x in xs:
                for y in rows_for[x]:
                    if (x, y) in taken:
                        continue
                    r = math.hypot(x + card_w / 2.0 - cx, y + card_h / 2.0 - cy)
                    if not slot_ok(x, y, over_route_ok=r <= near_free_r):
                        continue
                    taken.add((x, y))
                    slots.append((int(x), int(y), r))
        # Nearest-to-a-pin first, so a short candidate list is the close cells.
        slots.sort(key=lambda s: s[2])
        return [(x, y) for x, y, _ in slots]
