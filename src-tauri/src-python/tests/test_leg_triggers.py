"""Which frame each card of a leg pops on (no browser)."""

import pandas as pd

from services.vdoprocessing.pydeckrecorder.leg_triggers import plan_triggers

WALK = pd.DataFrame({"lat": [34.0 + i * 0.001 for i in range(10)], "lon": [135.0] * 10})


def _place(i, **extra):
    return {"lat": 34.0 + i * 0.001, "lon": 135.0, "popup_image": "p.jpg", **extra}


def test_two_stop_bys_at_one_spot_get_two_frames():
    a, b = _place(4, connect_to_route=True), _place(4, connect_to_route=True)
    triggers = plan_triggers([a, b], WALK, [], 10)
    assert sorted(triggers.stopby) in ([3, 4], [4, 5]) and len(triggers.stopby) == 2 and not triggers.pip


def test_a_passed_place_never_takes_a_stop_bys_frame():
    triggers = plan_triggers([_place(4, connect_to_route=True), _place(4)], WALK, [], 10)
    assert list(triggers.stopby) == [4] and list(triggers.pip) in ([3], [5])


def test_a_wait_spot_stands_at_its_walk_time_and_voice_views_are_kept_apart():
    view = _place(6, show_seconds=1.0, piece=0)
    waiting = _place(2, show_seconds=2.0, piece=0)
    triggers = plan_triggers([view, waiting], WALK, [(0.5, waiting, 1.5)], 10)
    assert triggers.wait == {5: (waiting, 1.5)} and triggers.timed_views == [view] and not triggers.pip


def test_followers_and_places_without_a_photo_trigger_nothing():
    triggers = plan_triggers([_place(4, connect_to_route=True, pops_after=""), {"lat": 34.0, "lon": 135.0}], WALK, [], 10)
    assert not (triggers.stopby or triggers.pip or triggers.wait or triggers.timed_views)
