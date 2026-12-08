"""The intro, outro and finale as Scenes (docs/ADDON_PLAN.md Phase 3.2)."""

from pathlib import Path

from services.addon_sdk import Scene, SceneContext
from services.vdoprocessing.videopipeline import scenes


def _ctx(tmp_path, **settings):
    return SceneContext(tmp_path, tmp_path / "job_config.json", settings)


def test_the_three_are_scenes():
    for scene in (scenes.IntroScene(), scenes.OutroScene(), scenes.FinaleScene()):
        assert callable(scene.plan) and callable(scene.render)


def test_a_switched_off_scene_makes_nothing_and_is_never_rendered(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("rendered")

    monkeypatch.setattr("services.vdoprocessing.videopipeline.outro_step.render_outro_clip", boom)
    monkeypatch.setattr("services.vdoprocessing.videopipeline.intro_step.render_intro_clip", boom)
    assert scenes.run(scenes.OutroScene(), _ctx(tmp_path, enable_outro=False)) == []
    assert scenes.run(scenes.IntroScene(), _ctx(tmp_path, enable_intro=False)) == []
    assert scenes.run(scenes.FinaleScene(), _ctx(tmp_path, enable_finale=True, enable_outro=False)) == []


def test_an_outro_comes_back_as_a_clip_with_its_length(tmp_path, monkeypatch):
    clip = tmp_path / "99_outro.mp4"
    clip.write_bytes(b"x")
    seen = {}
    monkeypatch.setattr("services.vdoprocessing.videopipeline.outro_step.render_outro_clip",
                        lambda config: seen.setdefault("config", config) and str(clip))
    monkeypatch.setattr("services.vdoprocessing.videopipeline.timeline_step._duration", lambda path: 6.5)
    [made] = scenes.run(scenes.OutroScene(), _ctx(tmp_path))
    assert (made.path, made.duration) == (str(clip), 6.5) and Path(seen["config"]).name == "job_config.json"


def test_a_scene_that_could_not_be_made_gives_no_clip(tmp_path, monkeypatch):
    monkeypatch.setattr("services.vdoprocessing.videopipeline.outro_step.render_outro_clip", lambda config: None)
    assert scenes.first_path(scenes.run(scenes.OutroScene(), _ctx(tmp_path))) is None


def test_the_intro_gets_its_length_and_cues_from_the_note_board(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr("services.vdoprocessing.videopipeline.intro_step.render_intro_clip",
                        lambda config, **kw: seen.update(kw))
    ctx = _ctx(tmp_path)
    ctx.shared.update(seconds=7.0, cue_times={"scene": [1.0]}, attraction_videos=["a.mp4"])
    scenes.run(scenes.IntroScene(), ctx)
    assert seen == {"duration_sec": 7.0, "attraction_videos": ["a.mp4"], "cue_times": {"scene": [1.0]}}


def test_the_overview_and_the_legs_share_one_route_render(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr("services.vdoprocessing.videopipeline.render_step.render_route_video",
                        lambda **kw: calls.append(kw) or ["a/01_overview.mp4", "a/02_waypoint_01_X.mp4", "a/02_waypoint_01_X_cont2.mp4"])
    monkeypatch.setattr("services.vdoprocessing.videopipeline.timeline_step._duration", lambda path: 1.0)
    ctx = _ctx(tmp_path)
    ctx.shared["route"] = {"force": True}
    legs = scenes.run(scenes.LegsScene(), ctx)  # either scene may run first
    overview = scenes.run(scenes.OverviewScene(), ctx)

    assert [c.path for c in overview] == ["a/01_overview.mp4"] and [c.kind for c in overview] == ["overview"]
    assert [c.path for c in legs] == ["a/02_waypoint_01_X.mp4", "a/02_waypoint_01_X_cont2.mp4"]
    assert calls == [{"force": True}]  # rendered once
