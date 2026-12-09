"""Five made-up projects through today's `build_timeline`, the whole timeline.json kept in tests/golden/.

This is the guard for the clip runner (docs/superpowers/plans/2026-12-09-clip-runner.md, slice 0): the runner must give
the same file, key order included. Media are one-byte stand-ins; clip lengths come from `LENGTHS` (default 10 s) and the
timing / label / endview sidecars are real files beside the clips. Never rewrite a golden to make a runner pass.
"""

import json
from pathlib import Path

import pytest

from services import tuning
from services.vdoprocessing import cliptiming
from services.vdoprocessing.videopipeline import runner, scene_list, timeline_step
from services.vdoprocessing.videopipeline.timeline_step import build_timeline, legs_clips, scene_clips
from tests.golden import check_text
from tests.test_golden_planners import _dump, _portable

LENGTHS = {"98_finale.mp4": 8.0, "99_outro.mp4": 12.0, "00_intro.mp4": 6.0, "01_overview.mp4": 20.0}
SRT = "1\n00:00:00,500 --> 00:00:02,000\n{}\n\n2\n00:00:03,000 --> 00:00:04,500\n{}\n"


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setattr(timeline_step, "_duration", lambda p: LENGTHS.get(Path(p).name, 10.0) if p else 0.0)

    class Project:
        root = tmp_path

        def config(self, waypoints, **extra):
            (tmp_path / "job_config.json").write_text(json.dumps({"waypoints": waypoints, **extra}), encoding="utf-8")

        def file(self, rel, text="x"):
            path = tmp_path / "assets" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            return str(path)

        def srt(self, rel, first, second):
            return self.file(rel, SRT.format(first, second))

        def sidecar(self, clip, data, name="timing"):
            path = Path(cliptiming.timing_sidecar_path(clip)) if name == "timing" else Path(clip).with_suffix(f".{name}.json")
            path.write_text(json.dumps(data), encoding="utf-8")

        def pieces(self, leg, files):
            route = tmp_path / "assets/video/route"
            (route / f"02_waypoint_{leg:02d}_pieces.json").write_text(json.dumps({"pieces": [
                {"file": f, "target_waypoint_id": t} for f, t in files]}), encoding="utf-8")

        def build(self, name, video_paths, attractions=(), extra_final=(), **kwargs):
            final = [*video_paths, *attractions, *extra_final]
            path = build_timeline(video_paths=list(video_paths), attraction_videos=list(attractions), final_videos=final,
                                  project_dir=str(tmp_path), **kwargs)
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            text = _dump(_portable(data, tmp_path.as_posix()))
            assert ":\\" not in text and "Temp" not in text
            check_text(f"timeline_{name}.json", text)
            self.scenes_agree(data, video_paths, attractions, extra_final, kwargs)
            return data

        def scenes_agree(self, data, video_paths, attractions, extra_final, kwargs):
            """Each scene's own clips are the timeline's tracks of that scene (clip runner, slices 2 and 3)."""
            by_name = {Path(t["file_path"]).name: t for t in data["video_tracks"]}
            single = {tuning.INTRO_OUTPUT_FILENAME: scene_list.INTRO, timeline_step._OVERVIEW_FILENAME: scene_list.OVERVIEW,
                      tuning.FINALE_OUTPUT_FILENAME: scene_list.FINALE, tuning.OUTRO_OUTPUT_FILENAME: scene_list.OUTRO}
            narration = {k: v for k, v in kwargs.items() if k in (
                "audio_paths", "subtitle_paths", "attraction_audio_paths", "attraction_subtitle_paths",
                "leg_narration_splits", "place_label_look", "photo_credit_look", "overview_audio_path",
                "overview_subtitle_path", "overview_audio_offset", "overview_voice_start", "intro_audio_path",
                "intro_subtitle_path", "intro_text", "outro_text")}
            narration.update(attraction_videos=list(attractions), dissolve_seconds=kwargs.get("attraction_fade_seconds", 0.0))
            made, clips = {}, {}
            for path in [*video_paths, *extra_final]:
                if Path(path).name == tuning.INTRO_OUTPUT_FILENAME:
                    narration["intro_path"] = path
            for path in [*video_paths, *extra_final]:
                if Path(path).name in single:
                    [clip] = scene_clips(single[Path(path).name], str(tmp_path), path, narration)
                    made[Path(path).name] = [timeline_step._track(0, clip)]
                    clips[single[Path(path).name]] = [clip]
                    assert clip.scene == single[Path(path).name]
            legs = legs_clips(str(tmp_path), [p for p in video_paths if Path(p).name not in single], narration)
            assert all(c.scene == scene_list.LEGS for c in legs)
            made["legs"] = [timeline_step._track(0, c) for c in legs]
            clips[scene_list.LEGS] = legs
            order = tuple(kwargs.get("scene_order") or (scene_list.INTRO, scene_list.OVERVIEW, scene_list.LEGS, scene_list.FINALE, scene_list.OUTRO))
            assembled = json.loads(Path(runner.build(clips, order, str(tmp_path), str(tmp_path / "assembled.json"))).read_text(encoding="utf-8"))
            # The runner's timeline is the old one: same tracks, dissolves and captions (the scene tags aside, the old call did not always set them).
            strip = lambda d: {**d, "video_tracks": [{k: v for k, v in t.items() if k != "scene"} for t in d["video_tracks"]]}  # noqa: E731
            assert strip(assembled) == strip(data)

            first = data["video_tracks"][0]["clip_name"]

            def plain(tracks):  # the order, the scene tag and every dissolve into the next scene are the runner's
                out = [{k: v for k, v in t.items() if k not in ("order", "scene", "fade_into_next_seconds")} for t in tracks]
                if first == "99_outro":  # an outro with nothing before it: the runner clears its box's fade_in (`scene_clips`)
                    for t in out:
                        for item in t.get("texts", []):
                            if isinstance(item.get("box"), dict):
                                item["box"] = {k: v for k, v in item["box"].items() if k != "fade_in"}
                return out

            expected_legs = [t for n, t in by_name.items() if n not in single]
            expected = {n: [by_name[n]] for n in made if n != "legs"}
            expected["legs"] = expected_legs
            assert made["legs"] and {n: plain(t) for n, t in made.items()} == {n: plain(t) for n, t in expected.items()}

    return Project()


def test_plain_project_with_narrated_legs(project):
    project.config([{"id": "a", "label": "起点"}, {"id": "b", "label": "神社"}, {"id": "c", "label": "終点"}])
    overview = project.file("video/route/01_overview.mp4")
    legs = [project.file("video/route/02_waypoint_01_b.mp4"), project.file("video/route/02_waypoint_02_c.mp4")]
    project.pieces(1, [("02_waypoint_01_b.mp4", "b")])
    project.pieces(2, [("02_waypoint_02_c.mp4", "c")])
    project.sidecar(legs[0], {"audio_offset_seconds": 1.5})
    voices = [project.file("audio/leg1.wav"), project.file("audio/leg2.wav")]
    subtitles = [project.srt("subtitles/leg1.srt", "神社へ向かいます。", "もうすぐです。"), None]
    project.srt("subtitles/leg2.srt", "終点です。", "お疲れさまでした。")  # found beside the audio by its name
    data = project.build(
        "plain", [overview, *legs], audio_paths=voices, subtitle_paths=subtitles,
        overview_audio_path=project.file("audio/00_overview_narration.wav"),
        overview_subtitle_path=project.srt("subtitles/00_overview_narration.srt", "ようこそ。", "出発します。"),
        overview_audio_offset=0.5, attraction_fade_seconds=0.8)
    assert [t["clip_name"] for t in data["video_tracks"]] == ["01_overview", "02_waypoint_01_b", "02_waypoint_02_c"]


def test_a_leg_cut_into_pieces_with_each_pieces_own_narration(project):
    project.config([{"id": i} for i in "abcde"])
    route = "video/route/"
    names = [("02_waypoint_01_e.mp4", "b"), ("02_waypoint_01_e_cont2_padded.mp4", "d"), ("02_waypoint_01_e_cont3.mp4", "e")]
    videos = [project.file(route + f) for f, _ in names]
    project.pieces(1, [("02_waypoint_01_e.mp4", "b"), ("02_waypoint_01_e_cont2.mp4", "d"), ("02_waypoint_01_e_cont3.mp4", "e")])
    project.sidecar(videos[1], {"audio_offset_seconds": 0.75})  # the padded copy finds the original's sidecar
    audio = {t: project.file(f"audio/piece_{t}.wav") for t in "bde"}
    splits = {
        "02_waypoint_01_e": (audio["b"], project.srt("subtitles/piece_b.srt", "Bへ。", "着きました。")),
        "02_waypoint_01_e_cont2_padded": (audio["d"], project.srt("subtitles/piece_d.srt", "Dへ。", "もう少し。")),
        "02_waypoint_01_e_cont3": (audio["e"], None),
    }
    LENGTHS["02_waypoint_01_e_cont2_padded.mp4"] = 14.0
    try:
        attractions = [project.file(f"video/attraction/04_attraction_{i:02d}_x.mp4") for i in range(1, 5)]
        project.build(
            "pieces", videos, attractions, leg_narration_splits=splits, attraction_fade_seconds=0.8,
            attraction_audio_paths=[None, audio["b"], None, audio["d"], None],
            attraction_subtitle_paths=[None, project.srt("subtitles/attr_b.srt", "ここは神社。", "見てください。"), None, None, None])
    finally:
        LENGTHS.pop("02_waypoint_01_e_cont2_padded.mp4")


def test_attractions_with_credits_labels_a_skipped_stopby_and_a_dissolve_at_a_return_stop(project):
    project.config([
        {"id": "a", "label": "起点"},
        {"id": "b", "label": "分岐"},  # no attraction: the leg into it runs straight into the next leg
        {"id": "c", "label": "休憩", "isStopBy": True},  # not connected: its attraction clip is left out
        {"id": "d", "label": "寺", "popup_image": ["d1.jpg", "d2.jpg"],
         "imageCredits": {"d1.jpg": {"text": "Photo: A", "corner": "left"}, "d2.jpg": {"text": "Photo: B"}}},
        {"id": "e", "label": "終点"},
    ])
    route = "video/route/"
    targets = (("b", 1), ("d", 2), ("e", 3))
    legs = [project.file(route + f"02_waypoint_0{n}_{t}.mp4") for t, n in targets]
    for t, n in targets:
        project.pieces(n, [(f"02_waypoint_0{n}_{t}.mp4", t)])
    project.file(route + "02_waypoint_01_endview.json")  # leg 1 and 2 share their camera at b: a dissolve joins them
    project.sidecar(legs[1], {"audio_offset_seconds": 0.0})
    voice = project.file("audio/attr_d.wav")
    project.file("audio/attr_d.wav.photos.json", json.dumps({"cuts": [4.0]}))
    attractions = [project.file(f"video/attraction/04_attraction_{i:02d}_x.mp4") for i in (2, 3, 4)]
    project.sidecar(attractions[1], {"text": "寺の門", "burned": False}, name="label")
    project.file("video/attraction/04_attraction_04_x.orig.wav")  # the stop's own footage keeps its sound
    data = project.build(
        "attractions", legs, attractions, attraction_fade_seconds=0.8,
        attraction_audio_paths=[None, None, None, voice, None],
        attraction_subtitle_paths=[None, None, None, project.srt("subtitles/attr_d.srt", "立派な門です。", "奥へ進みます。"), None],
        place_label_look={"corner": "left"}, photo_credit_look={"size": 30})
    names = [t["clip_name"] for t in data["video_tracks"]]
    assert "04_attraction_02_x" not in names and data["video_tracks"][0]["fade_into_next_seconds"] == 0.8


def test_intro_voice_over_intro_finale_and_outro(project):
    project.config([{"id": "a", "label": "起点"}, {"id": "b", "label": "終点"}])
    route = "video/route/"
    intro = project.file("video/" + tuning.INTRO_OUTPUT_FILENAME)
    overview = project.file(route + "01_overview.mp4")
    leg = project.file(route + "02_waypoint_01_b.mp4")
    project.pieces(1, [("02_waypoint_01_b.mp4", "b")])
    finale = project.file("video/" + tuning.FINALE_OUTPUT_FILENAME)
    outro = project.file("video/" + tuning.OUTRO_OUTPUT_FILENAME)
    project.sidecar(finale, {"audio_offset_seconds": 0.0})  # a finale made with its narration has a timing sidecar
    project.file("audio/98_finale_narration.wav")
    project.srt("subtitles/98_finale_narration.srt", "全体を見渡します。", "さようなら。")
    project.build(
        "ending", [intro, overview, leg], [], [finale, outro], attraction_fade_seconds=0.8,
        audio_paths=[project.file("audio/leg1.wav")],
        subtitle_paths=[project.srt("subtitles/leg1.srt", "着きました。", "ここが終点。")],
        overview_audio_path=project.file("audio/00_overview_narration.wav"),
        overview_subtitle_path=project.srt("subtitles/00_overview_narration.srt", "これから出発します。", "地図をご覧ください。"),
        overview_audio_offset=0.5, overview_voice_start=3.0,  # the overview voice starts 3 s into the intro
        intro_audio_path=project.file("audio/00_intro.wav"),
        intro_subtitle_path=project.srt("subtitles/00_intro.srt", "ようこそ。", "旅の始まりです。"),
        intro_text=[{"title": {"text": "白浜さんぽ"}, "subtitle": {"text": "和歌山県"}, "end": 5.0}],
        outro_text={"title": {"text": "ご視聴ありがとう"}, "subtitle": {"text": "また会いましょう"}, "box": {"height": 190}, "trim_end": 3.0})


def test_a_project_scene_list_reorders_the_video(project):
    project.config([{"id": "a"}, {"id": "b"}])
    route = "video/route/"
    intro = project.file("video/" + tuning.INTRO_OUTPUT_FILENAME)
    overview = project.file(route + "01_overview.mp4")
    leg = project.file(route + "02_waypoint_01_b.mp4")
    project.pieces(1, [("02_waypoint_01_b.mp4", "b")])
    finale = project.file("video/" + tuning.FINALE_OUTPUT_FILENAME)
    outro = project.file("video/" + tuning.OUTRO_OUTPUT_FILENAME)
    attraction = project.file("video/attraction/04_attraction_01_x.mp4")
    order = [scene_list.INTRO, scene_list.OVERVIEW, scene_list.LEGS, scene_list.OUTRO, scene_list.FINALE]  # finale after outro
    data = project.build(
        "reordered", [intro, overview, leg], [attraction], [finale, outro], attraction_fade_seconds=0.8,
        scene_order=order, scene_tag=True,
        outro_text={"title": {"text": "おわり"}, "subtitle": {"text": ""}, "trim_end": 2.0})
    assert [t["scene"] for t in data["video_tracks"]] == [
        "navivi.intro", "navivi.overview", "navivi.legs", "navivi.legs", "navivi.outro", "navivi.finale"]


def test_an_outro_listed_first_has_no_clip_to_fade_in_from(project):
    project.config([{"id": "a"}, {"id": "b"}])
    overview = project.file("video/route/01_overview.mp4")
    leg = project.file("video/route/02_waypoint_01_b.mp4")
    project.pieces(1, [("02_waypoint_01_b.mp4", "b")])
    outro = project.file("video/" + tuning.OUTRO_OUTPUT_FILENAME)
    data = project.build(
        "outro_first", [overview, leg], [], [outro], attraction_fade_seconds=0.8,
        scene_order=[scene_list.OUTRO, scene_list.OVERVIEW, scene_list.LEGS], scene_tag=True,
        outro_text={"title": {"text": "はじめに"}, "subtitle": {"text": ""}, "box": {"height": 190}, "trim_end": 2.0})
    assert data["video_tracks"][0]["clip_name"] == "99_outro"
    assert "fade_in" not in data["video_tracks"][0]["texts"][0]["box"]

