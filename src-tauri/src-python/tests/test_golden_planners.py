"""The whole timeline.json and tour scripts for a small made-up project, compared to tests/golden/."""

import json

import pytest

from services.localization.overview_script import build_tour_script
from services.vdoprocessing.videopipeline import timeline_step
from tests.golden import check_text
from tests.test_course_script import _island_course


def _dump(value):
    return json.dumps(value, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _portable(value, root):
    """Machine paths -> <project>/..., so the golden is the same everywhere."""
    if isinstance(value, dict):
        return {k: _portable(v, root) for k, v in value.items()}
    if isinstance(value, list):
        return [_portable(v, root) for v in value]
    if isinstance(value, str) and root in value.replace("\\", "/"):
        return value.replace("\\", "/").replace(root, "<project>")
    return value


def test_the_timeline_is_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(timeline_step, "_duration", lambda p: 10.0 if p else 0.0)
    waypoints = [{"id": "a", "label": "起点"}, {"id": "b", "label": "神社"}, {"id": "c", "label": "終点"}]
    (tmp_path / "job_config.json").write_text(json.dumps({"waypoints": waypoints}), encoding="utf-8")

    def make(name, text="x"):
        path = tmp_path / "assets" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return str(path)

    intro, overview = make("video/00_intro.mp4"), make("video/01_overview.mp4")
    legs = [make("video/02_waypoint_01_b.mp4"), make("video/02_waypoint_02_c.mp4")]
    attractions = [make("video/04_attraction_01_b.mp4")]
    outro = make("video/99_outro.mp4")
    voice = make("audio/leg.wav")
    srt = make("subtitles/leg.srt", "1\n00:00:00,500 --> 00:00:02,000\n神社へ向かいます。\n")
    videos = [intro, overview, *legs]

    from tests.timeline_helpers import timeline_of

    path = timeline_of(
        video_paths=videos, attraction_videos=attractions, final_videos=[*videos, *attractions, outro],
        audio_paths=[voice], subtitle_paths=[srt], project_dir=str(tmp_path), attraction_fade_seconds=0.5,
    )

    with open(path, encoding="utf-8") as f:
        text = _dump(_portable(json.load(f), tmp_path.as_posix()))
    assert ":\\" not in text and "Temp" not in text
    check_text("timeline.json", text)


@pytest.mark.parametrize("style", ["walk", "course"])
def test_the_tour_script_is_unchanged(style):
    project, cache = _island_course()
    if style == "walk":
        del project["settings"]["overview_style"]

    script, report = build_tour_script(project, cache)

    check_text(f"script_{style}.txt", f"{script}\n{_dump(report)}")
