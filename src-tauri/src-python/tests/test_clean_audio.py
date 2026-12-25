"""Noise reduction: a cleaned copy beside the recording, heard by the preview and the export."""

import json

import numpy as np
import pytest

from services.cli.audio_commands import run_audio_action
from services.vdoprocessing import clean_audio
from services.vdoprocessing.clean_audio import cleaned
from services.vdoprocessing.videopipeline.pipeline import render_from_timeline
from tests.test_export_songs import _ffmpeg, _levels, clip  # noqa: F401

RATE = 48000
NOISE = "anoisesrc=c=brown:a=0.05:s=1:r=48000:d=6"


def _voice(path, noise=True, more=()):
    """Speech-like bursts in seconds 1-2 and 3-4, the rest a pause."""
    words = "aevalsrc='0.2*(sin(2*PI*300*t)+0.6*sin(2*PI*900*t)+0.4*sin(2*PI*1800*t))*(between(t,1,2)+between(t,3,4))':s=48000:d=6"
    inputs = ["-f", "lavfi", "-i", words, "-f", "lavfi", "-i", NOISE if noise else "anullsrc=r=48000:d=6"]
    _ffmpeg(*more, *inputs, "-filter_complex", f"[{len(more) // 2}:a][{len(more) // 2 + 1}:a]amix=2:normalize=0[a]", "-map", "[a]", *(["-map", "0:v", "-t", 6] if more else []), path)
    return path


def _loud(path, start, end):
    pcm = np.frombuffer(_ffmpeg("-i", path, "-ac", 1, "-ar", RATE, "-f", "f32le", "-"), np.float32)
    part = pcm[int(start * RATE):int(end * RATE)]
    return 20 * np.log10(np.sqrt(np.mean(part**2)) + 1e-9), len(pcm) / RATE


def test_the_noise_goes_and_the_words_stay(tmp_path):
    source = _voice(tmp_path / "note.wav")
    reply = run_audio_action("clean_audio", {"project": str(tmp_path), "sources": ["note.wav"]})
    assert reply["success"], reply
    path = reply["files"]["note.wav"]
    assert path.startswith(".navivi/clean_audio/note-")
    clean = tmp_path / path
    for start in (0.2, 2.2, 4.3):
        assert _loud(source, start, start + 0.7)[0] - _loud(clean, start, start + 0.7)[0] > 5
    for start in (1.1, 3.1):
        assert _loud(clean, start, start + 0.8)[0] == pytest.approx(_loud(source, start, start + 0.8)[0], abs=0.5)
    assert _loud(clean, 0, 1)[1] == pytest.approx(6, abs=0.01)


def test_the_words_do_not_move(tmp_path):
    source = tmp_path / "note.wav"  # noise, whose place shows to the sample
    _ffmpeg("-f", "lavfi", "-i", "anoisesrc=c=white:a=0.3:s=2:r=48000:d=6", "-af", "volume='between(t,1,2)+between(t,3,4)':eval=frame", source)
    a, b = (np.frombuffer(_ffmpeg("-i", p, "-ac", 1, "-f", "f32le", "-"), np.float32) for p in (source, cleaned(tmp_path, source)))
    assert len(a) == len(b)
    match = np.fft.irfft(np.fft.rfft(b, 2 * len(a)) * np.conj(np.fft.rfft(a, 2 * len(a))))
    assert int(np.argmax(match)) == 0


def test_a_video_is_cleaned_too_and_a_second_time_costs_nothing(tmp_path, clip):  # noqa: F811
    source = _voice(tmp_path / "walk.mp4", more=("-i", clip))
    first = cleaned(tmp_path, source)
    made = first.stat().st_mtime_ns
    assert cleaned(tmp_path, source) == first and first.stat().st_mtime_ns == made
    assert _loud(source, 0.2, 0.9)[0] - _loud(first, 0.2, 0.9)[0] > 5


def test_a_replaced_recording_gets_a_new_one(tmp_path):
    source = _voice(tmp_path / "note.wav")
    first = cleaned(tmp_path, source)
    _voice(source, noise=False)
    assert cleaned(tmp_path, source) != first


def test_one_bad_file_does_not_stop_the_others(tmp_path, clip):  # noqa: F811
    _voice(tmp_path / "note.wav")
    _ffmpeg("-f", "lavfi", "-i", "anullsrc=r=48000:d=2", tmp_path / "quiet.wav")
    (tmp_path / "broken.wav").write_bytes(b"no sound")
    reply = run_audio_action("clean_audio", {"project": str(tmp_path), "sources": ["gone.wav", "clip.mp4", "broken.wav", "quiet.wav", "note.wav"]})
    assert reply["success"]
    assert sorted(reply["files"]) == ["note.wav", "quiet.wav"]
    assert sorted(reply["errors"]) == ["broken.wav", "clip.mp4", "gone.wav"] and all(reply["errors"].values())
    assert not list(tmp_path.glob(".navivi/clean_audio/*.part*"))


def _export(tmp_path, clip, **sound):  # noqa: F811
    track = {"file_path": str(clip), "duration": 6, "trim_in": 0, "trim_out": 6}
    item = {"path": "note.wav", "start": 0, "trimIn": 0, "length": 6, "volume": 1, **sound}
    (tmp_path / "timeline.json").write_text(json.dumps({"video_tracks": [track], "sounds": [item]}), encoding="utf-8")
    out = tmp_path / f"out{len(sound)}.mp4"
    render_from_timeline(str(tmp_path / "timeline.json"), str(out))
    return out


def test_the_export_makes_the_cleaned_file_itself(tmp_path, clip, capfd):  # noqa: F811
    _voice(tmp_path / "note.wav")
    plain, clean = _export(tmp_path, clip), _export(tmp_path, clip, clean=True)
    assert _loud(plain, 0.2, 0.9)[0] - _loud(clean, 0.2, 0.9)[0] > 5
    assert "NAVIVI_WARNING" not in capfd.readouterr().err


def test_the_export_plays_the_recording_with_a_warning_when_it_cannot_be_cleaned(tmp_path, clip, capfd, monkeypatch):  # noqa: F811
    _voice(tmp_path / "note.wav")

    def fail(*_):
        raise RuntimeError("no room")

    monkeypatch.setattr("services.vdoprocessing.clean_audio.cleaned", fail)
    out = _export(tmp_path, clip, clean=True)
    assert max(_levels(out, 300)) > -40
    warnings = [x for x in capfd.readouterr().err.splitlines() if x.startswith("NAVIVI_WARNING")]
    assert len(warnings) == 1 and '"noise"' in warnings[0] and "note.wav" in warnings[0]


def test_two_at_once_do_not_disturb_each_other(tmp_path, monkeypatch):
    source = _voice(tmp_path / "note.wav")
    run, inner = clean_audio.subprocess.run, []

    def meanwhile(cmd, **kwargs):
        done = run(cmd, **kwargs)
        if not inner:
            inner.append(None)
            inner[0] = cleaned(tmp_path, source)
        return done

    monkeypatch.setattr(clean_audio.subprocess, "run", meanwhile)
    assert cleaned(tmp_path, source) == inner[0]
    assert list(inner[0].parent.iterdir()) == [inner[0]]
