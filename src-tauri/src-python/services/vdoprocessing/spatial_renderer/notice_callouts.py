"""The course overview's stop-by and closed-place notices, shown like the permit warning: the map dims except round
the places concerned and the notice sits beside the biggest group of them. The closed notice cross-fades in over the
stop-by one."""

from contextlib import nullcontext
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from services import tuning

from .spotlight import route_integral, smoothstep

Box = Tuple[float, float, float, float]


def _largest_group(pins: List[Tuple[float, float]], link: float) -> Tuple[float, float]:
    """The middle of the biggest bunch of `pins` (each within `link` px of another of its bunch)."""
    groups: List[List[Tuple[float, float]]] = []
    for pin in pins:
        near = [g for g in groups if any(np.hypot(pin[0] - x, pin[1] - y) <= link for x, y in g)]
        merged = [pin] + [p for g in near for p in g]
        groups = [g for g in groups if not any(g is n for n in near)] + [merged]
    best = max(groups, key=len)
    return float(np.mean([p[0] for p in best])), float(np.mean([p[1] for p in best]))


def _covered(boxes: Sequence[Box], w: int, h: int, pad: int, x: np.ndarray, y: np.ndarray, bw: int, bh: int):
    """How many px of `boxes` (grown by `pad`) each bw x bh box at (x, y) covers."""
    mask = np.zeros((h, w), np.int32)
    for x0, y0, x1, y1 in boxes:
        mask[max(0, int(y0) - pad):max(0, int(y1) + pad), max(0, int(x0) - pad):max(0, int(x1) + pad)] = 1
    total = route_integral(mask)
    return total[y + bh, x + bw] - total[y, x + bw] - total[y + bh, x] + total[y, x]


def _free_spot(
    pin: Tuple[float, float], size: Tuple[int, int], avoid: Sequence[Box], route: Sequence[Box], w: int, h: int,
    edge: int, pad: int,
) -> Tuple[int, int]:
    """The spot for a `size` notice that covers nothing in `avoid`; among those, the least of the route, then the
    nearest to `pin`. Every spot is tried. With no clear one at all, the one covering least."""
    bw, bh = size
    x, y = (v.ravel() for v in np.meshgrid(np.arange(edge, w - bw - edge + 1, 8), np.arange(edge, h - bh - edge + 1, 8)))
    hard = _covered(avoid, w, h, pad, x, y, bw, bh)
    line = _covered(route, w, h, 0, x, y, bw, bh)
    far = np.hypot(x + bw / 2 - pin[0], y + bh / 2 - pin[1])
    best = np.lexsort((far, line, hard))[0]
    return int(x[best]), int(y[best])


class NoticeCallouts:
    """`kinds`: (kind "stopby" / "closed", the time it comes in, [(card index, pin, card box or None)]), in time
    order. `avoid`: the HUD, every card shown by then and every pin, none of which a notice may cover; `route`: the
    line, covered only if there is no other room."""

    def __init__(
        self, graphics, kinds: Sequence[Tuple], avoid: List[Box], route: List[Box], w: int, h: int,
        banners: Callable = nullcontext,
    ):
        self.graphics, self.w, self.h, self.k = graphics, w, h, h / 1080.0
        self.banners = banners  # the themed design's notice colors, while drawing
        self.kinds, self.boxes = [], []
        with self.banners():
            for kind, at, places in kinds:
                box = graphics.hud.stopby_notice_box(w, h, kind)
                size = (int(box[2] - box[0]), int(box[3] - box[1]))
                pin = _largest_group([p for _, p, _ in places], 220 * self.k)
                x, y = _free_spot(pin, size, avoid, route, w, h, int(28 * self.k), int(10 * self.k))
                placed = (x, y, x + size[0], y + size[1])
                self.boxes.append(placed)
                self.kinds.append((kind, at, places, (x - int(box[0]), y - int(box[1])), placed))
        self._masks: Dict[tuple, np.ndarray] = {}

    def _dimmed(self, n: int, shown: frozenset, lit: Optional[Box]) -> np.ndarray:
        """How much of the dim each pixel takes (1 outside the lit places, 0 in them) for notice `n`."""
        key = (n, shown, None if lit is None else tuple(int(v) for v in lit))
        if key not in self._masks:
            _, _, places, _, banner = self.kinds[n]
            mask = np.zeros((self.h, self.w), np.uint8)
            radius = int(tuning.PERMIT_SPOT_RADIUS_PX * self.k)
            boxes = [banner] + ([lit] if lit is not None else [])
            for index, (px, py), card in places:
                cv2.circle(mask, (int(px), int(py - radius * 0.35)), radius, 255, -1)
                if card is not None and index in shown:
                    boxes.append(card)
            for x0, y0, x1, y1 in boxes:
                cv2.rectangle(mask, (int(x0 - 18 * self.k), int(y0 - 18 * self.k)), (int(x1), int(y1)), 255, -1)
            blur = 2 * int(radius * 0.6) + 1
            if len(self._masks) > 64:  # a growing spotlight card makes a new one each frame
                self._masks.clear()
            self._masks[key] = 1.0 - cv2.GaussianBlur(mask, (blur, blur), 0).astype(np.float32) / 255.0
        return self._masks[key]

    def draw(
        self, frame: np.ndarray, t: float, shown: frozenset = frozenset(), lit: Optional[Box] = None,
        hide: float = 0.0, marker_color=tuning.STOPBY_PIN_COLOR,
    ) -> np.ndarray:
        """`shown`: card indices drawn now; `lit`: another box to keep bright (the spotlight card); `hide` 0..1: how
        far the permit warning has taken over."""
        cross = tuning.NOTICE_CROSSFADE_SECONDS
        up = [smoothstep((t - at) / cross) for _, at, _, _, _ in self.kinds]
        # each notice gives way to the next one as that comes in
        strength = [u * (1.0 - (up[n + 1] if n + 1 < len(up) else 0.0)) * (1.0 - hide) for n, u in enumerate(up)]
        if max(strength, default=0.0) <= 0:
            return frame
        dim = sum(s * self._dimmed(n, shown, lit) for n, s in enumerate(strength) if s > 0)
        frame = (frame * (1.0 - tuning.PERMIT_DIM * dim)[..., None]).astype(np.uint8)
        with self.banners():
            for (kind, _, _, (dx, dy), _), s in zip(self.kinds, strength):
                if s > 0:
                    frame = self.graphics.hud.render_stopby_notice(
                        frame, alpha=s, marker_color=marker_color, kind=kind, x_offset=dx, y_offset=dy)
        return frame
