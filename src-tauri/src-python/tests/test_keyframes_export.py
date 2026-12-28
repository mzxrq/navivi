"""What moves in the editor moves in the exported video: pictures, titles and the volume."""

import json
import subprocess
import time

import cv2
import numpy as np
import pytest
from PIL import Image

from services.localization.card_clearance import cards_during
from services.runtime_paths import ffmpeg_exe
from services.vdoprocessing import keyframes
from services.vdoprocessing.vdoexporter import VideoExporter

SIZE, FPS = (640, 360), 25.0  # a third of 1920 x 1080


@pytest.fixture
def clips(tmp_path):
    made = []
    for i, color in enumerate(("black", "blue")):
        made.append(tmp_path / f"{i}.mp4")
        subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c={color}:s=640x360:r=25:d=2",
                        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest", "-pix_fmt", "yuv420p", str(made[-1])], check=True)
    return made


@pytest.fixture
def square(tmp_path):
    Image.new("RGBA", (300, 300), (255, 0, 0, 255)).save(tmp_path / "red.png")
    return {"path": str(tmp_path / "red.png"), "start": 0.0, "end": 2.0, "x": 0, "y": 390, "width": 300, "height": 300}


def _export(clips, tmp_path, keep=None, **over):
    out = tmp_path / f"out{time.monotonic_ns()}.mp4"
    VideoExporter.concat_from_timeline(
        {"video_tracks": [{"file_path": str(c), "duration": 2.0} for c in clips], "burn_subtitles": False, **over}, str(out), keep_dir=keep)
    return out


def _frame(path, seconds):
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_FRAMES, round(seconds * cap.get(cv2.CAP_PROP_FPS)))
    _, frame = cap.read()
    cap.release()
    return frame.astype(int)


def _red_box(path, seconds):
    """(middle x, middle y, how many pixels, how red) of the red in a frame, in px of 1920 x 1080."""
    frame = _frame(path, seconds)
    ys, xs = np.nonzero((frame[..., 2] > 60) & (frame[..., 1] < 80))
    if not len(xs):
        return None
    return (xs.min() + xs.max() + 1) * 1.5, (ys.min() + ys.max() + 1) * 1.5, len(xs), int(np.median(frame[ys, xs, 2]))


ACROSS = {"position": [{"t": 0, "v": [150, 540], "ease": "steady"}, {"t": 2, "v": [1750, 540]}]}


def test_a_picture_moves_and_ends_with_its_time(clips, square, tmp_path):
    out = _export(clips, tmp_path, overlays=[{**square, "keys": ACROSS}])
    for at in (0.0, 1.0, 1.8):
        x, y, n, red = _red_box(out, at)
        assert x == pytest.approx(150 + 800 * at, abs=8) and y == pytest.approx(540, abs=5)
        assert n == pytest.approx(100 * 100, rel=0.05) and red > 230
    assert _red_box(out, 2.2) is None


def test_it_goes_on_moving_over_the_next_clip(clips, square, tmp_path):
    keys = {"position": [{"t": 0, "v": [150, 540], "ease": "steady"}, {"t": 2, "v": [1750, 540]}]}
    out = _export(clips, tmp_path, overlays=[{**square, "start": 1.0, "end": 3.0, "keys": keys}])
    for at in (1.4, 2.0, 2.6):
        assert _red_box(out, at)[0] == pytest.approx(150 + 800 * (at - 1), abs=8)


def test_size_rotation_opacity_and_pop(clips, square, tmp_path):
    grown = _export(clips, tmp_path, overlays=[{**square, "keys": {"size": [{"t": 0, "v": [1], "ease": "steady"}, {"t": 2, "v": [3]}]}}])
    assert _red_box(grown, 1.0)[2] == pytest.approx(150 * 200, rel=0.04)  # its left part is off the screen
    turned = _export(clips, tmp_path, overlays=[{**square, "x": 800, "rotation": 45}])
    x, y, n, _ = _red_box(turned, 1.0)
    assert (x, y) == (pytest.approx(950, abs=5), pytest.approx(540, abs=5)) and n == pytest.approx(10000, rel=0.05)
    assert _frame(turned, 1.0)[180 - 65, 316].argmax() == 2  # a corner points up
    faded = _export(clips, tmp_path, overlays=[{**square, "x": 800, "keys": {"opacity": [{"t": 0, "v": [0.5]}]}}])
    assert _red_box(faded, 1.0)[3] == pytest.approx(127, abs=12)
    popped = _export(clips, tmp_path, overlays=[{**square, "x": 800, "animIn": "pop"}])
    assert _red_box(popped, 0.04)[2] < 9000 < 10300 < _red_box(popped, 0.32)[2]


def test_a_smooth_edge_has_no_dark_rim(tmp_path, square):
    Image.new("RGBA", (300, 300), (255, 255, 255, 255)).save(square["path"])
    item = {**square, "x": 800, "rotation": 30}
    made = keyframes.as_clips({"overlays": [item]}, SIZE, FPS, tmp_path)["overlays"][0]
    raw = subprocess.run([ffmpeg_exe(), "-loglevel", "error", "-i", made["path"], "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
                         capture_output=True, check=True).stdout
    pixels = np.frombuffer(raw, np.uint8).reshape(-1, 4)
    edge = pixels[(pixels[:, 3] > 20) & (pixels[:, 3] < 235)]
    assert len(edge) > 50 and edge[:, :3].min() > 245


TITLE = {"start": 0.0, "end": 2.0, "title": {"text": "■■", "style": {"color": "#FF0000", "font_size": 200, "outline_width": 0, "shadow": 0}, "animation": "none"},
         "subtitle": {"text": ""}, "anchor": [960, 540]}


def test_a_title_moves_and_is_drawn_once(clips, tmp_path):
    still = _red_box(_export(clips, tmp_path, texts=[TITLE]), 1.0)
    keys = {"position": [{"t": 0, "v": [0, 0], "ease": "steady"}, {"t": 2, "v": [600, -300]}]}
    out = _export(clips, tmp_path, texts=[{**TITLE, "keys": keys, "rest": {"size": [0.5]}}])
    x, y, n, red = _red_box(out, 1.0)
    assert x - 960 == pytest.approx((still[0] - 960) / 2 + 300, abs=8)
    assert y - 540 == pytest.approx((still[1] - 540) / 2 - 150, abs=8)
    assert n == pytest.approx(still[2] / 4, rel=0.1) and red > 225


def test_a_name_card_moves_with_its_wipe(clips, square, tmp_path):
    picture = {"path": square["path"], "x": 810, "y": 390, "width": 300, "height": 300, "text": "Cave", "anim": "wipe"}
    item = {"start": 0.0, "end": 2.0, "title": {"text": "Cave"}, "subtitle": {"text": ""}, "picture": picture, "anchor": [960, 540], "rest": {"position": [300, 0]}}
    out = _export(clips, tmp_path, texts=[item])
    assert _red_box(out, 1.5)[0] == pytest.approx(1260, abs=6)
    x, _, n, _ = _red_box(out, 0.12)
    assert n < 7000 and x < 1240


def test_a_moving_video_and_card(clips, square, tmp_path):
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=red:s=200x200:r=30:d=3", "-pix_fmt", "yuv420p", str(tmp_path / "pip.mp4")], check=True)
    pip = {**square, "path": str(tmp_path / "pip.mp4"), "kind": "video", "trimIn": 0.5, "keys": ACROSS}
    assert _red_box(_export(clips, tmp_path, overlays=[pip]), 1.0)[0] == pytest.approx(950, abs=8)
    (tmp_path / "leg.cards.json").write_text(json.dumps({"trace": {"seconds": [0], "share": [0], "heading": [0], "window": [[0, 0]], "clip_starts": [0]}}))
    card = {**square, "kind": "card", "frame": [1920, 1080], "keys": ACROSS,
            "card": {"name": "next", "by": "none", "states": {"0": square["path"]}, "trace": str(tmp_path / "leg.cards.json"), "clipStart": 0}}
    assert _red_box(_export(clips, tmp_path, overlays=[card]), 1.0)[0] == pytest.approx(950, abs=8)


def test_subtitles_dodge_a_card_only_while_it_stays(square, tmp_path):
    (tmp_path / "leg.cards.json").write_text(json.dumps({"trace": {"seconds": [0], "share": [0], "heading": [0], "window": [[0, 0]], "clip_starts": [0]}}))
    card = {**square, "kind": "card", "frame": [1920, 1080],
            "card": {"name": "next", "by": "none", "states": {"0": square["path"]}, "trace": str(tmp_path / "leg.cards.json"), "clipStart": 0}}
    boxes = lambda over: cards_during(keyframes.as_clips({"overlays": [{**card, **over}]}, SIZE, FPS, tmp_path)["overlays"], 0, 1)
    assert boxes({"animIn": "pop"}) == boxes({}) == [(0, 390, 300, 300)]
    assert boxes({"keys": ACROSS}) == []


def test_nothing_moving_changes_nothing(square, tmp_path):
    timeline = {"overlays": [square, {**square, "animIn": "fade"}], "texts": [TITLE]}
    assert keyframes.as_clips(timeline, SIZE, FPS, tmp_path) is timeline


def test_what_can_not_be_drawn_is_left_out_with_a_warning(clips, square, tmp_path, capsys):
    out = _export(clips, tmp_path, overlays=[{**square, "path": str(tmp_path / "gone.png"), "keys": ACROSS}, {**square, "keys": ACROSS}])
    assert _red_box(out, 1.0)[0] == pytest.approx(950, abs=8)
    assert "gone.png" in capsys.readouterr().err


def test_the_clips_are_kept_for_the_next_export(clips, square, tmp_path, monkeypatch):
    keep = tmp_path / "keep"
    _export(clips, tmp_path, keep, overlays=[{**square, "keys": ACROSS}])
    before = {p.name: p.stat().st_mtime_ns for p in keep.iterdir()}
    assert len(before) == 3  # two clips and what moves over the first
    _export(clips, tmp_path, keep, overlays=[{**square, "keys": ACROSS}])
    assert {p.name for p in keep.iterdir()} == set(before)
    Image.new("RGBA", (300, 300), (255, 0, 9, 255)).save(square["path"])
    _export(clips, tmp_path, keep, overlays=[{**square, "keys": ACROSS}])
    assert len({p.name for p in keep.glob("*.mov")}) == 2


def _loudness(path, start, seconds=0.2):
    raw = subprocess.run([ffmpeg_exe(), "-loglevel", "error", "-ss", str(start), "-t", str(seconds), "-i", str(path), "-ac", "1", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return float(np.sqrt(np.mean(np.frombuffer(raw, np.int16).astype(float) ** 2)))


@pytest.mark.parametrize("where", ["sounds", "music"])
def test_the_volume_follows_its_points(clips, tmp_path, where):
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=440:d=4", "-ac", "2", str(tmp_path / "tone.wav")], check=True)
    # Starts at 0.5 s; full until 1 s, half at 2 s, silent from 3 s.
    keys = [{"t": 1, "v": [1], "ease": "steady"}, {"t": 2, "v": [0.5]}, {"t": 3, "v": [0]}]
    sound = {"path": str(tmp_path / "tone.wav"), "start": 0.5, "trimIn": 0, "length": 3.4, "volume": 0.0}
    out = _export(clips, tmp_path, **{where: [{**sound, "volumeKeys": keys}]})
    full = _loudness(out, 0.7)
    assert _loudness(out, 0.1) < full * 0.01
    assert _loudness(out, 1.4) == pytest.approx(full * 0.75, rel=0.06)
    assert _loudness(out, 1.9) == pytest.approx(full * 0.5, rel=0.08)
    assert _loudness(out, 2.4) == pytest.approx(full * 0.25, rel=0.12)
    assert _loudness(out, 3.3) < full * 0.01


def test_a_drawn_curve_and_a_jump_in_the_volume():
    curve = keyframes.volume_filter({"volumeKeys": [{"t": 0, "v": [0], "ease": [0.42, 0, 0.58, 1]}, {"t": 2, "v": [1], "ease": "jump"}, {"t": 3, "v": [0.2]}]}, 1.0)
    done = subprocess.run([ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi", "-i", "aevalsrc=1:s=44100:d=4", "-af", curve, "-f", "f32le", "-"], capture_output=True, check=True)
    heard = np.frombuffer(done.stdout, np.float32)
    full = heard[int(2.5 * 44100)]
    assert heard[int(0.5 * 44100)] / full == pytest.approx(0.129, abs=0.05)
    assert heard[int(1.5 * 44100)] / full == pytest.approx(0.871, abs=0.05)
    assert heard[int(3.5 * 44100)] / full == pytest.approx(0.2, abs=0.01)
    assert keyframes.volume_filter({"volume": 0.3}, 1.0) == "volume=0.300"


@pytest.mark.parametrize("where", ["sounds", "music"])
def test_many_volume_points_do_not_silence_the_sound(clips, tmp_path, where):
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=440:d=4", "-ac", "2", str(tmp_path / "tone.wav")], check=True)
    keys = [{"t": i * 0.02, "v": [i % 2], "ease": [0.3, 0.1, 0.6, 1.2]} for i in range(180)] + [{"t": 3.6, "v": [1]}]
    out = _export(clips, tmp_path, **{where: [{"path": str(tmp_path / "tone.wav"), "start": 0, "trimIn": 0, "length": 4, "volumeKeys": keys}]})
    assert _loudness(out, 3.7) > 1000
    assert 300 < _loudness(out, 1.0, 1.0) < _loudness(out, 3.7)


def test_a_moving_title_is_over_the_subtitles_as_in_the_preview(clips, tmp_path):
    cue = {"start": 0.0, "end": 2.0, "text": "■■■■■■■■■■■■■■", "style": {"color": "#00FF00", "font_size": 90, "outline_width": 0, "shadow": 0}}
    item = {**TITLE, "position": "bottom", "anchor": [960, 960], "keys": {"opacity": [{"t": 0, "v": [1]}]}}
    red = lambda out: int(((_frame(out, 1.0)[..., 2] > 150) & (_frame(out, 1.0)[..., 1] < 90)).sum())
    alone = red(_export(clips, tmp_path, texts=[item]))
    together = red(_export(clips, tmp_path, texts=[item], subtitles=[cue], burn_subtitles=True))
    assert alone > 1000 and together == pytest.approx(alone, rel=0.02)


def test_a_huge_size_reads_the_video_at_its_own_size(tmp_path, square):
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=red:s=200x200:r=30:d=1", "-pix_fmt", "yuv420p", str(tmp_path / "pip.mp4")], check=True)
    item = {**square, "path": str(tmp_path / "pip.mp4"), "kind": "video", "width": 1920, "height": 1920, "end": 0.2}
    source, _ = keyframes._overlay_source(item, [keyframes.Look(960, 540, 19200, 19200, 1, 0)], 1, FPS, 0.2)
    assert source.size == (200, 200)
