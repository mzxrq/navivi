"""Typed overview card data round-trips the popup dict (docs/REFACTORING_PLAN.md Phase 1, plan Task 1)."""
import copy

from services.vdoprocessing.overview_model import (
    ABSENT,
    CardSpot,
    CardState,
    LeaderStyle,
    Place,
    PlaceTiming,
)

ALL_KEYS = {
    "data": {"permitNote": "x"}, "index": 3, "order": 2, "label": "Shirahama", "x": 3, "y": 4, "pin_x": 1,
    "pin_y": 2, "stay_box": (10, 20, 60, 50), "stay_scale": 0.5, "beside_box": (1, 2, 3, 4), "card_scale": 0.8,
    "no_card": True, "expected_frame": 100, "cue_frame": 110, "cue_wait_frames": 5, "depart_frame": 130,
    "pop_frame": 120, "course_at": 7.5, "course_dist": 1200.0, "leg_display_seconds": 4.0, "no_pause": True,
    "leader_via": (5, 6), "leader_from": (7, 8), "leader_straight": True, "leader_line_color": (255, 0, 0),
    "leader_line_width": 2, "leader_dashed": False, "border_color": "#fff", "draw_leader_line": True,
    "big": False, "standing": True, "leg_card": 2, "hud_corner": "tr", "stopby_group": "g1", "stopby_host": 4,
}
TYPES = (Place, CardSpot, PlaceTiming, LeaderStyle, CardState)


def _popup():
    return {**copy.deepcopy(ALL_KEYS), "popup_image": "x"}


def test_round_trip_keeps_every_key():
    original = _popup()
    for cls in TYPES:
        target = copy.deepcopy(original)
        cls.from_popup(original).apply(target)
        assert target == original, cls.__name__


def test_to_popup_round_trips_the_keys_it_owns():
    popup = _popup()
    owned = {k: v for k, v in popup.items() if k != "popup_image"}
    merged = {}
    for cls in TYPES:
        merged.update(cls.from_popup(popup).to_popup())
    assert merged == owned


def test_absent_stays_absent():
    for cls in TYPES:
        target = {}
        cls.from_popup({}).apply(target)
        assert target == {}, cls.__name__


def test_default_values_are_written_only_when_source_had_the_key():
    spot = CardSpot.from_popup({"card_scale": 1.0, "no_card": False})
    assert spot.to_popup() == {"card_scale": 1.0, "no_card": False}


def test_defaults():
    assert CardSpot.from_popup({}).card_scale == 1.0
    assert CardSpot.from_popup({}).no_card is False
    assert PlaceTiming.from_popup({}).no_pause is False
    assert CardSpot.from_popup({}).stay_box is ABSENT


def test_pin_falls_back_to_x_y():
    assert Place.from_popup({"x": 3, "y": 4}).pin == (3.0, 4.0)
    assert Place.from_popup({"pin_x": 1, "pin_y": 2, "x": 3, "y": 4}).pin == (1.0, 2.0)


def test_data_is_shared_not_copied():
    popup = {"data": {"permitNote": "x"}}
    place = Place.from_popup(popup)
    assert place.data is popup["data"]
    place.data["permitNote"] = "changed"
    assert popup["data"]["permitNote"] == "changed"


def test_apply_writes_changed_default_value():
    spot = CardSpot.from_popup({"card_scale": 0.8})
    spot.card_scale = 1.0
    target = {"card_scale": 0.8}
    spot.apply(target)
    assert target == {"card_scale": 1.0}


def _footprint(scale):
    return 100 * scale, 60 * scale


def test_fixed_truth_table():
    # The dict code tests truthiness: absent, None, () and big all mean "not fixed", a real stay_box is fixed.
    assert CardSpot.from_popup({"stay_box": (1, 2)}).fixed()
    assert not CardSpot.from_popup({"stay_box": (1, 2)}).fixed(big=True)
    assert not CardSpot.from_popup({}).fixed()
    assert not CardSpot.from_popup({"stay_box": None}).fixed()
    assert not CardSpot.from_popup({"stay_box": ()}).fixed()


def test_fixed_card_uses_stay_values():
    spot = CardSpot.from_popup({"stay_box": (10, 20), "stay_scale": 0.5, "beside_box": (1, 1), "card_scale": 2.0})
    assert spot.layout_box() == (10, 20)
    assert spot.scale() == 0.5


def test_big_card_uses_beside_values():
    spot = CardSpot.from_popup({"stay_box": (10, 20), "stay_scale": 0.5, "beside_box": (1, 1), "card_scale": 2.0})
    assert spot.layout_box(big=True) == (1, 1)
    assert spot.scale(big=True) == 2.0


def test_no_stay_box_uses_beside_with_default_scale():
    spot = CardSpot.from_popup({"beside_box": (7, 8)})
    assert spot.layout_box() == (7, 8)
    assert spot.scale() == 1.0


def test_no_spot_gives_no_box():
    assert CardSpot.from_popup({}).layout_box() is None
    assert CardSpot.from_popup({}).footprint_box(_footprint) is None


def test_footprint_box_matches_course_arithmetic():
    # course.py card_box: (x, y), (cw, ch) = stay_box, footprint(stay_scale) -> x, y, x + cw, y + ch
    spot = CardSpot.from_popup({"stay_box": (10, 20), "stay_scale": 0.5})
    assert spot.footprint_box(_footprint) == (10, 20, 60, 50)


def test_as_beside_copies_stay_values():
    spot = CardSpot.from_popup({"stay_box": (10, 20), "stay_scale": 0.5})
    beside = spot.as_beside()
    assert beside.beside_box == (10, 20)
    assert beside.card_scale == 0.5
    assert spot.beside_box is ABSENT  # the original is untouched


def test_stamp_writes_exactly_the_named_keys_even_at_default():
    target = {"stay_box": (1, 2)}
    CardSpot.stamp(target, card_scale=1.0)
    assert target == {"stay_box": (1, 2), "card_scale": 1.0}
    assert PlaceTiming.from_popup(target).no_pause is False
