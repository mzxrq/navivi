# Notes: .agents/pymap/services/vdoprocessing/spatial_renderer/pill_slots.md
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
        top, bottom = band_top, band_bottom
        for rx1, ry1, rx2, ry2 in reserved_boxes or ():
            if x < rx2 and x + card_w > rx1 and ry2 > top:
                if ry1 <= top:
                    top = ry2
                else:
                    bottom = min(bottom, ry1)
        return self._slots_axis(int(bottom - top), card_h, gap, top)

    def _slots_slide_bands(self, rows_for, card_w, card_h, gap, band_top, band_bottom, reserved_boxes, slot_ok) -> None:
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
