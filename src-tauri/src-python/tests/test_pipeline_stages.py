"""run_full_pipeline announces exactly the stages it sent the app, on every path.

The frontend's progress bar and stage list read the stage list sent first (NAVIVI_STAGES) and the "[n/N]" counter, so a
path that calls tracker.stage() more (or fewer) times than the list shows up as "[9/8]" or a bar that never reaches
the end.
"""

import json
from unittest.mock import MagicMock

import pytest

from services.vdoprocessing.videopipeline import pipeline


@pytest.fixture(autouse=True)
def _builtin_scenes(monkeypatch):
    """The pipeline makes its legs through the built-in Legs add-on; conftest hides built-ins."""
    from pathlib import Path

    from services import addons

    monkeypatch.setattr(addons, "BUILTIN_DIR", Path(addons.__file__).parent / "builtin")


@pytest.fixture
def stubbed_pipeline(monkeypatch):
    """Stubs every step so only the stage bookkeeping runs."""
    class Stages(list):
        pass

    stages = Stages()
    stages.announced = []
    monkeypatch.setattr(pipeline.tracker, "announce", lambda listed: stages.announced.append(listed))

    def record_stage(name, total=None):
        stages.append((name, total))

    monkeypatch.setattr(pipeline.tracker, "stage", record_stage)
    monkeypatch.setattr(pipeline.tracker, "show", lambda *a, **k: None)
    monkeypatch.setattr(pipeline.tracker, "clear", lambda *a, **k: None)
    monkeypatch.setattr(pipeline.time, "sleep", lambda *_: None)
    monkeypatch.setattr(pipeline.tuning, "ensure_free_ram", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "sweep_stale_temp_files", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "process_gps", lambda *_: {"summary": {}})
    monkeypatch.setattr(pipeline, "set_route_only_legs", lambda *_: None)
    monkeypatch.setattr(pipeline, "add_default_cues", lambda *_: 0)
    monkeypatch.setattr(pipeline, "add_overview_cues", lambda *_: False)
    monkeypatch.setattr(pipeline, "generate_audio", lambda *a, **k: {})
    monkeypatch.setattr(pipeline, "record_cue_times", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "stop_tts_server", lambda: None)
    monkeypatch.setattr(pipeline, "apply_cued_scripts", lambda *a, **k: 0)
    monkeypatch.setattr(pipeline, "build_subtitles", lambda *a, **k: [])
    monkeypatch.setattr(pipeline, "build_overview_subtitle", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "build_attraction_subtitles", lambda *a, **k: [])
    upscale_calls = []
    monkeypatch.setattr(pipeline, "upscale_waypoint_images", lambda *a, **k: upscale_calls.append(a))
    stages.upscale_calls = upscale_calls
    monkeypatch.setattr(pipeline, "run_scene", lambda *a, **k: [])
    monkeypatch.setattr(pipeline, "build_runner_timeline", lambda *a, **k: "timeline.json")

    from services.vdoprocessing import comfyui_i2v_client

    monkeypatch.setattr(comfyui_i2v_client, "ComfyUII2VClient", MagicMock())
    return stages


@pytest.mark.parametrize(
    "settings",
    [
        {},
        {"enable_attraction_videos": False},
        {"skip_rich_media": True},
    ],
    ids=["default", "no-attractions", "skip-rich-media"],
)
def test_every_path_announces_exactly_the_declared_stages(tmp_path, stubbed_pipeline, settings):
    (tmp_path / "job_config.json").write_text(
        json.dumps({"directory_path": str(tmp_path), "waypoints": [], "settings": settings}),
        encoding="utf-8",
    )
    (tmp_path / "raw_track.gpx").write_text("", encoding="utf-8")

    pipeline.run_full_pipeline(str(tmp_path / "raw_track.gpx"))

    # The list sent to the app first is exactly the stages then announced, one tracker.stage() call each.
    [sent] = stubbed_pipeline.announced
    assert len(stubbed_pipeline) == len(sent) == pipeline.PIPELINE_STAGES
    assert len({entry["id"] for entry in sent}) == len(sent) and all(entry["label"] for entry in sent)


@pytest.mark.parametrize(
    "settings, runs",
    [({}, True), ({"skip_rich_media": True}, False), ({"upscale_popup_images": False}, False)],
    ids=["default", "skip-rich-media", "upscale-off"],
)
def test_photo_upscale_stage_respects_settings(tmp_path, stubbed_pipeline, settings, runs):
    (tmp_path / "job_config.json").write_text(
        json.dumps({"directory_path": str(tmp_path), "waypoints": [], "settings": settings}),
        encoding="utf-8",
    )
    (tmp_path / "raw_track.gpx").write_text("", encoding="utf-8")

    pipeline.run_full_pipeline(str(tmp_path / "raw_track.gpx"))

    assert bool(stubbed_pipeline.upscale_calls) is runs
    names = [name for name, _ in stubbed_pipeline]
    assert names[3] == ("Upscaling waypoint photos..." if runs else "Skipping photo upscale...")


def test_the_tracker_sends_the_stage_list_as_one_line_and_sets_the_total(capsys):
    from services.logger.progress import StepTracker

    tracker = StepTracker()
    tracker.announce([{"id": "a", "label": "Alpha"}, {"id": "b", "label": "Béta"}])
    line = capsys.readouterr().err.strip()
    assert line == 'NAVIVI_STAGES [{"id": "a", "label": "Alpha"}, {"id": "b", "label": "Béta"}]'
    tracker.stage("First...")
    assert "[1/2] First..." in capsys.readouterr().err


@pytest.mark.parametrize("force, wrong", [(False, 0), (True, 1)])
def test_the_run_is_checked_against_what_the_estimate_expected(stubbed_pipeline, tmp_path, monkeypatch, force, wrong):
    from services.render_pieces import Piece

    said = []
    monkeypatch.setattr(pipeline.logger, "info", lambda text, *args, **_k: said.append(text % args if args else text))
    monkeypatch.setattr(pipeline, "pieces", lambda _path: [Piece("leg", "1920x1080", "1", 10, False)])
    config = tmp_path / "job_config.json"
    config.write_text(json.dumps({"directory_path": str(tmp_path), "waypoints": []}), encoding="utf-8")
    pipeline.run_full_pipeline(str(config), force_regenerate=force)
    check = [s for s in said if s.startswith("Estimate check")]
    assert len(check) == 1 and ("expected, not made" in check[0]) == bool(wrong)


def test_a_prediction_that_fails_never_stops_the_render(stubbed_pipeline, tmp_path, monkeypatch):
    def boom(_path):
        raise ValueError("no")

    monkeypatch.setattr(pipeline, "pieces", boom)
    config = tmp_path / "job_config.json"
    config.write_text(json.dumps({"directory_path": str(tmp_path), "waypoints": []}), encoding="utf-8")
    assert pipeline.run_full_pipeline(str(config))["timeline_path"] == "timeline.json"
