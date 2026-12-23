import json

import pytest

from services.vdoprocessing.videopipeline import render_from_timeline


def test_output_over_a_source_clip_is_refused(tmp_path):
    clip = tmp_path / "video" / "a.mp4"
    clip.parent.mkdir()
    clip.write_bytes(b"x" * 10)
    timeline = tmp_path / "timeline.json"
    timeline.write_text(json.dumps({"video_tracks": [{"file_path": "video/a.mp4"}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="one of the video's own clips"):
        render_from_timeline(str(timeline), str(clip))
    assert clip.read_bytes() == b"x" * 10
