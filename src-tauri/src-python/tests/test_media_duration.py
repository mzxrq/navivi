"""How long a file is, without starting ffprobe where that is not needed: listing the parts asks for some twenty files."""

import struct
import subprocess
import wave

import pytest

from services.tts.ffmpeg_tools import FFmpegManager


@pytest.fixture
def probes(monkeypatch):
    asked = []

    def run(cmd, **_options):
        asked.append(cmd[-1])
        return subprocess.CompletedProcess(cmd, 0, stdout="7.5\n", stderr="")

    monkeypatch.setattr(FFmpegManager, "resolve_ffprobe_bin", staticmethod(lambda: "ffprobe"))
    monkeypatch.setattr(subprocess, "run", run)
    return asked


def _wav(path, frames=66150, rate=44100):
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, rate, 0, "NONE", ""))
        out.writeframes(b"\0\0" * frames)
    return path


def test_a_plain_wav_says_so_itself(tmp_path, probes):
    assert FFmpegManager.get_media_duration(_wav(tmp_path / "a.wav")) == 1.5
    assert probes == []


def test_a_wav_whose_header_cannot_be_trusted_is_probed(tmp_path, probes):
    streamed = _wav(tmp_path / "streamed.wav")
    data = bytearray(streamed.read_bytes())
    data[40:44] = struct.pack("<I", 0x7FFFFFFE)  # written to a pipe: the length was never filled in
    streamed.write_bytes(data)
    other = tmp_path / "b.wav"
    other.write_bytes(b"ID3 not a wav at all")
    assert FFmpegManager.get_media_duration(streamed) == FFmpegManager.get_media_duration(other) == 7.5
    assert len(probes) == 2


def test_the_same_file_is_probed_once_and_a_new_one_again(tmp_path, probes):
    clip = tmp_path / "a.mp4"
    clip.write_bytes(b"1")
    FFmpegManager.get_media_duration(clip)
    FFmpegManager.get_media_duration(clip)
    assert len(probes) == 1
    clip.write_bytes(b"22")
    FFmpegManager.get_media_duration(clip)
    assert len(probes) == 2
