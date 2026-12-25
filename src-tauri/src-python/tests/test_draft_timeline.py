"""The whole video as a list before its media exist: names, order and lengths as a render gives them."""

import json
from pathlib import Path

import pytest

from services import draft_timeline
from services.draft_timeline import draft
from services.projectfiles import live_cache_dir
from services.render_pieces import pieces
from tests import test_render_pieces
from tests.test_render_pieces import _file, render, save

project = test_render_pieces.project  # its fixture


@pytest.fixture(autouse=True)
def cache(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("NAVIVI_CACHE_DIR", str(tmp_path_factory.mktemp("cache")))


def made(project):
    save(project)
    return draft(str(project.path))


def names(parts):
    return [Path(p["file_path"]).name for p in parts]


def jobs(drafted, *states):
    return [j["id"] for j in drafted["jobs"] if j["state"] in states]


def plan(project, number, frames=240, key=None, clips=None):
    """The folder `make walk:N` leaves."""
    folder = live_cache_dir(project.dir) / f"{number:02d}"
    folder.mkdir(parents=True, exist_ok=True)
    course = draft_timeline.read_course(project.path)
    (folder / "plan.json").write_text("{}", encoding="utf-8")
    label = project.config["waypoints"][number]["label"]
    clips = clips or [{"file": f"02_waypoint_{number:02d}_{label}.mp4", "start": 0}]
    (folder / "inputs.json").write_text(json.dumps(
        {"version": 1, "inputs": {}, "shape": {"fps": 24, "size": [1920, 1080], "frames": frames, "clips": clips}}), encoding="utf-8")
    (folder / "draft.json").write_text(json.dumps(
        {"key": key or draft_timeline.walk_key(course, number - 1, number)}), encoding="utf-8")
    return folder


def test_a_new_project_lists_every_part_in_play_order(project):
    drafted = made(project)
    assert names(drafted["parts"]) == [
        "00_intro.mp4", "01_overview.mp4",
        "04_attraction_00_Start.mp4", "02_waypoint_01_Shrine.mp4", "04_attraction_01_Shrine.mp4",
        "02_waypoint_02_Beach.mp4", "04_attraction_02_Beach.mp4", "02_waypoint_03_End.mp4", "04_attraction_03_End.mp4",
        "98_finale.mp4", "99_outro.mp4"]
    assert {p["state"] for p in drafted["parts"]} == {"estimated"}
    assert not (project.dir / "timeline.json").exists()


def test_lengths_are_the_estimates(project):
    drafted = made(project)
    estimate = {p.name: p.units for p in pieces(str(project.path))}
    length = dict(zip(names(drafted["parts"]), (p["duration"] for p in drafted["parts"])))
    assert length["04_attraction_01_Shrine.mp4"] == pytest.approx(estimate["04_attraction_01_Shrine.mp4"], abs=0.6)
    assert length["02_waypoint_01_Shrine.mp4"] == pytest.approx(estimate["1"], abs=0.6)
    assert length["01_overview.mp4"] == pytest.approx(estimate["overview"], abs=1.5)


def test_the_scripts_sentences_are_the_subtitles(project):
    project.config["waypoints"][1]["attractionNarration"] = "This is the shrine. It is very old. Please bow twice."
    part = next(p for p in made(project)["parts"] if p["file_path"].endswith("04_attraction_01_Shrine.mp4"))
    said = " ".join(c["text"].replace("\n", " ") for c in part["subtitles"])
    assert said.startswith("This is the shrine") and said.rstrip(".").endswith("bow twice")
    times = [t for c in part["subtitles"] for t in (c["start"], c["end"])]
    assert times == sorted(times) and times[-1] <= part["duration"]


def test_a_clip_has_its_place_name_before_it_is_made(project):
    # A picture swapped by then is never followed by the generated clip, which would have brought the name.
    part = next(p for p in made(project)["parts"] if "04_attraction_01" in p["file_path"])
    assert [(t["kind"], t["title"]["text"], t["end"]) for t in part["texts"]] == [("place", "Shrine", part["duration"])]


def test_a_missing_voice_is_not_named_as_a_file(project):
    part = next(p for p in made(project)["parts"] if "04_attraction_01" in p["file_path"])
    assert part["audio_path"] is None and part["voice"] == "estimated"


def test_a_walk_carries_the_voice_of_the_stop_it_goes_to(project):
    save(project)
    voice = _file(project.dir / "assets/audio/02_waypoint_02_Shrine.wav")
    parts = {Path(p["file_path"]).name: p for p in draft(str(project.path))["parts"]}
    assert parts["02_waypoint_01_Shrine.mp4"]["audio_path"] == str(voice.resolve())
    assert "voice" not in parts["02_waypoint_01_Shrine.mp4"]
    assert parts["02_waypoint_02_Beach.mp4"]["audio_path"] is None


def test_what_is_switched_off_is_not_listed(project):
    project.config["settings"].update(enable_outro=False, enable_attraction_videos=False)
    project.config["enable_intro"] = False
    project.config["settings"]["enable_intro"] = False
    assert names(made(project)["parts"]) == [
        "01_overview.mp4", "02_waypoint_01_Shrine.mp4", "02_waypoint_02_Beach.mp4", "02_waypoint_03_End.mp4"]


def test_a_finished_render_is_ready(project):
    render(project)
    drafted = made(project)
    assert {p["state"] for p in drafted["parts"]} == {"ready"}
    assert jobs(drafted, "missing") == []


def test_the_jobs_come_in_making_order(project):
    todo = jobs(made(project), "missing")
    assert todo[0] == "walk:1"  # something plays soon
    kinds = [j.split(":")[0] for j in todo[1:]]
    assert kinds == sorted(kinds, key=["voice", "walk", "clip", "intro", "overview", "record", "ending", "outro"].index)
    assert todo[1] == "voice:overview" and "voice:leg:1" in todo and "voice:stop:3" in todo
    assert {"clip:0", "clip:3", "walk:2", "walk:3"} <= set(todo)
    plan(project, 1)
    todo = jobs(made(project), "missing")
    assert todo[0].startswith("voice") and "walk:2" in todo  # the others wait for their voices


def test_a_walk_with_a_plan_has_its_real_length_and_no_video(project):
    save(project)
    folder = plan(project, 1, frames=480)
    (folder / "02_waypoint_01_Shrine.timing.json").write_text('{"audio_offset_seconds": 1.5}', encoding="utf-8")
    part = next(p for p in draft(str(project.path))["parts"] if "02_waypoint_01" in p["file_path"])
    assert part["state"] == "live" and part["duration"] == pytest.approx(20.0)
    assert part["audio_offset"] == 1.5
    assert Path(part["file_path"]).parent == (project.dir / "assets/video/route").resolve()


def test_a_walk_cut_by_a_stopby_has_its_pieces(project):
    save(project)
    plan(project, 1, frames=480, clips=[{"file": "02_waypoint_01_Shrine.mp4", "start": 0},
                                        {"file": "02_waypoint_01_Shrine_cont2.mp4", "start": 120}])
    parts = [p for p in draft(str(project.path))["parts"] if "02_waypoint_01" in p["file_path"]]
    assert [p["duration"] for p in parts] == [pytest.approx(5.0), pytest.approx(15.0)]


@pytest.mark.parametrize("change, stale", [
    (lambda c: c["waypoints"][1].update(arrivingNarration="We walk a much longer way to the Shrine."), True),
    (lambda c: c["waypoints"][1].update(lat=33.7), True),
    (lambda c: c["waypoints"][0].update(legSeconds=20), True),
    (lambda c: c["waypoints"][0].update(lineColor=[255, 0, 0]), False),
    (lambda c: c["waypoints"][3].update(arrivingNarration="Somewhere else entirely, far away from here."), False),
])
def test_when_a_plan_is_out_of_date(project, change, stale):
    save(project)
    plan(project, 1)
    assert "walk:1" in jobs(draft(str(project.path)), "ready")
    change(project.config)
    assert ("walk:1" in jobs(made(project), "stale")) is stale


def test_a_new_script_makes_the_voice_and_its_walk_again(project):
    render(project)
    project.config["waypoints"][1]["arrivingNarration"] = "A new text for the way to the Shrine."
    todo = jobs(made(project), "stale")
    assert "voice:leg:1" in todo and "walk:1" in todo and "walk:2" not in todo


@pytest.mark.parametrize("name", ["pronunciation_dictionary", "global_pronunciation_dictionary"])
def test_a_new_reading_makes_only_the_voices_that_say_the_word_again(project, name):
    render(project)
    project.config["settings"][name] = [{"word": "Beach", "reading": "Bi-chi"}]
    assert {j for j in jobs(made(project), "stale", "missing") if j.startswith("voice")} == {"voice:leg:2", "voice:stop:2"}


def test_a_new_color_is_no_job(project):
    """The editor draws the new color itself, and the export records it."""
    render(project)
    project.config["waypoints"][0]["lineColor"] = [255, 0, 0]
    assert [j for j in jobs(made(project), "stale", "missing") if j.startswith(("walk", "record"))] == []


def test_a_plan_ahead_of_an_old_video_is_what_plays(project):
    render(project)
    plan(project, 1, frames=720)
    part = next(p for p in draft(str(project.path))["parts"] if "02_waypoint_01" in p["file_path"])
    assert part["state"] == "live" and part["duration"] == pytest.approx(30.0)


def test_a_flight_is_recorded(project):
    project.config["waypoints"][0]["routeMode"] = "airplane"
    todo = jobs(made(project), "missing")
    assert "record:1" in todo and "walk:1" not in todo


def test_the_last_walk_is_recorded_only_for_an_ending_that_opens_on_it(project):
    assert "record:3" not in jobs(made(project), "missing")
    project.config["waypoints"][3]["attractionNarration"] = ""
    todo = jobs(made(project), "missing")
    assert todo.index("record:3") < todo.index("ending")
    project.config["settings"]["finale_shrink_without_voice"] = True
    assert "record:3" not in jobs(made(project), "missing")


def test_a_page_layout_project_has_no_draft(project, monkeypatch):
    monkeypatch.setattr(draft_timeline, "has_page_layout", lambda config: True)
    reply = made(project)
    assert reply.pop("at") > 0
    assert reply == {"success": True, "parts": [], "jobs": [], "page_layout": True}


def test_make_sends_each_job_to_its_step(project, monkeypatch):
    from services.cli import draft_commands

    called = []
    for name in ("_voice", "_walk", "_record", "_clip", "_intro", "_overview", "_ending", "_outro", "_photos", "_sub_course"):
        monkeypatch.setattr(draft_commands, name, lambda *a, _n=name: called.append((_n, *a[1:])))
    save(project)
    for job in ("voice:leg:2", "voice:overview", "walk:1", "record:3", "clip:0", "intro", "overview", "ending", "outro", "photos"):
        assert draft_commands.make(str(project.path), job)["success"]
    assert called == [("_voice", "leg", 2, False), ("_voice", "overview", None, False), ("_walk", 1, False), ("_record", 3, False),
                      ("_clip", 0, False), *((name, False) for name in ("_intro", "_overview", "_ending", "_outro", "_photos"))]
    with pytest.raises(ValueError):
        draft_commands.make(str(project.path), "nonsense")


def test_a_walk_planned_before_its_voice_is_as_long_as_the_estimate(project):
    from services.cli.gps_commands import _estimated_voices

    save(project)
    course = draft_timeline.read_course(project.path)
    audio = {"audio_durations": [0.0, 7.5, 0.0, 0.0]}
    _estimated_voices(str(project.path), audio)
    assert audio["audio_durations"][1] == 7.5
    assert audio["audio_durations"][2] == pytest.approx(course.leg_voices[2].seconds)


def test_recording_a_walk_brings_its_video_up_to_date(project):
    render(project)
    folder = plan(project, 1)
    project.config["waypoints"][1]["arrivingNarration"] = "A new text for the way to the Shrine."
    assert "walk:1" in jobs(made(project), "stale")
    draft_timeline.note_recorded(project.path, 1, draft_timeline.walk_key(draft_timeline.read_course(project.path), 0, 1))
    assert not (folder / "draft.json").exists()
    assert "walk:1" in jobs(made(project), "ready")


def test_after_a_whole_render_nothing_is_ahead(project):
    render(project)
    folder = plan(project, 1)
    made(project)  # notes what the parts are made from
    draft_timeline.forget_notes(project.dir)
    assert not (folder / "draft.json").exists() and not list((project.dir / ".navivi" / "made").glob("*.txt"))


def test_a_voice_without_its_subtitle_file_still_shows_its_sentences(project):
    save(project)
    _file(project.dir / "assets/audio/04_attraction_01_Shrine.wav")
    part = next(p for p in draft(str(project.path))["parts"] if "04_attraction_01" in p["file_path"])
    assert part["audio_path"] and [c["text"] for c in part["subtitles"]] == ["This is the Shrine."]


def test_no_walk_goes_to_the_first_stop(project):
    assert "voice:leg:0" not in jobs(made(project), "missing", "stale", "ready")


def test_only_a_part_without_a_file_tells_its_length(project):
    render(project)
    assert not any("video_duration" in p for p in made(project)["parts"])
    (project.dir / "assets/video/route/01_overview.mp4").unlink()
    part = next(p for p in made(project)["parts"] if "01_overview" in p["file_path"])
    assert part["state"] == "estimated" and part["video_duration"] > 0


def test_an_outro_that_is_there_is_not_drawn_to_guess_its_length(project, monkeypatch):
    render(project)
    from services.render_pieces import _Course

    monkeypatch.setattr(_Course, "outro", lambda self: pytest.fail("drew the outro"))
    assert made(project)["success"]


def _keys(project):
    return {j["id"]: j["key"] for j in made(project)["jobs"]}


def test_an_edit_changes_the_key_of_its_own_parts_only(project):
    render(project)
    before = _keys(project)
    assert all(before.values())
    project.config["waypoints"][2]["attractionNarration"] = "Another text for the Beach."
    changed = {job for job, key in _keys(project).items() if before[job] != key}
    assert {"voice:stop:2", "clip:2"} <= changed
    assert not changed & {"voice:stop:1", "clip:1", "clip:0", "walk:1", "voice:overview", "ending"}


def test_the_words_said_on_the_way_to_a_stop_are_only_that_walks(project):
    from services.localization.cues import strip_cues
    from services.vdoprocessing.videopipeline.narration_step import CueStore

    def tag(text):
        store = CueStore(project.dir)
        store.put_text(project.config["waypoints"][1]["id"], strip_cues(text)[0], text)
        store.save()

    project.config["waypoints"][1].update(id="shrine", arrivingNarration="On to the Shrine. It is near.")
    save(project)
    tag("On to the Shrine. {start}It is near.")
    before = _keys(project)
    tag("{start}On to the Shrine. It is near.")
    assert {job for job, key in _keys(project).items() if before[job] != key} == {"walk:1"}


def test_regenerating_a_clip_by_hand_brings_it_up_to_date(project, monkeypatch):
    from services.cli import intro_outro_commands
    from services.vdoprocessing import videopipeline
    from services.vdoprocessing.videopipeline import audio_step

    render(project)
    made(project)
    monkeypatch.setattr(audio_step, "existing_audio_data", lambda _path: {})  # the voices here are not real sound files
    project.config["video_title"] = "Another title"
    assert {"intro", "outro"} <= set(jobs(made(project), "stale"))
    monkeypatch.setattr(videopipeline, "render_intro_clip", lambda path, **_: str(project.dir / "assets/video/00_intro.mp4"))
    monkeypatch.setattr(videopipeline, "render_outro_clip", lambda path, **_: str(project.dir / "assets/video/99_outro.mp4"))
    intro_outro_commands.test_intro_video(str(project.path))
    intro_outro_commands.test_outro_video(str(project.path))
    assert not {"intro", "outro"} & set(jobs(made(project), "stale"))


def test_idle_only_stops_the_voice_server(project, monkeypatch):
    from services.cli import draft_commands
    from services.vdoprocessing.videopipeline import audio_step

    stopped = []
    monkeypatch.setattr(audio_step, "stop_tts_server", lambda: stopped.append(True))
    monkeypatch.setattr(draft_timeline, "draft", lambda _path: pytest.fail("not needed"))
    save(project)
    assert draft_commands.make(str(project.path), "idle")["success"]
    assert stopped == [True]


def _no_script(project):
    project.config.update(overview_narration="", overview_narration_is_auto=None)


def test_a_project_without_an_overview_script_has_one_written_first(project, monkeypatch):
    from services.cli import draft_commands
    from services.localization import overview_script, script_engine

    _no_script(project)
    drafted = made(project)
    voices = [j["id"] for j in drafted["jobs"] if j["kind"] == "voice"]
    assert voices[0] == "voice:script" and "voice:overview" not in voices
    assert "voice:script" in next(p for p in drafted["parts"] if "overview" in p["file_path"])["jobs"]
    monkeypatch.setattr(script_engine, "script_generator", lambda _settings: (None, "a model"))
    monkeypatch.setattr(overview_script, "build_tour_script", lambda *_: ("Welcome. A short walk to the Shrine.", {}))
    after = draft_commands.make(str(project.path), "voice:script", keep_server=True)
    states = {j["id"]: j["state"] for j in after["jobs"]}
    assert "voice:script" not in states and states["voice:overview"] == "missing"
    assert json.loads(project.path.read_text(encoding="utf-8"))["overview_narration_is_auto"] is True


def test_no_script_is_written_with_the_ai_switched_off_or_over_the_users_own(project):
    assert "voice:script" not in jobs(made(project), "missing", "stale")
    _no_script(project)
    project.config["settings"]["ai_features_enabled"] = False
    assert "voice:script" not in jobs(made(project), "missing", "stale")


def test_an_old_project_without_a_script_is_only_out_of_date(project):
    render(project)
    _no_script(project)
    assert "voice:script" in jobs(made(project), "stale")


def test_a_script_that_was_not_written_is_an_error(project, monkeypatch):
    from services.cli import draft_commands
    from services.localization import script_engine

    def no_model(_settings):
        raise RuntimeError("Ollama is not running")

    _no_script(project)
    save(project)
    monkeypatch.setattr(script_engine, "script_generator", no_model)
    with pytest.raises(RuntimeError):
        draft_commands.make(str(project.path), "voice:script", keep_server=True)


APP_SETTINGS = {
    "default_export_resolution": "4k", "export_burn_subtitles": False, "export_fps": 60, "export_save_srt": True, "map_3d": True,
    "auto_dictionary": False, "default_ducking_level": 0.4, "default_route_mode": "cycling", "route_mode_per_stop": True,
    "follow_editor_map_style": True, "marked_regeneration_waypoints": ["w1"], "narration_language": "ja", "show_render_terminal": True,
}


@pytest.mark.parametrize("name", APP_SETTINGS)
def test_a_setting_only_the_app_uses_makes_nothing_again(project, name):
    before = _keys(project)
    project.config["settings"][name] = APP_SETTINGS[name]
    assert {job for job, key in _keys(project).items() if before[job] != key} == set()


def test_python_reads_none_of_the_apps_own_settings():
    from services.draft_timeline import APP_ONLY

    root = Path(__file__).parents[1] / "services"
    code = "".join(p.read_text(encoding="utf-8") for p in root.rglob("*.py") if p.name != "draft_timeline.py")
    assert all(name.startswith(APP_ONLY) for name in APP_SETTINGS)
    assert [n for n in APP_SETTINGS if f'"{n}"' in code or f"'{n}'" in code] == []


def test_the_overviews_own_switch_makes_only_the_overview_again(project):
    before = _keys(project)
    project.config["settings"]["enable_ending_highlight"] = False
    assert {job for job, key in _keys(project).items() if before[job] != key} == {"overview"}


def test_without_stop_clips_the_walks_are_made_again(project):
    before = _keys(project)
    project.config["settings"]["enable_attraction_videos"] = False
    after = _keys(project)
    assert after["walk:1"] != before["walk:1"] and after["overview"] == before["overview"]


@pytest.mark.parametrize("name", ["hideInOutro", "noOutroBadge"])
def test_a_stops_outro_switch_makes_only_the_outro_again(project, name):
    before = _keys(project)
    project.config["waypoints"][1][name] = True
    assert {job for job, key in _keys(project).items() if before[job] != key} == {"outro"}


def test_another_card_theme_makes_the_outro_again(project):
    before = _keys(project)
    project.config["settings"]["hud"] = {"theme": "nature"}
    assert _keys(project)["outro"] != before["outro"]


# How long each part takes, and making it again


def seconds(drafted):
    return {j["id"]: j["seconds"] for j in drafted["jobs"]}


def test_every_part_tells_how_long_it_takes(project):
    drafted = made(project)
    assert all(s > 0 for s in seconds(drafted).values())
    assert set(drafted["record_seconds"]) == {"1", "2", "3"} and min(drafted["record_seconds"].values()) > 0
    assert set(drafted["export_rates"]) == {"720p", "1080p", "1440p", "4k"}
    assert drafted["measured"] is False


def test_a_longer_text_takes_longer(project):
    before = seconds(made(project))
    project.config["waypoints"][1]["attractionNarration"] = "This is the Shrine, " + "and it is very old " * 20
    after = seconds(made(project))
    assert after["voice:stop:1"] > before["voice:stop:1"] and after["clip:1"] > before["clip:1"]
    assert after["voice:stop:2"] == before["voice:stop:2"]


def test_the_first_voice_to_make_carries_the_start_of_the_voice_server(project):
    first = seconds(made(project))
    assert first["voice:overview"] > first["voice:leg:1"] + 5


def test_a_locked_voice_takes_no_time_to_make_again(project):
    render(project)
    unlocked = seconds(made(project))["voice:stop:1"]
    project.config["waypoints"][1]["lockNarrationAudio"] = True
    assert seconds(made(project))["voice:stop:1"] < unlocked


def test_the_script_and_the_sub_course_have_a_time(project):
    _no_script(project)
    project.config["sub_course"] = {"name": "Side trip", "waypoints": [
        dict(w, id=f"s{i}") for i, w in enumerate(project.config["waypoints"][:2])]}
    found = seconds(made(project))
    assert found["voice:script"] > 0 and found["sub_course"] > found["voice:script"]


def test_making_a_part_teaches_the_time_around_it(project, monkeypatch):
    from services import render_timings
    from services.cli import draft_commands

    monkeypatch.setattr(draft_commands, "_photos", lambda _path, _force: None)
    save(project)
    draft_commands.make(str(project.path), "photos")
    assert render_timings.rate("stage", "job:photos")[1] == 1


class _Voice:
    """A voice engine that notes what it was asked for."""

    def __init__(self, folder, config):
        self.folder, self.config, self.bypass_cache, self.said = folder, config, False, []

    async def generate_speech(self, text, output_filename):
        import wave

        self.said.append((output_filename, self.bypass_cache))
        with wave.open(str(self.folder / output_filename), "wb") as f:
            f.setnchannels(1), f.setsampwidth(2), f.setframerate(8000), f.writeframes(b"\1\0" * 8000)
        return str(self.folder / output_filename)


@pytest.fixture
def voice(project, monkeypatch):
    from services.cli import draft_commands
    from services.tts import ttsengine
    from tests.test_render_pieces import audio_step_config

    render(project)
    client = _Voice(project.dir / "assets" / "audio", audio_step_config(project))
    monkeypatch.setattr(ttsengine, "make_tts_client", lambda *_a, **_k: client)

    def make(job, **options):
        save(project)
        client.said.clear()
        draft_commands.make(str(project.path), job, keep_server=True, **options)
        return client.said

    return make


def test_a_voice_asked_for_again_uses_no_kept_take(voice):
    assert voice("voice:stop:1", force=True) == [("04_attraction_01_Shrine.wav", True)]
    assert voice("voice:leg:2", force=True) == [("02_waypoint_03_Beach.wav", True)]
    assert voice("voice:stop:1") == []


def test_a_locked_voice_stays_when_asked_for_again(project, voice):
    voice("voice:stop:1", force=True)  # a real sound file
    project.config["waypoints"][1]["lockNarrationAudio"] = True
    assert voice("voice:stop:1", force=True) == []


def test_force_reaches_the_photo_clips_ending_and_outro(project, monkeypatch):
    from services.cli import attraction_commands, draft_commands, intro_outro_commands
    from services.vdoprocessing.videopipeline import finale_step

    asked = {}

    def maker(name):
        return lambda *_a, force=False, **_k: asked.update({name: force}) or {"success": True}

    monkeypatch.setattr(attraction_commands, "test_attraction_video", maker("clip"))
    monkeypatch.setattr(finale_step, "render_finale_clip", maker("ending"))
    monkeypatch.setattr(intro_outro_commands, "test_outro_video", maker("outro"))
    save(project)
    for force in (False, True):
        for job in ("clip:1", "ending", "outro"):
            draft_commands.make(str(project.path), job, force=force)
        assert asked == dict.fromkeys(("clip", "ending", "outro"), force)


def test_a_walk_made_again_leaves_its_old_recording_behind(project, monkeypatch):
    from services.cli import draft_commands, gps_commands

    render(project)
    assert "walk:3" in jobs(made(project), "ready")
    monkeypatch.setattr(gps_commands, "test_residential_video", lambda *_a, **_k: plan(project, 3))
    after = draft_commands.make(str(project.path), "walk:3", force=True)
    states = {j["id"]: j["state"] for j in after["jobs"]}
    assert states["walk:3"] == "ready"
    assert next(p for p in after["parts"] if "02_waypoint_03" in p["file_path"])["state"] == "live"
    from services.draft_timeline import _Draft, read_course

    drafted = _Draft(read_course(project.path))
    drafted.build()
    assert drafted.recorded[3] == "stale"
