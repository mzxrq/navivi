"""The leg photo card's timing and placement (no browser)."""

import pytest

from services import tuning
from services.vdoprocessing.pydeckrecorder.leg_card_plan import card_timing, default_card_spot, leader_end

LOW, HIGH = tuning.POPUP_MIN_DISPLAY_SECONDS, tuning.POPUP_FREEZE_SECONDS_MAX


@pytest.mark.parametrize("raw", [None, 0.2, 2.5, 60.0])
def test_a_stops_own_hold_is_clamped_to_the_two_limits(raw):
    # The cap was lowered to 1 s on purpose (f591c7a9), below the 2 s floor: the cap wins, so every stop holds 1 s.
    held = min(max(LOW if raw is None else raw, LOW), HIGH)
    assert card_timing(raw).freeze == pytest.approx(held)


def test_a_given_hold_may_be_shorter_than_the_floor():
    assert card_timing(10.0, hold_seconds=0.5).freeze == 0.5


def test_the_arrival_photo_pops_in_briefly_and_grows_at_once():
    assert card_timing(None, quick=True)[:3] == (0.2, 0.0, tuning.FULLSCREEN_GROW_SECONDS)
    assert card_timing(None)[:3] == (0.3, 0.4, tuning.FULLSCREEN_GROW_SECONDS)
    assert card_timing(None, quick=True, small_hold_seconds=2).small_hold == 2.0  # it waits for the voice


def test_the_card_sits_above_the_pin_with_the_frames_shape():
    spot = default_card_spot((960.0, 540.0), (1920, 1080))
    assert (spot.width, spot.height, spot.target_y) == (360.0, 202.5, 496.0)
    assert (spot.left, spot.top) == (780.0, 496.0 - 108.0 - 202.5)
    assert (spot.anchor_x, spot.anchor_y) == (960.0, spot.top + 202.5)


def test_a_card_near_an_edge_stays_on_screen():
    spot = default_card_spot((5.0, 60.0), (1920, 1080))
    assert (spot.left, spot.top) == (20.0, 20.0)


def test_the_leader_is_a_short_stub_towards_the_pin():
    assert leader_end((100.0, 100.0), (100.0, 300.0)) == (100.0, 140.0)
    assert leader_end((100.0, 100.0), (100.0, 110.0)) == (100.0, 110.0)
    assert leader_end((100.0, 100.0), (100.0, 100.0)) == (100.0, 100.0)
