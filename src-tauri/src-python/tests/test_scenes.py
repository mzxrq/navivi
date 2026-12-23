"""The intro, outro and finale as Scenes (docs/ADDON_PLAN.md Phase 3.2)."""

from pathlib import Path

from services.addon_sdk import SceneContext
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
                        lambda config, force=False: seen.setdefault("config", config) and str(clip))
    monkeypatch.setattr("services.vdoprocessing.videopipeline.timeline_step._duration", lambda path: 6.5)
    [made] = scenes.run(scenes.OutroScene(), _ctx(tmp_path))
    assert (made.path, made.duration) == (str(clip), 6.5) and Path(seen["config"]).name == "job_config.json"


def test_a_scene_that_could_not_be_made_gives_no_clip(tmp_path, monkeypatch):
    monkeypatch.setattr("services.vdoprocessing.videopipeline.outro_step.render_outro_clip", lambda config, force=False: None)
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


def test_the_attraction_scene_runs_only_when_attraction_videos_are_on_and_passes_the_narration(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr("services.vdoprocessing.videopipeline.attraction_step.render_attraction_videos",
                        lambda config, **kw: seen.update(kw) or ["04_attraction_01_X.mp4"])
    monkeypatch.setattr("services.vdoprocessing.videopipeline.timeline_step._duration", lambda path: 5.0)
    assert scenes.run(scenes.AttractionsScene(), _ctx(tmp_path, enable_attraction_videos=False)) == []
    assert scenes.run(scenes.AttractionsScene(), _ctx(tmp_path, skip_rich_media=True)) == []
    assert seen == {}
    ctx = _ctx(tmp_path)
    ctx.shared["attractions"] = {"audio_durations": [1.0], "audio_paths": ["a.wav"]}
    [clip] = scenes.run(scenes.AttractionsScene(), ctx)
    assert (clip.kind, clip.duration) == ("attraction", 5.0)
    assert seen == {"force": False, "audio_durations": [1.0], "audio_paths": ["a.wav"]}


def test_the_sub_course_scene_leaves_its_timeline_on_the_note_board(tmp_path, monkeypatch):
    monkeypatch.setattr("services.vdoprocessing.videopipeline.sub_course_step.render_sub_course",
                        lambda config, force, attractions, fast: f"{Path(config).name}|{force}|{attractions}|{fast}")
    ctx = _ctx(tmp_path, skip_rich_media=True)
    assert scenes.run(scenes.SubCourseScene(), ctx) == []
    assert ctx.shared["sub_timeline"] == "job_config.json|False|False|True"


def test_every_scene_tags_its_clips_the_way_the_timeline_reads_them_from_the_file_name(tmp_path, monkeypatch):
    """Each clip carries the scene it was made for (the runner sorts and dissolves by this tag)."""
    from services import tuning
    from services.vdoprocessing.videopipeline import timeline_step, scene_list

    steps = "services.vdoprocessing.videopipeline."
    made = {
        scenes.IntroScene: (steps + "intro_step.render_intro_clip", tuning.INTRO_OUTPUT_FILENAME),
        scenes.OutroScene: (steps + "outro_step.render_outro_clip", tuning.OUTRO_OUTPUT_FILENAME),
        scenes.FinaleScene: (steps + "finale_step.render_finale_clip", tuning.FINALE_OUTPUT_FILENAME),
        scenes.AttractionsScene: (steps + "attraction_step.render_attraction_videos", "04_attraction_01_x.mp4"),
    }
    monkeypatch.setattr(timeline_step, "_duration", lambda path: 1.0)
    clips = []
    for scene, (step, name) in made.items():
        monkeypatch.setattr(step, lambda *a, _n=name, **k: [_n] if "attraction" in _n else _n)
        clips += scenes.run(scene(), _ctx(tmp_path))
    monkeypatch.setattr(steps + "render_step.render_route_video", lambda **kw: ["a/01_overview.mp4", "a/02_waypoint_01_X.mp4"])
    ctx = _ctx(tmp_path)
    ctx.shared["route"] = {}
    clips += scenes.run(scenes.OverviewScene(), ctx) + scenes.run(scenes.LegsScene(), ctx)

    assert [clip.scene for clip in clips] == [
        scene_list.INTRO, scene_list.OUTRO, scene_list.FINALE, scene_list.LEGS, scene_list.OVERVIEW, scene_list.LEGS]


def test_the_legs_scene_hands_over_complete_clips_when_it_has_the_narration(tmp_path, monkeypatch):
    monkeypatch.setattr("services.vdoprocessing.videopipeline.timeline_step._duration", lambda path: 10.0 if path else 0.0)
    (tmp_path / "job_config.json").write_text('{"waypoints": [{"id": "a"}, {"id": "b"}]}', encoding="utf-8")
    route = tmp_path / "assets/video/route"
    route.mkdir(parents=True)
    leg, voice = route / "02_waypoint_01_b.mp4", tmp_path / "leg1.wav"
    leg.write_bytes(b"x")
    voice.write_bytes(b"x")
    (route / "02_waypoint_01_pieces.json").write_text(
        '{"pieces": [{"file": "02_waypoint_01_b.mp4", "target_waypoint_id": "b"}]}', encoding="utf-8")
    attraction = tmp_path / "assets/video/attraction/04_attraction_01_x.mp4"
    attraction.parent.mkdir(parents=True)
    attraction.write_bytes(b"x")
    ctx = _ctx(tmp_path)
    ctx.shared["route_paths"] = ["a/01_overview.mp4", str(leg)]  # already rendered
    bare = scenes.run(scenes.LegsScene(), ctx)
    assert [(c.audio_path, c.scene) for c in bare] == [(None, "navivi.legs")]

    ctx.shared["narration"] = {"audio_paths": [str(voice)], "attraction_videos": [str(attraction)]}
    done = scenes.run(scenes.LegsScene(), ctx)
    assert [Path(c.path).name for c in done] == ["02_waypoint_01_b.mp4", "04_attraction_01_x.mp4"]  # the attraction beside its leg
    assert done[0].audio_path == str(voice) and {c.scene for c in done} == {"navivi.legs"}


def test_the_overview_says_its_voice_starts_in_the_intro_only_when_it_does(tmp_path):
    ctx = _ctx(tmp_path)
    assert scenes.OverviewScene().plan(ctx).narration_starts_in_previous is False
    ctx.shared["narration"] = {"overview_voice_start": 3.0, "intro_path": "00_intro.mp4"}
    assert scenes.OverviewScene().plan(ctx).narration_starts_in_previous is True
    ctx.shared["narration"] = {"overview_voice_start": 3.0}  # no intro clip: the voice starts with the overview
    assert scenes.OverviewScene().plan(ctx).narration_starts_in_previous is False

