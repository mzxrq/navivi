"""When and where the leg's photo card shows: plain arithmetic, no browser."""

import math
from typing import NamedTuple, Optional, Tuple

from services import tuning

CARD_WIDTH = 360.0
# 108px, not 64: the pin's own name label floats ABOVE the pin (pin_icons.label_offset's own clear_above=64 band) with
# its own ~34px height on top of that -- 64 only cleared the pin itself, so the card's bottom edge sat on the label.
CARD_GAP = 108.0
CARD_EDGE_MARGIN = 20.0
_PIN_HEIGHT = 44.0  # the teardrop pin's: the leader points at its top
_LEADER_STUB = 40.0


class CardTiming(NamedTuple):
    fade_in: float
    small_hold: float
    grow: float
    freeze: float


class CardSpotPlan(NamedTuple):
    left: float
    top: float
    width: float
    height: float
    anchor_x: float  # where the leader leaves the card
    anchor_y: float
    target_y: float  # the top of the pin


def card_timing(
    freeze_seconds_raw, quick: bool = False, small_hold_seconds: Optional[float] = None,
    hold_seconds: Optional[float] = None,
) -> CardTiming:
    """`quick` (the at-arrival photo): a brief pop-in and an immediate grow - a transition, not a beat to sit on.
    `hold_seconds` replaces the stop's own freeze AND the POPUP_MIN_DISPLAY_SECONDS floor: its one caller wants a
    hold shorter than that (tuning.RESIDENTIAL_ARRIVAL_POPUP_HOLD_SECONDS)."""
    fade_in, small_hold = (0.2, 0.0) if quick else (0.3, 0.4)
    if small_hold_seconds is not None:
        small_hold = float(small_hold_seconds)  # arrived early: the small card waits for the voice
    if hold_seconds is not None:
        freeze = float(hold_seconds)
    else:
        freeze = float(freeze_seconds_raw) if freeze_seconds_raw is not None else tuning.POPUP_MIN_DISPLAY_SECONDS
        freeze = min(max(freeze, tuning.POPUP_MIN_DISPLAY_SECONDS), tuning.POPUP_FREEZE_SECONDS_MAX)
    return CardTiming(fade_in, small_hold, tuning.FULLSCREEN_GROW_SECONDS, freeze)


def default_card_spot(marker_px: Tuple[float, float], output_size: Tuple[int, int]) -> CardSpotPlan:
    """Directly above the pin, kept on screen. The card has the FRAME's aspect ratio, not the photo's: with
    object-fit cover, a box changing shape while it grows shows a different crop partway through."""
    out_w, out_h = output_size
    width = CARD_WIDTH
    height = width * (float(out_h) / float(out_w))
    target_y = marker_px[1] - _PIN_HEIGHT
    left = min(max(marker_px[0] - width / 2.0, CARD_EDGE_MARGIN), out_w - width - CARD_EDGE_MARGIN)
    top = min(max(target_y - CARD_GAP - height, CARD_EDGE_MARGIN), out_h - height - CARD_EDGE_MARGIN)
    return CardSpotPlan(left, top, width, height, left + width / 2.0, top + height, target_y)


def leader_end(anchor: Tuple[float, float], target: Tuple[float, float]) -> Tuple[float, float]:
    """A short stub toward the pin, not a line all the way: the pin and its label are drawn on the canvas BELOW this
    overlay, so a full line crossed over both."""
    dx, dy = target[0] - anchor[0], target[1] - anchor[1]
    distance = math.hypot(dx, dy)
    if distance <= 1e-6:
        return anchor
    stub = min(distance, _LEADER_STUB)
    return anchor[0] + dx * (stub / distance), anchor[1] + dy * (stub / distance)
