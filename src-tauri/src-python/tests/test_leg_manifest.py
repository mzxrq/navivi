"""The legs plan takes each leg's number and target from the renderer's `_pieces.json` (runner slice 6b); the file name is
only the fallback for a plan from an older render, which has no `leg` in it."""

import json
from pathlib import Path
from types import SimpleNamespace

from services.vdoprocessing.videopipeline import timeline_step
from services.vdoprocessing.videopipeline.leg_pieces import piece_entry, piece_leg


def _project(tmp_path, monkeypatch, with_leg: bool):
    monkeypatch.setattr(timeline_step, "_duration", lambda path: 10.0 if path else 0.0)
    (tmp_path / "job_config.json").write_text(json.dumps({"waypoints": [{"id": "a"}, {"id": "b"}, {"id": "c"}]}), encoding="utf-8")
    route = tmp_path / "assets/video/route"
    route.mkdir(parents=True)
    files = {}
    for leg, (name, target) in enumerate([("alpha.mp4", "b"), ("beta_padded.mp4", "c")], start=1):  # no 02_waypoint_NN_ in the names
        files[leg] = route / name
        files[leg].write_bytes(b"x")
        plan = {"pieces": [{"file": name.replace("_padded", ""), "target_waypoint_id": target}]}
        (route / f"walk{leg}_pieces.json").write_text(json.dumps({"leg": leg, **plan} if with_leg else plan), encoding="utf-8")
    voices = [tmp_path / f"v{i}.wav" for i in range(3)]
    for voice in voices:
        voice.write_bytes(b"x")
    attraction = tmp_path / "assets/video/attraction/04_attraction_01_x.mp4"
    attraction.parent.mkdir(parents=True)
    attraction.write_bytes(b"x")
    narration = {"audio_paths": [str(v) for v in voices], "attraction_videos": [str(attraction)]}
    return [str(files[1]), str(files[2])], voices, narration


def test_the_leg_number_and_target_come_from_the_renderers_plan_not_the_file_name(tmp_path, monkeypatch):
    legs, voices, narration = _project(tmp_path, monkeypatch, with_leg=True)

    assert piece_leg(legs[0]) == 1 and piece_leg(legs[1]) == 2  # "beta_padded.mp4": the plan names "beta.mp4"
    assert piece_entry(legs[1]) == (2, "c")
    clips = timeline_step.legs_clips(str(tmp_path), legs, narration)

    # leg 1 arrives at stop b, whose attraction clip comes right after it; each leg plays its own destination's narration
    assert [Path(c.path).name for c in clips] == ["alpha.mp4", "04_attraction_01_x.mp4", "beta_padded.mp4"]
    assert clips[0].audio_path == str(voices[0]) and clips[2].audio_path == str(voices[1])


def test_a_plan_without_the_leg_number_is_read_by_file_name_as_before(tmp_path, monkeypatch):
    legs, _, narration = _project(tmp_path, monkeypatch, with_leg=False)

    assert piece_leg(legs[0]) is None  # nothing to go by: these names carry no leg number
    clips = timeline_step.legs_clips(str(tmp_path), legs, narration)
    assert all(c.audio_path is None for c in clips if c.kind == "route")


def test_the_renderer_records_the_leg_number_in_the_plan_it_writes(tmp_path):
    from services.vdoprocessing.route2vdo import RouteAnimator

    RouteAnimator._write_piece_plan(
        SimpleNamespace(out_dir=tmp_path), SimpleNamespace(num=3, connected_ids=["x"], dest_id="y"),
        ["r/02_waypoint_03_p.mp4", "r/02_waypoint_03_p_cont2.mp4"])

    plan = json.loads((tmp_path / "02_waypoint_03_pieces.json").read_text(encoding="utf-8"))
    assert plan["leg"] == 3
    assert [(e["file"], e["target_waypoint_id"]) for e in plan["pieces"]] == [
        ("02_waypoint_03_p.mp4", "x"), ("02_waypoint_03_p_cont2.mp4", "y")]
