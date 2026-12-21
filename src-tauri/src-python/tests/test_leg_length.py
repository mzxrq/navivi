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


def test_a_set_length_wakes_the_route_step(tmp_path):
    import json
    from services.vdoprocessing.videopipeline import render_checkpoint as rc

    path = tmp_path / "job_config.json"
    def parts(waypoints):
        path.write_text(json.dumps({"waypoints": waypoints, "settings": {}}), encoding="utf-8")
        return rc._checkpoint_parts(str(path), {}, [], [])
    assert "route.leg_lengths" not in parts([{"lat": 1, "lng": 2}, {"lat": 3, "lng": 4}])  # old projects keep their key
    a = parts([{"lat": 1, "lng": 2, "legSeconds": 6}, {"lat": 3, "lng": 4}])
    b = parts([{"lat": 1, "lng": 2, "legSeconds": 9}, {"lat": 3, "lng": 4}])
    assert a["route.leg_lengths"] != b["route.leg_lengths"]
    assert "route.leg_lengths" in rc.ROUTE_CHECKPOINT_PARTS
