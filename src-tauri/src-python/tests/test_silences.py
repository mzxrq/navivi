"""Where a recording is quiet, for Magic cut."""

import pytest

from services.cli.audio_commands import run_audio_action
from tests.test_export_songs import _ffmpeg, clip  # noqa: F401


def _bursts(path, *more):
    tone = "aevalsrc='0.3*sin(2*PI*300*t)*(between(t,1,2)+between(t,2.5,4)+between(t,5,5.5))+0.002*sin(2*PI*90*t)':s=48000:d=6"
    _ffmpeg(*more, "-f", "lavfi", "-i", tone, path)
    return path


def _ask(path, longer=0.2):
    reply = run_audio_action("silences", {"path": str(path), "longer": longer})
    assert reply["success"], reply
    return [(round(s["start"], 1), round(s["end"], 1)) for s in reply["silences"]]


def test_the_quiet_parts_of_a_sound_and_a_video(tmp_path, clip):  # noqa: F811
    whole = [(0, 1), (2, 2.5), (4, 5), (5.5, 6)]
    assert _ask(_bursts(tmp_path / "a.wav")) == whole
    assert _ask(_bursts(tmp_path / "b.mp4", "-i", clip)) == whole
    assert _ask(tmp_path / "a.wav", 0.6) == [(0, 1), (4, 5)]


def test_no_sound_or_no_file_is_an_error(tmp_path, clip):  # noqa: F811
    for path in (clip, tmp_path / "gone.wav"):
        reply = run_audio_action("silences", {"path": str(path), "longer": 0.2})
        assert not reply["success"] and reply["error"]


def test_a_steady_sound_has_none(tmp_path):
    _ffmpeg("-f", "lavfi", "-i", "sine=f=300:d=3", tmp_path / "a.wav")
    assert _ask(tmp_path / "a.wav") == pytest.approx([])
