"""Per-piece walk timing for a leg cut at connected stop-bys, and the attraction rules."""

import pandas as pd
import pytest

from services.vdoprocessing.pydeckrecorder.pedestrian import _segment_plan
from services.vdoprocessing.pydeckrecorder.routedata import interpolate_route_data
from services.vdoprocessing.videopipeline.attraction_step import is_unvisited_stopby


def _line(n=11):
    # a straight west-to-east path, 1 point per 0.001 deg
    df = pd.DataFrame({"lon": [135.0 + i * 0.001 for i in range(n)], "lat": [34.0] * n})
    dist = [i * 0.09 for i in range(n)]  # km, evenly spaced
    return df, dist


def _time_at(smooth, lon):
    row = (smooth["lon"] - lon).abs().idxmin()
    return row


def test_each_segment_takes_its_own_time():
    df, dist = _line()
    # stop-by at point 5 reached after 4s, then the last 5 points take 16s.
    smooth = interpolate_route_data(df, 20.0, 200, dist[-1], dist, segment_plan=[(5, 4.0), (10, 16.0)])
    assert len(smooth) == 200
    # frame index / 200 * 20s = time; the stop-by longitude (135.005) is hit at ~4s
    t_stop = _time_at(smooth, 135.005) / 200 * 20.0
    assert t_stop == pytest.approx(4.0, abs=0.3)


def test_no_plan_is_constant_speed():
    df, dist = _line()
    smooth = interpolate_route_data(df, 20.0, 200, dist[-1], dist)
    assert _time_at(smooth, 135.005) / 200 * 20.0 == pytest.approx(10.0, abs=0.3)


def test_segment_plan_from_landmarks():
    df, _ = _line()
    df = df.rename(columns={})
    lm = [{"connect_to_route": True, "popup_image": "x.jpg", "lat": 34.0, "lon": 135.005, "walk_seconds": 4.0}]
    plan = _segment_plan(df, [], lm, 20.0)
    assert plan == [(5, 4.0), (10, 16.0)]


def test_segment_plan_is_none_when_it_cannot_be_planned():
    df, _ = _line()
    assert _segment_plan(df, [], [], 20.0) is None
    no_time = [{"connect_to_route": True, "popup_image": "x.jpg", "lat": 34.0, "lon": 135.005}]
    assert _segment_plan(df, [], no_time, 20.0) is None
    # Planned for the stop the leg pops up at without walking there: it is no piece of its own.
    off_route = [{"popup_image": "x.jpg", "lat": 34.0, "lon": 135.005, "walk_seconds": 4, "pops_after": ""}]
    assert _segment_plan(df, [], off_route, 20.0) is None


def test_a_near_unconnected_stopby_gets_its_own_piece_time():
    # It cuts the leg (the pip beat) and was planned a walk, so the plan must give it its seconds; leaving it out
    # made the leg one speed and its piece's narration outran the walk.
    df, _ = _line()
    near = [{"connect_to_route": False, "popup_image": "x.jpg", "lat": 34.0, "lon": 135.005, "walk_seconds": 4.0}]
    assert _segment_plan(df, [], near, 20.0) == [(5, 4.0), (10, 16.0)]


def test_only_unconnected_stopbys_have_no_attraction_video():
    assert is_unvisited_stopby({"isStopBy": True})
    assert not is_unvisited_stopby({"isStopBy": True, "connectToRoute": True})
    assert not is_unvisited_stopby({"isStopBy": False})
    assert not is_unvisited_stopby({})


def test_a_stopby_with_nothing_to_tell_pops_up_as_a_card_not_fullscreen():
    from services import tuning
    from services.vdoprocessing.pydeckrecorder.leg_followers import _quiet_card
    from services.vdoprocessing.route2vdo import _leg_fingerprint_parts, leg_changed_parts

    assert _quiet_card({"popup_image": "a.jpg"}) == {}  # has narration: the usual fullscreen beat
    assert _quiet_card({"quiet": True}) == {"pip_only": True, "hold_seconds": tuning.POPUP_MIN_DISPLAY_SECONDS}
    assert _quiet_card({"quiet": True, "freeze_seconds": 4.0})["hold_seconds"] == 4.0

    # Emptying that stop-by's narration re-renders the legs passing it, and only those.
    kw = {"landmarks": [{"label": "Rock", "popup_image": "a.jpg"}]}
    quiet_kw = {"landmarks": [{"label": "Rock", "popup_image": "a.jpg", "quiet": True}]}
    before, after = _leg_fingerprint_parts([], "X", kw, "r"), _leg_fingerprint_parts([], "X", quiet_kw, "r")
    assert "quiet_stopby" in leg_changed_parts(after, before)
    assert leg_changed_parts(before, before) == []


def test_changing_the_stopby_reopen_beat_re_renders_only_the_legs_that_have_one():
    from services.vdoprocessing.route2vdo import _leg_fingerprint_parts, leg_changed_parts

    connected = {"label": "Shrine", "popup_image": "a.jpg", "connect_to_route": True}
    with_stopby = _leg_fingerprint_parts([], "X", {"landmarks": [connected]}, "r")
    plain = _leg_fingerprint_parts([], "X", {"landmarks": [{"label": "Rock", "popup_image": "a.jpg"}]}, "r")
    assert "stopby_reopen" in with_stopby and "stopby_reopen" not in plain
    # One with its own attraction video opens the same way (photo, then the hop), so it is part of this beat.
    with_video = _leg_fingerprint_parts([], "X", {"landmarks": [{**connected, "attraction_video": "v.mp4"}]}, "r")
    assert "stopby_reopen" in with_video
    assert leg_changed_parts(with_stopby, with_stopby) == []
