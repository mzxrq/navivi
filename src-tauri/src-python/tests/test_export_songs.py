"""The export's songs: each at its own time and volume, repeated when short, under the voices."""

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


def _tone(path, hz, seconds):
    _ffmpeg("-f", "lavfi", "-i", f"sine=f={hz}:d={seconds}:r=44100", path)
    return path


def _levels(path, hz):
    """How loud `hz` is in each half second, in dB (-120: not there)."""
    pcm = np.frombuffer(_ffmpeg("-i", path, "-af", "aresample=async=1:first_pts=0", "-ac", 1, "-ar", RATE, "-f", "f32le", "-"), np.float32)
    half = pcm[: len(pcm) // (RATE // 2) * (RATE // 2)].reshape(-1, RATE // 2)[:, 400:-400]
    wave = np.exp(-2j * np.pi * hz * np.arange(half.shape[1]) / RATE) * np.hanning(half.shape[1])
    return 20 * np.log10(np.abs(half @ wave) / half.shape[1] + 1e-6)


def _heard(path, hz):
    return [i / 2 for i, db in enumerate(_levels(path, hz)) if db > -60]


def _export(tmp_path, clip, music, sounds=(), name="out.mp4"):
    out = tmp_path / name
    track = {"file_path": str(clip), "duration": 6, "trim_in": 0, "trim_out": 6}
    VideoExporter.concat_from_timeline({"video_tracks": [track], "sounds": list(sounds), "music": music}, str(out))
    return out


def _song(path, start, length, volume=0.5, **more):
    return {"path": str(path), "start": start, "trimIn": 0, "length": length, "volume": volume, **more}


def test_two_songs_each_at_their_own_time(tmp_path, clip):
    a, b = _tone(tmp_path / "a.wav", 440, 10), _tone(tmp_path / "b.wav", 880, 10)
    out = _export(tmp_path, clip, [_song(a, 0, 2), _song(b, 3, 2)])
    assert _heard(out, 440) == [0, 0.5, 1, 1.5]
    assert _heard(out, 880) == [3, 3.5, 4, 4.5]


def test_songs_and_sounds_fade_as_the_preview_plays_them(tmp_path, clip):
    song, voice = _tone(tmp_path / "a.wav", 440, 10), _tone(tmp_path / "b.wav", 880, 4)
    music = [_song(song, 0, 6, fadeIn=[0, 2], fadeOut=[4, 2])]
    said = [{"path": str(voice), "start": 1, "trimIn": 0, "length": 4, "volume": 0.5, "fadeIn": [1, 2], "fadeOut": [4, 1]}]
    out = _export(tmp_path, clip, music, said)
    full = _export(tmp_path, clip, [_song(song, 0, 6)], [{k: v for k, v in said[0].items() if not k.startswith("fade")}], "full.mp4")
    quieter = {hz: _levels(out, hz) - _levels(full, hz) for hz in (440, 880)}
    level = {440: lambda t: min(t / 2, (6 - t) / 2, 1), 880: lambda t: min((t - 1) / 2, 5 - t, 1)}
    for hz, first, last in ((440, 0, 12), (880, 2, 10)):
        for i in range(first, last):
            wanted = 20 * np.log10(level[hz](i / 2 + 0.25))
            assert quieter[hz][i] == pytest.approx(wanted, abs=1), (hz, i)


def test_a_later_part_of_a_voice_goes_on_with_its_fade(tmp_path, clip):
    voice = _tone(tmp_path / "b.wav", 880, 4)
    part = {"path": str(voice), "volume": 0.5, "length": 1}
    parts = [{**part, "start": s, "trimIn": s, **fade} for s in (0, 2) for fade in ({}, {"fadeIn": [0, 4]})]
    full, faded = (_levels(_export(tmp_path, clip, None, parts[i::2], f"{i}.mp4"), 880) for i in (0, 1))
    assert faded[4] - full[4] == pytest.approx(20 * np.log10(2.25 / 4), abs=1)


def test_a_mono_song_dips_as_much_as_a_stereo_one(tmp_path, clip):
    voice, mono, stereo = _tone(tmp_path / "v.wav", 880, 3), _tone(tmp_path / "m.wav", 440, 10), tmp_path / "s.wav"
    _ffmpeg("-i", mono, "-ac", 2, stereo)
    said = [{"path": str(voice), "start": 1, "trimIn": 0, "length": 3, "volume": 1, "role": "voice"}]
    a, b = (_levels(_export(tmp_path, clip, [_song(s, 0, 6, duck=True)], said, f"{s.stem}.mp4"), 440) for s in (mono, stereo))
    assert a[4] < a[0] - 3
    assert np.abs(a - b)[:11].max() < 0.3


def test_a_short_song_repeats(tmp_path, clip):
    _ffmpeg("-i", _tone(tmp_path / "a.wav", 440, 0.5), "-i", _tone(tmp_path / "b.wav", 880, 0.5), "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1", tmp_path / "ab.wav")
    out = _export(tmp_path, clip, [_song(tmp_path / "ab.wav", 1, 4, trimIn=0.5)])
    assert _heard(out, 880) == [1, 2, 3, 4]
    assert _heard(out, 440) == [1.5, 2.5, 3.5, 4.5]


def test_the_old_music_still_exports(tmp_path, clip):
    a = _tone(tmp_path / "a.wav", 440, 4)
    parts = [{"start": 0, "end": 2, "volume": 0.5}, {"start": 2, "end": 3, "volume": 0}, {"start": 3, "end": 4, "volume": 0.25}]
    old = _levels(_export(tmp_path, clip, {"path": str(a), "volume": 0.25, "parts": parts}, name="old.mp4"), 440)
    new = _levels(_export(tmp_path, clip, [_song(a, 0, 2), _song(a, 3, 3, 0.25, trimIn=3)], name="new.mp4"), 440)
    assert old[0] - old[-1] == pytest.approx(6, abs=0.3)  # the last part goes on to the end of the video
    assert old[4] < -60
    loud = old > -60
    assert new[loud] == pytest.approx(old[loud], abs=0.1)


def test_only_songs_that_should_dip_do(tmp_path, clip):
    a, b, voice = _tone(tmp_path / "a.wav", 440, 10), _tone(tmp_path / "b.wav", 880, 10), _tone(tmp_path / "v.wav", 1500, 1)
    out = _export(tmp_path, clip, [_song(a, 0, 6, duck=True), _song(b, 0, 6)], [_song(voice, 2, 1, 1, role="voice")])
    dips, stays = _levels(out, 440), _levels(out, 880)
    assert dips[0] - dips[5] > 6
    assert stays[0] == pytest.approx(stays[5], abs=0.5)


def test_a_missing_song_leaves_the_others(tmp_path, clip, capfd):
    a = _tone(tmp_path / "a.wav", 440, 10)
    out = _export(tmp_path, clip, [_song(tmp_path / "gone.mp3", 0, 3), _song(a, 3, 3)])
    assert _heard(out, 440) == [3, 3.5, 4, 4.5, 5, 5.5]
    warnings = [json.loads(line.split(" ", 1)[1]) for line in capfd.readouterr().err.splitlines() if line.startswith("NAVIVI_WARNING")]
    assert warnings == [{"code": "music", "detail": "gone.mp3"}]
