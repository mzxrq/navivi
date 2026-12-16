import re
import subprocess

from services.vdoprocessing.vdoexporter import VideoExporter


def _ffmpeg():
    return str(VideoExporter.resolve_ffmpeg())


def _footage(tmp_path, *, sound, codec="libx264"):
    path = tmp_path / f"raw_{codec}_{sound}.mp4"
    cmd = [_ffmpeg(), "-y", "-f", "lavfi", "-i", "color=c=green:s=160x90:r=30:d=2"]
    if sound:
        cmd += ["-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:a", "aac"]
    cmd += ["-c:v", codec, "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(cmd, check=True, capture_output=True)
    return path


def _mux(tmp_path, video, index=0):
    return VideoExporter._mux_track_for_concat(
        _ffmpeg(), video, None, tmp_path, index, extra_audio=str(video), extra_volume=1.0
    )


def test_footage_keeps_its_own_sound(tmp_path):
    out = _mux(tmp_path, _footage(tmp_path, sound=True))
    log = subprocess.run([_ffmpeg(), "-i", str(out), "-af", "volumedetect", "-f", "null", "-"],
                         capture_output=True, encoding="utf-8", errors="replace").stderr
    assert float(re.search(r"max_volume: (-?[\d.]+) dB", log).group(1)) > -40


def test_footage_without_an_audio_stream_still_exports(tmp_path):
    assert _mux(tmp_path, _footage(tmp_path, sound=False)).exists()


def test_footage_in_another_codec_is_reencoded_to_h264(tmp_path):
    out = _mux(tmp_path, _footage(tmp_path, sound=True, codec="mpeg4"))
    log = subprocess.run([_ffmpeg(), "-i", str(out)], capture_output=True, encoding="utf-8", errors="replace").stderr
    assert "Video: h264" in log
