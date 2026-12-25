"""The export's list of sounds: each one at its own second, at its own speed, whatever the others are."""

import json
import subprocess

import numpy as np
import pytest

from services.vdoprocessing.vdoexporter import VideoExporter

RATE = 8000


def _ffmpeg(*args):
    return subprocess.run([str(VideoExporter.resolve_ffmpeg()), "-y", "-loglevel", "error", *map(str, args)], check=True, capture_output=True).stdout


@pytest.fixture
def clip(tmp_path):
    path = tmp_path / "clip.mp4"
    _ffmpeg("-f", "lavfi", "-i", "color=c=black:s=160x90:r=30:d=6", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", path)
    return path


def _beep(path, at=0.0, length=0.1):
    _ffmpeg("-f", "lavfi", "-i", f"sine=f=1000:d={length}:r=44100", "-af", f"adelay={int(at * 1000)}|{int(at * 1000)}", path)
    return path


def _onsets(path, resync):
    fix = ["-af", "aresample=async=1:first_pts=0"] if resync else []
    pcm = np.abs(np.frombuffer(_ffmpeg("-i", path, *fix, "-ac", 1, "-ar", RATE, "-f", "f32le", "-"), np.float32))
    hit = np.flatnonzero(pcm > 0.03) / RATE
    return hit[np.r_[True, np.diff(hit) > 0.3]] if len(hit) else hit


def _export(tmp_path, clip, lengths, sounds):
    out = tmp_path / "out.mp4"
    tracks = [{"file_path": str(clip), "duration": d, "trim_in": 0, "trim_out": d} for d in lengths]
    VideoExporter.concat_from_timeline({"video_tracks": tracks, "sounds": sounds}, str(out))
    return out


def _sound(path, start, length=0.1, **more):
    return {"path": str(path), "start": start, "trimIn": 0, "length": length, "volume": 1, **more}


def test_sounds_stay_on_time_over_many_clips(tmp_path, clip):
    beep = _beep(tmp_path / "beep.wav")
    starts = [i * 1.3 + 0.5 for i in range(20)]
    out = _export(tmp_path, clip, [1.3] * 20, [_sound(beep, s) for s in starts])
    for resync in (True, False):
        assert _onsets(out, resync) == pytest.approx(starts, abs=0.03)


def test_a_sound_plays_at_its_speed(tmp_path, clip):
    beep = _beep(tmp_path / "beep.wav", at=2, length=1)
    out = _export(tmp_path, clip, [4], [_sound(beep, 1, length=1.5, speed=2, role="clip")])
    assert _onsets(out, True) == pytest.approx([2], abs=0.05)


def test_a_damaged_voice_leaves_the_others(tmp_path, clip, capfd):
    good, bad = _beep(tmp_path / "beep.wav"), tmp_path / "02_leg.wav"
    bad.write_text("not a sound")
    out = _export(tmp_path, clip, [4], [_sound(p, s, role="voice") for p, s in ((good, 0.5), (bad, 1.5), (good, 2.5))])
    assert _onsets(out, True) == pytest.approx([0.5, 2.5], abs=0.03)
    warnings = [json.loads(line.split(" ", 1)[1]) for line in capfd.readouterr().err.splitlines() if line.startswith("NAVIVI_WARNING")]
    assert warnings == [{"code": "voice", "detail": "02_leg.wav"}]


def test_more_sounds_than_fit_in_one_command(tmp_path, clip, monkeypatch):
    monkeypatch.setattr(VideoExporter, "_MIX_AT_ONCE", 2, raising=False)
    beep, starts = _beep(tmp_path / "beep.wav"), [0.5, 1.5, 2.5, 3.5, 4.5]
    asked = []
    run = subprocess.run
    monkeypatch.setattr(subprocess, "run", lambda cmd, *a, **k: (asked.append(sum(str(x) == str(beep.resolve()) for x in cmd)), run(cmd, *a, **k))[1])
    out = _export(tmp_path, clip, [6], [_sound(beep, s) for s in starts])
    assert _onsets(out, True) == pytest.approx(starts, abs=0.03)
    assert max(asked) == 2


def test_surround_sound_starts_with_the_rest(tmp_path, clip):
    beep = tmp_path / "surround.wav"
    _ffmpeg("-f", "lavfi", "-i", "sine=f=1000:d=0.1:r=44100", "-af", "pan=5.1|FL=c0|FR=c0|FC=c0|LFE=c0|BL=c0|BR=c0", beep)
    out = _export(tmp_path, clip, [4], [_sound(beep, 2, role="clip")])
    assert _onsets(out, True) == pytest.approx([2], abs=0.03)


def test_a_silent_video_is_no_missing_sound(tmp_path, clip, capfd):
    _export(tmp_path, clip, [4], [_sound(clip, 0, 4, role="clip"), _sound(tmp_path / "gone.mp4", 0, 4, role="clip")])
    warnings = [json.loads(line.split(" ", 1)[1])["detail"] for line in capfd.readouterr().err.splitlines() if line.startswith("NAVIVI_WARNING")]
    assert warnings == ["gone.mp4"]
