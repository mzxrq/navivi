"""Pins the walk's cue timing setters with literal values (plan Task 4). Inputs are plain dicts, no walk needed."""
from services.vdoprocessing.spatial_renderer.overview_plan import (_set_cue_frames, _set_cue_waits)


def test_cue_frames_and_departures_pinned():
    active = [
        {"index": 1, "order": 1, "data": {}},
        {"index": 2, "order": 2, "data": {}},
        {"index": 3, "order": 3, "data": {"is_stopby": True}},  # a stop-by has no numbered cue
    ]
    audio_cues = {"1": 1.0, "go1": 2.5, "2": 4.0, "3": 6.0, "go3": 7.0}
    _set_cue_frames(active, None, audio_cues, 30)
    assert [ap["cue_frame"] for ap in active] == [30, 120, None]
    assert [ap["depart_frame"] for ap in active] == [75, None, None]


def test_cue_waits_and_no_pause_pinned():
    active = [
        {"index": 1, "order": 1, "data": {}},
        {"index": 2, "order": 2, "data": {}},
        {"index": 3, "order": 3, "data": {"pause_at_waypoint": False}},
    ]
    audio_cues = {"1": 1.0, "2": 4.0, "go2": 5.5}
    config = {"overview_cue_wait_seconds": 2.0, "overview_cue_wait_tags": ["2"]}
    _set_cue_waits(active, None, audio_cues, config, 30)
    # wait_frames 60 for a tagged cue; the {go} after cue 2 (1.5 s) overrides it to 45; "Pause at Location" off -> 0
    assert [(ap["cue_wait_frames"], ap["no_pause"]) for ap in active] == [(0, False), (45, False), (0, True)]
