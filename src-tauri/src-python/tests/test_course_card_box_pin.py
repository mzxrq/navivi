"""Pins the course's card box and pin helpers as literals (plan Task 5, Phase 1)."""
from types import SimpleNamespace

from services.vdoprocessing.spatial_renderer.course_timing import (_card_box, _pin_of)


def _size(scale=1.0, *a, **k):
    return int(210 * scale), int(170 * scale)


def test_pin_falls_back_to_x_y():
    assert _pin_of({"x": 3, "y": 4}) == (3.0, 4.0)
    assert _pin_of({"pin_x": 1, "pin_y": 2, "x": 3, "y": 4}) == (1.0, 2.0)


def test_card_box_for_a_carded_stop_and_none_otherwise():
    scene = SimpleNamespace(cards={1})
    graphics = SimpleNamespace(cards=SimpleNamespace(beside_card_footprint=_size))
    assert _card_box(scene, graphics, {"index": 1, "stay_box": (10, 20), "stay_scale": 0.5}) == (10, 20, 115, 105)
    assert _card_box(scene, graphics, {"index": 2, "stay_box": (10, 20), "stay_scale": 0.5}) is None
