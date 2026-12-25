import subprocess

import cv2
import numpy as np
import pytest

from services.vdoprocessing.vdoexporter import VideoExporter

FFMPEG = VideoExporter.resolve_ffmpeg()
pytestmark = pytest.mark.skipif(not FFMPEG, reason="ffmpeg not available")
KINDS = [None, "black", "slide", "wipe"]


def _clip(path, color, seconds=2.0, freq=440):
    subprocess.run([
        FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c={color}:s=320x180:r=30:d={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path),
    ], check=True)
    return path


def _frames(path):
    cap, frames = cv2.VideoCapture(str(path)), []
    while (read := cap.read())[0]:
        frames.append(read[1][:, :, ::-1])
    cap.release()
    return frames


def _at(frame, x):
    return tuple(int(v) for v in frame[90, x])


def _sound_length(path):
    raw = subprocess.run([FFMPEG, "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return len(np.frombuffer(raw, np.int16)) / 8000


@pytest.fixture
def clips(tmp_path):
    return [_clip(tmp_path / f"{c}.mp4", c) for c in ("red", "lime", "blue")]


def _export(tmp_path, clips, **first):
    out = tmp_path / "out.mp4"
    tracks = [{"file_path": str(c), "duration": 2.0, **first} for c in clips]
    VideoExporter.concat_from_timeline({"video_tracks": tracks}, str(out))
    return out


def test_two_transitions_in_a_row_both_show(tmp_path, clips):
    frames = _frames(_export(tmp_path, clips, fade_into_next_seconds=1.0))
    r, g, b = _at(frames[75], 160)
    assert 90 < r < 165 and 90 < g < 165 and b < 30
    r, g, b = _at(frames[135], 160)
    assert r < 30 and 90 < g < 165 and 90 < b < 165


def test_each_kind_halfway(tmp_path, clips):
    middle = {k: _frames(VideoExporter._transition_into(FFMPEG, clips[0], clips[1], 1.0, k, tmp_path, 1))[15] for k in KINDS}
    r, g, _ = _at(middle[None], 160)
    assert 90 < r < 165 and 90 < g < 165
    assert max(_at(middle["black"], 160)) < 25
    left, right = _at(middle["slide"], 40), _at(middle["slide"], 280)
    assert left[0] > 200 and left[1] < 50 and right[1] > 200 and right[0] < 50
    left, right = _at(middle["wipe"], 40), _at(middle["wipe"], 280)
    assert left[1] > 200 and left[0] < 50 and right[0] > 200 and right[1] < 50


def test_black_is_half_dark_a_quarter_in_and_out(tmp_path, clips):
    frames = _frames(VideoExporter._transition_into(FFMPEG, clips[0], clips[1], 1.0, "black", tmp_path, 1))
    r, g, _ = _at(frames[7], 160)
    assert 100 < r < 170 and g < 30
    r, g, _ = _at(frames[22], 160)
    assert 90 < g < 160 and r < 30


@pytest.mark.parametrize("kind", KINDS)
def test_no_length_changes(tmp_path, clips, kind):
    plain = _export(tmp_path, clips)
    cut = len(_frames(plain)), _sound_length(plain)
    joined = _export(tmp_path, clips, fade_into_next_seconds=0.8, **({"transition": kind} if kind else {}))
    assert len(_frames(joined)) == cut[0]
    assert abs(_sound_length(joined) - cut[1]) < 0.03


def test_the_new_clip_shows_after_the_transition(tmp_path, clips):
    frames = _frames(VideoExporter._transition_into(FFMPEG, clips[0], clips[1], 1.0, "slide", tmp_path, 1))
    assert _at(frames[31], 5)[1] > 200 and _at(frames[-1], 5)[1] > 200


def test_a_clip_shorter_than_the_transition(tmp_path, clips):
    short = _clip(tmp_path / "short.mp4", "lime", 0.3)
    frames = _frames(VideoExporter._transition_into(FFMPEG, clips[0], short, 1.0, None, tmp_path, 1))
    assert len(frames) == len(_frames(short))
    assert _at(frames[1], 160)[0] > 150 and _at(frames[6], 160)[1] > 200


def test_a_very_short_transition_is_a_hard_cut(tmp_path, clips):
    assert VideoExporter._transition_into(FFMPEG, clips[0], clips[1], 0.05, None, tmp_path, 1) is None


def test_a_broken_clip_is_a_hard_cut(tmp_path, clips):
    broken = tmp_path / "broken.mp4"
    broken.write_bytes(b"no video")
    tracks = [{"fade_into_next_seconds": 1.0}, {}]
    paths = [broken, clips[1]]
    assert VideoExporter._join_transitions(FFMPEG, tracks, paths, tmp_path, 30.0, lambda _: None, 0, 1) == paths
