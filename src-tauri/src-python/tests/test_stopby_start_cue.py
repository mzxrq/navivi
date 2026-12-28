from services.vdoprocessing.pydeckrecorder.leg_voice import _piece_lead
from services.vdoprocessing.pydeckrecorder.pedestrian import _paced_plan
from services.vdoprocessing.videopipeline.leg_sequence import _plan_pieces
from services.vdoprocessing.videopipeline.narration_step import CueStore

KM = [i / 100 for i in range(101)]


def test_a_connected_stopby_piece_keeps_its_own_start_cue(tmp_path):
    store = CueStore(tmp_path)
    for key in ("a", "b", "c"):
        store.set_cue_times(key, {"start": 2.0})
    waypoints = [{"id": "s"}, {"id": "a"}, {"id": "b"}, {"id": "c"}]
    plans, _, _ = _plan_pieces(store, waypoints, 0, [1, 2, 3], [0, 10.0, 10.0, 10.0], [5.0] * 3, True, 3.0, at_start={2})
    assert plans[1][1] == 2.0  # the leg's first piece, as before
    assert plans[2][1] is None  # pops up without walking: nothing to start
    assert plans[3][1] == 2.0  # the piece after the stop-by now waits for its {start}


def test_piece_lead_takes_one_value_per_piece_or_the_first_only():
    assert _piece_lead([1.0, None, 3.0], 2) == 3.0 and _piece_lead([1.0, None], 1) == 0.0 and _piece_lead([1.0], 5) == 0.0
    assert _piece_lead(4.0, 0) == 4.0 and _piece_lead(4.0, 1) == 0.0 and _piece_lead(None, 0) == 0.0


def test_a_later_pieces_pace_cues_count_from_its_start():
    plan, _, _ = _paced_plan(KM, [(50, 5.0), (100, 10.0)], [(1, "slow", 5.0, 9.0)], start_cue_seconds=[None, 3.0])
    assert plan[1][1] == 2.0 and plan[1][3] == 1  # slow from voice 5 s = 2 s after the piece's {start} at 3 s
    assert plan[-1][0] == 100 and abs(sum(e[1] for e in plan) - 15.0) < 1e-9


def test_a_slow_over_the_whole_walk_uses_the_early_wait_walking(tmp_path):
    from services.vdoprocessing.videopipeline.narration_step import leg_walk_plan

    store = CueStore(tmp_path)
    store.set_cue_times("a", {"start": 2.0, "slow1": 2.0, "slowend1": 20.0})
    assert leg_walk_plan(store, {"id": "a"}, 1, 20.0, natural_seconds=10.0) == (18.0, 2.0, 0.0)
    store.set_cue_times("a", {"start": 2.0, "slow1": 8.0, "slowend1": 12.0})  # only part slow: arrives 3 s early as before
    assert leg_walk_plan(store, {"id": "a"}, 1, 20.0, natural_seconds=10.0) == (15.0, 2.0, 3.0)


def test_the_walker_leaves_a_photo_only_stopby_at_once_and_reaches_one_early_enough_for_its_photo(tmp_path):
    from services import tuning

    store = CueStore(tmp_path)
    store.set_cue_times("b", {"start": 2.0})
    photo = {"popup_image": "a.jpg", "attractionNarration": ""}
    waypoints = [{"id": "s"}, {"id": "a", **photo}, {"id": "b"}]
    plans, _, _ = _plan_pieces(store, waypoints, 0, [1, 2], [0, 10.0, 10.0], [5.0] * 2, True, 3.0, at_start=set())
    assert plans[1][0] + tuning.STOPBY_PHOTO_SECONDS == 10.0  # the photo is over when the voice is
    assert plans[2][1] is None and plans[2][0] == 7.0  # no {start} wait: the 2 s are walked (arrives 3 s early as before)
