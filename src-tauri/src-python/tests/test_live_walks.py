"""Which walks the video editor can play live, and which videos have an old color."""

import json
import os
import time

import pytest

from services.live_walks import live_walks
from services.projectfiles import live_cache_dir
from services.vdoprocessing.pydeckrecorder import live_plan
from services.vdoprocessing.route2vdo import input_hash

BLUE, RED = [0, 200, 255], [255, 0, 0]
SHAPE = {"fps": 24, "size": [1920, 1080], "frames": 90, "clips": [{"file": "02_waypoint_01_X.mp4", "start": 0}]}


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_CACHE_DIR", str(tmp_path / "cache"))
    folder = tmp_path / "trip"
    (folder / "assets/video/route").mkdir(parents=True)
    save(folder, {"line_color": BLUE})
    for leg in (1, 2):
        video(folder, leg)
        plan(folder, leg)
    return folder


def save(folder, settings, **stop):
    stops = [{"id": "a", "label": "A", "routeMode": "walking"}, {"id": "b", "label": "B", "routeMode": "walking", **stop}, {"id": "c", "label": "C"}]
    (folder / "job_config.json").write_text(json.dumps({"waypoints": stops, "settings": settings}), encoding="utf-8")


def parts(**changed):
    return {"route_inputs": "r", "render_version": "43", "photos": "p", "kw.walker_color": input_hash(BLUE), **changed}


def video(folder, leg, **changed):
    route = folder / "assets/video/route"
    (route / f"02_waypoint_{leg:02d}_X.mp4").write_bytes(b"x" * 2048)
    (route / f"02_waypoint_{leg:02d}_inputs.json").write_text(json.dumps({"parts": parts(**changed)}), encoding="utf-8")


def plan(folder, leg, version=live_plan.VERSION, **changed):
    live = live_cache_dir(folder) / f"{leg:02d}"
    live.mkdir(parents=True, exist_ok=True)
    (live / "plan.json").write_text("{}", encoding="utf-8")
    inputs = {k: v for k, v in parts(**changed).items() if k != live_plan.COLOR_PART}
    (live / "inputs.json").write_text(json.dumps({"version": version, "inputs": inputs, "shape": SHAPE}), encoding="utf-8")
    return live


def walks(folder):
    return {w["leg"]: w for w in live_walks(str(folder / "job_config.json"))}


def test_a_current_walk(project):
    made = live_cache_dir(project) / "01" / "plan.json"
    assert walks(project)[1] == {
        "leg": 1, "color": BLUE, "recorded": True, "plan": {"path": str(made), "made": int(made.stat().st_mtime * 1000), **SHAPE}}


def test_a_walk_with_its_boxes_in_the_picture_is_left_alone(project):
    """Recording it alone would take the boxes out of its video: only "Make cards editable" does that whole."""
    themed = {"line_color": RED, "hud": {"theme": "light"}}
    save(project, themed)
    assert walks(project) == {}
    (project / "assets/video/route/02_waypoint_01_X.cards.json").write_text("{}", encoding="utf-8")
    assert list(walks(project)) == [1]
    save(project, {"line_color": RED})  # and the other way round: its boxes lie on the timeline, a new video would have them too
    assert list(walks(project)) == [2]


def test_a_new_color_keeps_the_plan(project):
    save(project, {"line_color": BLUE}, lineColor=RED)
    found = walks(project)
    assert (found[1]["recorded"], found[2]["recorded"]) == (True, False)
    assert found[2]["color"] == RED and found[2]["plan"]


@pytest.mark.parametrize("changed", [{"route_inputs": "moved"}, {"kw.target_duration_seconds": "longer"}, {"photos": "other"}])
def test_a_walk_made_again_does_not_play_its_old_plan(project, changed):
    plan(project, 1, **{"kw.target_duration_seconds": "short"})
    video(project, 1, **{"kw.target_duration_seconds": "short", **changed})
    assert walks(project)[1]["plan"] is None and walks(project)[1]["recorded"]


def test_a_plan_of_another_version_or_a_broken_one_is_none(project):
    plan(project, 1, version=live_plan.VERSION + 1)
    (live_cache_dir(project) / "02" / "inputs.json").write_text("{half", encoding="utf-8")
    assert [w["plan"] for w in walks(project).values()] == [None, None]


def test_only_walks_with_a_video(project):
    (project / "assets/video/route/02_waypoint_01_X.mp4").unlink()
    assert set(walks(project)) == {2}


def test_a_walk_recorded_before_colors_were_noted_is_recorded(project):
    old = parts()
    del old["kw.walker_color"]
    (project / "assets/video/route/02_waypoint_01_inputs.json").write_text(json.dumps({"parts": old}), encoding="utf-8")
    save(project, {"line_color": RED})
    assert walks(project)[1]["recorded"]


def test_plans_nobody_opens_are_removed(project, tmp_path):
    long_ago = time.time() - 31 * 86400
    old, recent = (live_cache_dir(tmp_path / name) for name in ("old", "recent"))
    for folder in (old, recent):
        (folder / "01").mkdir(parents=True)
    for folder in (old, live_cache_dir(project)):
        os.utime(folder, (long_ago, long_ago))
    assert walks(project)[1]["plan"]  # the open project's stay, however old
    assert not old.exists() and recent.exists()
    assert live_cache_dir(project).stat().st_mtime > long_ago + 86400  # opened today


def test_a_drafted_walk_plays_before_it_has_a_video(project):
    (project / "assets/video/route/02_waypoint_01_X.mp4").unlink()
    (plan(project, 1) / "draft.json").write_text('{"key": "k"}', encoding="utf-8")
    found = walks(project)[1]
    assert (found["recorded"], found["color"]) == (False, BLUE)
    assert found["plan"]["frames"] == 90


def test_a_drafted_walk_plays_instead_of_its_old_video(project):
    folder = plan(project, 1, **{"kw.target_duration_seconds": "new"})
    assert walks(project)[1]["plan"] is None
    (folder / "draft.json").write_text('{"key": "k"}', encoding="utf-8")
    assert walks(project)[1]["plan"] and not walks(project)[1]["recorded"]
