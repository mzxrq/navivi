from services.vdoprocessing.videopipeline import leg_sequence as ls

N = ls._Narration


def plan(total, wait=None, cue=1.5, markers=None):
    return N(total, cue, [cue, 4.0], wait, markers or {"a": {"walk_seconds": 3.0, "pops_after": 1}}, [2, 3], {})


def test_no_length_keeps_the_plan():
    p = plan(12.0)
    assert ls._with_leg_length(p, None) is p
    assert ls._with_leg_length(p, "x") is p
    assert ls._with_leg_length(p, 0) is p


def test_a_set_length_is_the_walk_and_the_voice_waits_at_the_stop():
    got = ls._with_leg_length(plan(12.0, wait=2.0), 8)
    assert got.total_time == 8.0
    assert got.arrival_wait_seconds == 6.0  # 12 + 2 of voice, 8 of walking
    assert got.start_cue_seconds is None and got.piece_start_cues == []
    assert got.marker_plans == {"a": {"pops_after": 1}}  # the voice no longer paces the stops on the way


def test_a_longer_walk_than_the_voice_does_not_wait():
    got = ls._with_leg_length(plan(5.0), 20)
    assert (got.total_time, got.arrival_wait_seconds) == (20.0, None)


def test_a_silent_leg_takes_the_set_length():
    silent = N(14.0, None, [], None, {}, [3], {})
    assert ls._with_leg_length(silent, 6.5).total_time == 6.5


def test_the_length_is_clamped():
    assert ls._with_leg_length(plan(5.0), 0.5).total_time == ls.MIN_LEG_SECONDS
    assert ls._with_leg_length(plan(5.0), 9999).total_time == ls.MAX_LEG_SECONDS
