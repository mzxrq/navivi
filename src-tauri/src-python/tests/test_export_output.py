import json
import subprocess

import pytest

from services.vdoprocessing.vdoexporter import VideoExporter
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


def test_a_hidden_clip_is_black_as_long_as_before_and_keeps_its_sound(tmp_path):
    clip = tmp_path / "red.mp4"
    voice = tmp_path / "voice.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=red:s=64x64:r=24:d=2", "-pix_fmt", "yuv420p", str(clip)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=440:d=2", str(voice)], check=True)

    def made(name, **over):
        folder = tmp_path / name
        folder.mkdir()
        track = {"file_path": str(clip), "audio_path": str(voice), "duration": 2.0, **over}
        [out] = VideoExporter._mux_all_tracks("ffmpeg", [track], folder, None, 24.0, lambda _: None, 1.0)
        frame = subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.5", "-i", str(out), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                               capture_output=True, check=True).stdout
        sound = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-vn", "-f", "s16le", "-"], capture_output=True, check=True).stdout
        length = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                                capture_output=True, text=True, check=True).stdout
        return frame, sound, float(length)

    frame, sound, length = made("as it is")
    blank, blank_sound, blank_length = made("hidden", blank=True)
    assert max(frame) > 200 and max(blank) < 5
    assert blank_sound == sound and any(sound)
    assert blank_length == pytest.approx(length, abs=0.01)
