"""What the next render makes: the same answer the pipeline's own reuse checks give."""

import json
from types import SimpleNamespace

import pytest

from services.config.job_config import JobConfigManager
from services.render_pieces import Piece, _server_starts, pieces, wrong_guesses

ALWAYS = {"intro", "outro", "export"}


def _file(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * 2048)  # present, but no length can be read from it
    return path


@pytest.fixture
def project(tmp_path, monkeypatch):
    from PIL import Image

    from services.vdoprocessing.videopipeline import audio_step, finale_step

    monkeypatch.setattr(audio_step, "_ROUTE_ONLY_LEGS", False)  # render() below sets it; put back after the test
    monkeypatch.setattr(finale_step, "finale_is_current", lambda _config: True)
    monkeypatch.setattr(finale_step, "read_finale", lambda _config: object())
    stops = []
    for i, label in enumerate(("Start", "Shrine", "Beach", "End")):
        photo = tmp_path / f"{label}.jpg"
        Image.new("RGB", (64, 48)).save(photo)
        stops.append({
            "id": f"w{i}", "label": label, "lat": 33.6 + i / 100, "lng": 135.3, "routeMode": "walking",
            "arrivingNarration": f"We walk to the {label}.", "attractionNarration": f"This is the {label}.",
            "popup_image": [str(photo)], "images": [str(photo)],
        })
    config = {
        "project_name": "Test", "directory_path": str(tmp_path), "overview_narration": "Today we walk by the sea.",
        "waypoints": stops,
        "settings": {"tts": {"engine": "kokoro"}, "upscale_popup_images": False, "enable_finale": True},
    }
    return SimpleNamespace(dir=tmp_path, path=tmp_path / "job_config.json", config=config)


def save(project):
    project.path.write_text(json.dumps(project.config), encoding="utf-8")


def to_make(project):
    save(project)
    return {(p.kind, p.name) for p in pieces(str(project.path)) if p.make}


def changed(project):
    """What is made besides the clips every render makes."""
    return {(k, n) for k, n in to_make(project) if k not in ALWAYS}


def render(project):
    """Leaves the files and notes a finished render leaves."""
    from services.projectfiles import write_json_atomic
    from services.vdoprocessing.img2vdo import AttractionVideoGenerator
    from services.vdoprocessing.route2vdo import input_hash
    from services.vdoprocessing.route_inputs import route_inputs_hash
    from services.vdoprocessing.videopipeline import attraction_step, audio_step
    from services.vdoprocessing.videopipeline.helpers import walk_color
    from services.vdoprocessing.videopipeline.render_checkpoint import _checkpoint_parts

    save(project)
    audio, video = project.dir / "assets" / "audio", project.dir / "assets" / "video"
    client = SimpleNamespace(config=audio_step_config(project))
    manager = JobConfigManager(project.path)
    generator = AttractionVideoGenerator(job_config=manager)
    audio_step.set_route_only_legs(True)
    scripts = {audio_step.OVERVIEW_NARRATION_FILENAME: project.config["overview_narration"]}
    for i, stop in enumerate(project.config["waypoints"]):
        scripts[audio_step.waypoint_audio_filename(i, stop["label"])] = audio_step._resolve_narration_script(stop)
        scripts[audio_step.attraction_audio_filename(i, stop["label"])] = stop["attractionNarration"]
    for name, text in scripts.items():
        path = _file(audio / name)
        audio_step._spoken_text_path(path).write_text(text, encoding="utf-8")
        audio_step._write_voice_note(path, client)
    cps = 6.8  # any speed: the length is read back from the piece below
    found = {p.name: p for p in pieces(str(project.path))}
    for i, stop in enumerate(project.config["waypoints"]):
        name = attraction_step.attraction_output_filename(i, stop["label"])
        request = attraction_step.clip_request(stop, i)
        plan = generator._clip_plan(
            generator._existing_images(request["popup_image_entry"]), request["prompt_text"], None, None, None)
        _file(generator.output_dir / name)
        generator._write_inputs(name, plan.keys, plan.pans, target=found[name].units if name in found else cps)
    for a in range(3):
        _file(video / "route" / f"02_waypoint_{a + 1:02d}_leg.mp4")
        write_json_atomic(video / "route" / f"02_waypoint_{a + 1:02d}_inputs.json", {
            "parts": {"route_inputs": route_inputs_hash(project.config["waypoints"][a:a + 2]),
                      "kw.walker_color": input_hash(walk_color(project.config["settings"], project.config["waypoints"][a]))}})
    _file(video / "route" / "01_overview.mp4")
    for name in ("00_intro.mp4", "98_finale.mp4", "99_outro.mp4"):
        _file(video / name)
    write_json_atomic(video / "route" / ".render_manifest.json", {
        "output_paths": [], "input_hash": "", "input_parts": _checkpoint_parts(str(project.path), {}, None, None)})


def audio_step_config(project):
    from services.tts.tts_config import tts_config_from_settings

    return tts_config_from_settings(project.config["settings"])


def test_a_project_never_rendered_makes_everything(project):
    save(project)
    found = pieces(str(project.path))
    assert all(p.make for p in found if p.kind != "ending")
    kinds = [p.kind for p in found]
    assert {k: kinds.count(k) for k in ("overview", "leg", "clip", "voice", "outro", "export")} == {
        "overview": 1, "leg": 3, "clip": 4, "voice": 9, "outro": 1, "export": 1}
    assert next(p for p in found if p.kind == "ending").make  # its last leg is made


def test_nothing_new_after_a_render(project):
    render(project)
    assert to_make(project) == {("intro", "intro"), ("outro", "outro"), ("export", "export")}


def test_an_edited_arrival_makes_its_voice_and_leg(project):
    render(project)
    project.config["waypoints"][2]["arrivingNarration"] = "Now we go down to the beach."
    assert changed(project) == {
        ("voice", "02_waypoint_03_Beach"), ("voice_start", ""), ("leg", "2")}


def test_an_edited_place_makes_its_voice_and_clip(project):
    render(project)
    project.config["waypoints"][1]["attractionNarration"] = "This shrine is one thousand years old."
    assert changed(project) == {
        ("voice", "04_attraction_01_Shrine"), ("voice_start", ""), ("clip", "04_attraction_01_Shrine.mp4")}


def test_a_locked_voice_is_kept(project):
    render(project)
    project.config["waypoints"][1].update(attractionNarration="Other words.", lockNarrationAudio=True)
    assert not any(kind == "voice" for kind, _ in changed(project))


def test_a_set_length_makes_that_leg_as_long(project):
    render(project)
    project.config["waypoints"][1]["legSeconds"] = 60
    assert changed(project) == {("leg", "2")}
    leg = next(p for p in pieces(str(project.path)) if (p.kind, p.name) == ("leg", "2"))
    assert leg.units == 60


def test_a_moved_stop_makes_the_overview_and_the_legs_beside_it(project):
    render(project)
    project.config["waypoints"][1]["lat"] += 0.001
    assert changed(project) == {("overview", "overview"), ("leg", "1"), ("leg", "2")}


def test_a_new_line_color_makes_the_walks_it_colors(project):
    project.config["waypoints"][1]["lineColor"] = [9, 9, 9]
    render(project)
    project.config["settings"]["line_color"] = [255, 0, 0]
    assert changed(project) == {("leg", "1"), ("leg", "3"), ("ending", "ending")}
    render(project)
    project.config["waypoints"][1]["lineColor"] = [8, 8, 8]
    assert changed(project) == {("leg", "2")}


def test_a_deleted_leg_is_made_again(project):
    render(project)
    (project.dir / "assets/video/route/02_waypoint_03_leg.mp4").unlink()
    assert changed(project) == {("leg", "3"), ("ending", "ending")}


def test_another_voice_makes_every_voice(project):
    render(project)
    project.config["settings"]["tts"]["speed"] = 1.2
    made = changed(project)
    assert sum(kind == "voice" for kind, _ in made) == 9
    assert {("overview", "overview"), ("leg", "1"), ("clip", "04_attraction_03_End.mp4")} <= made


def test_fast_render_has_no_voice_photo_or_clip(project):
    project.config["settings"]["skip_rich_media"] = True
    save(project)
    found = pieces(str(project.path))
    assert not {p.kind for p in found} & {"voice", "voice_start", "photo", "clip"}
    assert {p.units for p in found if p.kind == "leg"} == {5.0}


def test_parts_switched_off_give_no_piece(project):
    project.config["settings"].update(enable_intro=False, enable_outro=False, enable_attraction_videos=False)
    save(project)
    assert not {p.kind for p in pieces(str(project.path))} & {"intro", "outro", "ending", "clip"}


def test_a_skipped_stop_joins_its_legs(project):
    project.config["waypoints"][1]["skipAssetGeneration"] = True
    save(project)
    found = pieces(str(project.path))
    assert [p.name for p in found if p.kind == "leg"] == ["1", "3"]
    assert not any("Shrine" in p.name for p in found)


def test_small_photos_are_sharpened_once(project):
    from services.vdoprocessing.videopipeline import upscale_step

    project.config["settings"]["upscale_popup_images"] = True
    assert ("photo", "Shrine.jpg") in to_make(project)
    _file(upscale_step.cached_path(project.dir, str(project.dir / "Shrine.jpg")))
    assert ("photo", "Shrine.jpg") not in to_make(project)


def test_a_sub_course_adds_its_own_pieces(project):
    stops = [dict(w, id=f"s{i}") for i, w in enumerate(project.config["waypoints"][:2])]
    project.config["sub_course"] = {"name": "Side", "waypoints": stops, "from_index": 1}
    save(project)
    found = pieces(str(project.path))
    assert ("leg", "sub:1") in {(p.kind, p.name) for p in found}
    assert JobConfigManager._instance.get("project_name") == "Test"
    assert len(JobConfigManager._instance.get("waypoints")) == 4  # back on the main course


def test_looking_leaves_the_pipelines_switches_alone(project):
    from services.vdoprocessing.videopipeline import audio_step

    save(project)
    pieces(str(project.path))
    assert audio_step._ROUTE_ONLY_LEGS is False


def test_the_voice_server_restarts_before_every_fourth_stop():
    assert _server_starts([True], [True] * 4) == 1
    assert _server_starts([True], [True] * 5) == 2
    assert _server_starts([], [False] * 4 + [True]) == 1  # reused texts are counted, but start nothing
    assert _server_starts([False], [False] * 9) == 0


def test_wrong_guesses_names_both_kinds():
    predicted = [Piece("leg", "", "1", 5, True), Piece("leg", "", "2", 5, False), Piece("export", "", "export", 5, True)]
    assert wrong_guesses(predicted, {("leg", "2")}) == ["leg 1: expected, not made", "leg 2: made, not expected"]


def test_the_photo_board_check_agrees_with_the_render(project, monkeypatch):
    from services import render_timings
    from services.photoboard import render as board
    from services.vdoprocessing.videopipeline.outro_step import board_is_current, render_outro_clip

    drawn = []
    monkeypatch.setattr(board, "write_photo_board", lambda _spec, path, *_a: drawn.append(_file(path)) or True)
    project.config["settings"]["outro_style"] = "scrapbook"
    save(project)
    assert not board_is_current(str(project.path))
    render_outro_clip(str(project.path))
    assert board_is_current(str(project.path))
    render_timings.begin_run()
    render_outro_clip(str(project.path))
    assert len(drawn) == 1 and render_timings.made() == set()  # copied, so not timed
    project.config["waypoints"][1]["label"] = "Temple"
    save(project)
    assert not board_is_current(str(project.path))
    render_outro_clip(str(project.path))
    assert len(drawn) == 2


def test_each_photo_effect_has_a_speed_of_its_own(project):
    project.config["waypoints"][1]["imagePans"] = ["none"]
    project.config["waypoints"][2]["imagePans"] = ["pan-right"]
    save(project)
    kinds = {p.name.split("_")[2]: p.variant for p in pieces(str(project.path)) if p.kind == "clip"}
    assert kinds["01"] == "still" and kinds["02"] == "parallax"  # about ten times slower


def test_a_clip_of_several_photos_is_timed_as_its_slowest_effect():
    from services.vdoprocessing import clips

    assert clips.slowest([("none", True), ("pan-right", True)]) == "parallax"
    assert clips.slowest([("none", False)]) == "still"
    assert clips.slowest([("pan-right", False)]) == "ltx"
    assert clips.slowest([("a scenic view", False)]) == "shots"


def _say_again(project, i, monkeypatch, seconds):
    """Speaks stop `i`'s arrival line again outside a render: the file and its notes match the new script."""
    from services import render_pieces
    from services.vdoprocessing.videopipeline import audio_step

    path = project.dir / "assets/audio" / audio_step.waypoint_audio_filename(i, project.config["waypoints"][i]["label"])
    monkeypatch.setattr(render_pieces, "_media_seconds", lambda p: seconds if str(p) == str(path) else 3.0)
    audio_step.set_route_only_legs(True)
    audio_step._spoken_text_path(path).write_text(
        audio_step._resolve_narration_script(project.config["waypoints"][i]), encoding="utf-8")
    audio_step.set_route_only_legs(False)


def _manifest(project, durations):
    from services.projectfiles import write_json_atomic
    from services.vdoprocessing.videopipeline.render_checkpoint import _checkpoint_parts

    write_json_atomic(project.dir / "assets/video/route/.render_manifest.json", {
        "output_paths": [], "input_hash": "", "input_parts": _checkpoint_parts(str(project.path), {}, durations, None)})


def test_a_voice_made_before_the_render_still_makes_its_leg(project, monkeypatch):
    render(project)
    _manifest(project, [3.0] * 4)
    project.config["waypoints"][2]["arrivingNarration"] = "Now we go down to the beach, slowly."
    _say_again(project, 2, monkeypatch, 7.5)
    assert ("voice", "03_waypoint_02_Beach") not in to_make(project)
    assert ("leg", "2") in to_make(project) and ("leg", "1") not in to_make(project)
    assert next(p.units for p in pieces(str(project.path)) if (p.kind, p.name) == ("leg", "2")) == 7.5


def test_a_newer_overview_voice_makes_the_overview(project):
    import os

    from services.vdoprocessing.videopipeline import audio_step

    render(project)
    voice, clip = project.dir / "assets/audio" / audio_step.OVERVIEW_NARRATION_FILENAME, project.dir / "assets/video/route/01_overview.mp4"
    os.utime(voice, (clip.stat().st_mtime + 60,) * 2)
    assert ("overview", "overview") in to_make(project)


def _files(folder):
    return {str(p.relative_to(folder)): (p.stat().st_mtime_ns, p.stat().st_size) for p in folder.rglob("*") if p.is_file()}


@pytest.mark.parametrize("rendered", [False, True])
def test_predicting_changes_nothing_in_the_project(project, rendered):
    if rendered:
        render(project)
        for note in (project.dir / "assets/video/attraction/_inputs").glob("*.json"):
            note.write_text(json.dumps({"target": json.loads(note.read_text(encoding="utf-8"))["target"]}), encoding="utf-8")  # an old version's
    project.config["sub_course"] = {
        "name": "Side", "from_index": 1, "waypoints": [dict(w, id=f"s{i}") for i, w in enumerate(project.config["waypoints"][:2])]}
    project.config["settings"]["upscale_popup_images"] = True
    save(project)
    before = _files(project.dir)
    found = pieces(str(project.path))
    assert any(p.name.startswith("sub:") for p in found)
    assert _files(project.dir) == before


def test_a_photo_not_sharpened_yet_makes_its_clip(project):
    render(project)
    project.config["settings"]["upscale_popup_images"] = True
    assert ("clip", "04_attraction_02_Beach.mp4") in to_make(project)


def test_a_kept_clip_of_only_footage_counts_as_footage(project, monkeypatch):
    from services.vdoprocessing.videopipeline import attraction_step

    monkeypatch.setattr(attraction_step, "clip_state", lambda *_a: None)
    project.config["waypoints"][1].update(popup_image=[], images=[], attractionNarration="", videos=[str(_file(project.dir / "walk.mp4"))])
    save(project)
    assert next(p.variant for p in pieces(str(project.path)) if p.kind == "clip" and "_01_" in p.name) == "footage"
