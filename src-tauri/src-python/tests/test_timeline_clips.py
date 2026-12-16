"""build_timeline_from_clips: the Clip list is all the timeline needs (docs/ADDON_PLAN.md Phase 3.1)."""

import json

from services.addon_sdk import Clip
from services.vdoprocessing.videopipeline.timeline_step import build_timeline_from_clips


def test_clips_are_laid_end_to_end_with_their_cues_and_texts_shifted(tmp_path):
    a = Clip("a.mp4", "route", 4.0, subtitles=[{"start": 1.0, "end": 2.0, "text": "one"}], fade_into_next_seconds=0.5)
    b = Clip("b.mp4", "attraction", 3.5, texts=[{"start": 0.0, "end": 1.0, "text": "T"}], audio_start=1.25)
    path = build_timeline_from_clips([a, b], str(tmp_path))
    data = json.loads(open(path, encoding="utf-8").read())

    assert data["total_duration_seconds"] == 7.5
    assert [t["order"] for t in data["video_tracks"]] == [0, 1]
    assert data["video_tracks"][0]["fade_into_next_seconds"] == 0.5
    assert "fade_into_next_seconds" not in data["video_tracks"][1]  # a cut records nothing
    assert data["video_tracks"][1]["audio_start"] == 1.25 and "audio_start" not in data["video_tracks"][0]
    assert data["subtitles"] == [{"start": 1.0, "end": 2.0, "text": "one"}]
    assert data["texts"] == [{"start": 4.0, "end": 5.0, "text": "T"}]  # shifted by the first clip's length


def test_no_clips_is_an_empty_timeline(tmp_path):
    data = json.loads(open(build_timeline_from_clips([], str(tmp_path)), encoding="utf-8").read())
    assert data["total_duration_seconds"] == 0 and data["video_tracks"] == []


def test_a_render_keeps_the_editor_state_beside_its_new_tracks(tmp_path):
    import json
    from services.vdoprocessing.videopipeline.timeline_step import build_timeline_from_clips

    path = tmp_path / "timeline.json"
    editor = {"version": 1, "customized": True, "segments": [{"id": "mine"}]}
    path.write_text(json.dumps({"video_tracks": [], "editor": editor}), encoding="utf-8")
    build_timeline_from_clips([], str(tmp_path))
    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["editor"] == editor
    assert written["editor_stale"] is True


def test_a_render_with_no_saved_editor_state_writes_neither_key(tmp_path):
    import json
    from services.vdoprocessing.videopipeline.timeline_step import build_timeline_from_clips

    for before in (None, "{ damaged", "[]"):
        path = tmp_path / "timeline.json"
        if before is not None:
            path.write_text(before, encoding="utf-8")
        build_timeline_from_clips([], str(tmp_path))
        written = json.loads(path.read_text(encoding="utf-8"))
        assert "editor" not in written and "editor_stale" not in written
