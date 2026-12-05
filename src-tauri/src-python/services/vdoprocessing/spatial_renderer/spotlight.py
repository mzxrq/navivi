"""The spotlight, shared by the course overview and the walk / map overviews: as a stop's card pops up it grows from
its small card to a big one with the name inside its photo (a phone shows the small cards' photos but cannot read a
name at their size), rests in a free spot clear of the banners, notices, pins and route, then settles back."""

from __future__ import annotations

import math
from typing import Dict, Optional, Sequence, Tuple

import cv2
import numpy as np

from services import tuning
from services.vdoprocessing.overview_model import CardSpot

Box = Tuple[float, float, float, float]


def smoothstep(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def phase(elapsed: float, start: float = 0.0, end: Optional[float] = None) -> float:
    """0..1 through a spotlight that runs from `start` to `end` seconds (SPOTLIGHT_SECONDS long by default): up over
    the ease, held at 1, down over the ease."""
    end = start + tuning.SPOTLIGHT_SECONDS if end is None else end
    x = elapsed - start
    if x < 0 or elapsed >= end:
        return 0.0
    ease = min(tuning.SPOTLIGHT_EASE_SECONDS, (end - start) / 4)
    return max(0.0, min(1.0, x / ease, (end - elapsed) / ease))


def route_integral(mask: np.ndarray) -> np.ndarray:
    """Summed-area table of a boolean route mask, for counting route pixels under a box in O(1)."""
    return np.pad(mask.astype(np.int32).cumsum(0).cumsum(1), ((1, 0), (1, 0)))


def route_mask(points: Optional[np.ndarray], w: int, h: int, radius: int = 5) -> Optional[np.ndarray]:
    """A boolean mask of the route's points (drawn `radius` px thick), or None when there are none."""
    if points is None or not len(points):
        return None
    pts = np.asarray(points, dtype=float).reshape(-1, 2)
    mask = np.zeros((h, w), np.uint8)
    mask[np.clip(pts[:, 1].round().astype(int), 0, h - 1), np.clip(pts[:, 0].round().astype(int), 0, w - 1)] = 1
    size = 2 * radius + 1
    return cv2.dilate(mask, np.ones((size, size), np.uint8)).astype(bool)


def big_scale(graphics, h: int) -> float:
    return tuning.SPOTLIGHT_WIDTH_PX * (h / 1080.0) / graphics.cards.BESIDE_CARD_BASE_W


def big_size(graphics, hud: Dict, w: int, h: int) -> Tuple[int, int]:
    """(width, height) of `hud`'s card at its full spotlight size."""
    grown = dict(hud, card_scale=big_scale(graphics, h), spot_label=True, beside_box=(0, 0))
    return graphics.cards.popup_card_geometry(grown, w, h)[2:]


def _overlap(a: Box, b: Box) -> float:
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def badge_overhang(h: int) -> int:
    """How far a card's pin badge sticks out past its top and left edges, with a little air."""
    return int(tuning.CARD_BADGE_PX * (h / 1080.0) * tuning.CARD_BADGE_OUT) + 6


def clear_of_badges(boxes: Optional[Sequence[Box]], h: int) -> list:
    """`boxes` (banners, notices) grown right and down so that a card laid outside them keeps its badge outside too."""
    out = badge_overhang(h)
    return [(x0, y0, x1 + out, y1 + out) for x0, y0, x1, y1 in boxes or ()]


def pick_center(
    origin: Tuple[float, float], size: Tuple[int, int], frame: Tuple[int, int], pins: Sequence[Box],
    others: Sequence[Box], banned: Sequence[Box], integral: Optional[np.ndarray],
) -> Tuple[float, float]:
    """Where a `size` card rests: of every spot in the frame that is clear of the `banned` boxes (banners, notices),
    one off the pins, then off the route line, then off other cards, and then the nearest to `origin` (its small card's
    centre). Pins come first: with the banners up, a wide card can have room off the route only on top of pins."""
    (w, h), (gw, gh), (ox, oy) = frame, size, origin
    s = h / 1080.0
    margin, top, bottom = int(0.03 * h), int(0.22 * h), h - int(0.03 * h)
    best, best_cost = None, None
    banned = clear_of_badges(banned, h)
    step = max(8, int(24 * s))
    out = badge_overhang(h)
    for y0 in range(top, bottom - gh + 1, step):
        for x0 in range(margin, w - margin - gw + 1, step):
            box = (x0 - out, y0 - out, x0 + gw, y0 + gh)  # the card with its pin badge
            if any(_overlap(box, b) > 0 for b in banned):
                continue
            line = 0.0
            if integral is not None:
                ya, yb, xa, xb = max(0, y0 - out), y0 + gh, max(0, x0 - out), x0 + gw
                line = float(integral[yb, xb] - integral[ya, xb] - integral[yb, xa] + integral[ya, xa])
            cost = (sum(_overlap(box, p) for p in pins), line, sum(_overlap(box, o) for o in others),
                    math.hypot(x0 + gw / 2 - ox, y0 + gh / 2 - oy))
            if best_cost is None or cost < best_cost:
                best, best_cost = (x0 + gw / 2, y0 + gh / 2), cost
    return best or (ox, oy)


def grown_hud(graphics, hud: Dict, u: float, target: Tuple[float, float], w: int, h: int) -> Dict:
    """`hud` (a card at its small spot) `u` (0..1) of the way to its spotlight card, resting at `target`."""
    bx, by, tw, th = graphics.cards.popup_card_geometry(hud, w, h)
    small = float(CardSpot.from_popup(hud).card_scale)
    big = big_scale(graphics, h)
    grown = dict(hud, card_scale=small + (big - small) * u, spot_label=True, draw_leader_line=False,
                 beside_box=(0, 0), spot_u=u)
    _, _, gw, gh = graphics.cards.popup_card_geometry(grown, w, h)
    margin, top = int(0.03 * h), int(0.22 * h)
    tx, ty = target
    cx, cy = bx + tw / 2 + (tx - bx - tw / 2) * u, by + th / 2 + (ty - by - th / 2) * u
    x = min(max(cx - gw / 2, margin), w - gw - margin)
    y = max(min(max(cy - gh / 2, top), h - gh - margin), margin)
    CardSpot.stamp(grown, beside_box=(int(x), int(y)))
    return grown
