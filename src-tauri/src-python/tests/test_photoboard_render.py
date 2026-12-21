import hashlib
import json
import shutil
import subprocess

import numpy as np
import pytest
from PIL import Image

from services import tuning
from services.photoboard.model import board_key
from services.photoboard.render import write_photo_board
from services.photoboard.spec import board_spec

needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
SIZE, FPS = (320, 180), 10


def project(tmp_path, settings=None, subtitle=""):
    img = tmp_path / "p.png"
    Image.new("RGB", (40, 30), (120, 160, 90)).save(img)
    stops = [{"label": f"s{i}", "lat": 34.0 + i * 0.01, "lng": 135.0, "popup_image": str(img)} for i in range(2)]
    cfg = tmp_path / "job_config.json"
    cfg.write_text(json.dumps({
        "project_name": "p", "directory_path": str(tmp_path), "waypoints": stops, "video_title": "T", "video_subtitle": subtitle,
        "settings": {"outro_style": "scrapbook", "outro_route_info": False, **(settings or {})},
    }), encoding="utf-8")
    return cfg


def frames_of(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    size = SIZE[0] * SIZE[1] * 3
    return [raw[i:i + size] for i in range(0, len(raw), size)]


def test_a_layer_change_changes_the_key():
    assert board_key({}) == board_key({"photo_board": {}})
    assert board_key({}) != board_key({"photo_board": {"layers": {"photos": {"duration": 1.0}}}})


def test_the_stamp_says_what_the_clip_says(tmp_path, monkeypatch):
    from services.vdoprocessing import outrocard

    seen = []
    real = outrocard.scrapbook_pieces
    monkeypatch.setattr(outrocard, "scrapbook_pieces", lambda title, *a, **k: seen.append(title) or real(title, *a, **k))
    board_spec(project(tmp_path, subtitle="Sub"), SIZE)
    board_spec(project(tmp_path), SIZE)
    assert seen[0].startswith("Sub") and "Sub" not in seen[1]  # subtitle, else title: as generate_outro_clip


@needs_ffmpeg
def test_legacy_clip_is_as_long_as_today_and_footer_has_no_tail(tmp_path):
    cfg = project(tmp_path, {"photo_board": {"layers": {"powered_by": {"place": "footer"}}}})
    spec = board_spec(cfg, SIZE)
    out = tmp_path / "o.mp4"
    assert write_photo_board(spec, out, FPS)
    from services.vdoprocessing import outrocard

    pieces = [len(spec["pieces"]["photos"]), spec["pieces"]["trails"]]
    end = outrocard._scrapbook_timeline(pieces[0], pieces[1])[3]  # today's length
    got = frames_of(out)
    assert abs(len(got) - round(end * FPS)) <= 1


@needs_ffmpeg
def test_centre_appends_the_logo_doors_and_a_render_is_repeatable(tmp_path):
    spec = board_spec(project(tmp_path), SIZE)
    card = np.full((SIZE[1], SIZE[0], 3), 255, np.float32)
    runs = []
    for name in ("a.mp4", "b.mp4"):
        assert write_photo_board(spec, tmp_path / name, FPS, card)
        runs.append(frames_of(tmp_path / name))
    plain = tmp_path / "plain.mp4"
    assert write_photo_board(spec, plain, FPS)
    tail = round(tuning.OUTRO_LOGO_FADE_SECONDS * FPS) + round(tuning.OUTRO_LOGO_HOLD_SECONDS * FPS)
    assert len(runs[0]) == len(frames_of(plain)) + tail
    pick = lambda fr: [hashlib.sha1(fr[i]).hexdigest() for i in (0, len(fr) // 2, -1)]  # noqa: E731
    assert pick(runs[0]) == pick(runs[1])
    assert np.frombuffer(runs[0][-1], np.uint8).mean() > 250  # ends on the card
    # the hard cut: the last board frame still shows the pile, not bare paper
    last_board, paper = frames_of(plain)[-1], frames_of(plain)[0]
    assert np.abs(np.frombuffer(last_board, np.int16) - np.frombuffer(paper, np.int16)).mean() > 3


@needs_ffmpeg
def test_a_browser_fault_is_an_error_not_a_hang(tmp_path, monkeypatch):
    import services.photoboard.render as render

    def boom(spec, fps):
        raise RuntimeError("no chromium")
        yield  # pragma: no cover

    monkeypatch.setattr(render, "_board_frames", boom)
    assert write_photo_board(board_spec(project(tmp_path), SIZE), tmp_path / "o.mp4", FPS) is False


def _write_board(tmp_path, monkeypatch, settings=None, force=False, delete_clip=False):
    from services.vdoprocessing import outrocard

    calls = []

    def fake(spec, out, fps, end_card):
        calls.append(spec)
        out.write_bytes(b"clip")
        return True

    monkeypatch.setattr("services.photoboard.render.write_photo_board", fake)
    img = tmp_path / "p.png"
    Image.new("RGB", (40, 30), (120, 160, 90)).save(img)
    wps = [{"label": "a", "lat": 34.0, "lng": 135.0, "popup_image": str(img)}]
    final = tmp_path / "99_outro.mp4"
    if delete_clip:
        final.unlink()
    outrocard.generate_outro_clip(
        str(tmp_path), "p", wps, style="scrapbook", size=SIZE, settings=settings, force=force)
    return calls


def test_an_unchanged_ending_is_not_rendered_again(tmp_path, monkeypatch):
    assert len(_write_board(tmp_path, monkeypatch)) == 1
    assert len(_write_board(tmp_path, monkeypatch)) == 0  # same inputs: reused
    assert (tmp_path / "99_outro.mp4").read_bytes() == b"clip"
    assert len(_write_board(tmp_path, monkeypatch, {"photo_board": {"layers": {"stamp": {"duration": 1.0}}}})) == 1
    assert len(_write_board(tmp_path, monkeypatch, {"photo_board": {"layers": {"stamp": {"duration": 1.0}}}}, force=True)) == 1


def test_a_reused_ending_stays_reusable_and_a_forced_one_drops_the_old_key(tmp_path, monkeypatch):
    _write_board(tmp_path, monkeypatch)
    assert len(_write_board(tmp_path, monkeypatch)) == 0
    assert len(_write_board(tmp_path, monkeypatch)) == 0  # the reuse kept its key
    _write_board(tmp_path, monkeypatch, {"photo_board": {"layers": {"stamp": {"duration": 1.0}}}}, force=True)
    assert len(_write_board(tmp_path, monkeypatch)) == 1  # the old key no longer vouches for the forced clip


def test_a_missing_clip_is_rendered_again(tmp_path, monkeypatch):
    _write_board(tmp_path, monkeypatch)
    assert len(_write_board(tmp_path, monkeypatch, delete_clip=True)) == 1


def test_another_style_in_between_forces_a_new_board(tmp_path, monkeypatch):
    from services.vdoprocessing import outrocard

    assert len(_write_board(tmp_path, monkeypatch)) == 1
    monkeypatch.setattr(outrocard, "_write_scroll_clip", lambda page, out, fps, size, hold: out.write_bytes(b"scroll") or True)
    monkeypatch.setattr(outrocard, "_build_scroll_page", lambda *a, **k: None)
    outrocard.generate_outro_clip(str(tmp_path), "p", [{"popup_image": "x"}], style="scroll", size=SIZE)
    assert (tmp_path / "99_outro.mp4").read_bytes() == b"scroll" and not (tmp_path / "99_outro.board.key").exists()
    assert len(_write_board(tmp_path, monkeypatch)) == 1  # not the scroll clip copied back
    assert (tmp_path / "99_outro.mp4").read_bytes() == b"clip"


def test_a_failed_swap_leaves_no_matching_key(tmp_path, monkeypatch):
    from services.vdoprocessing import outrocard

    _write_board(tmp_path, monkeypatch)
    real = outrocard.replace_into

    def boom(src, dst):
        raise OSError("locked")

    monkeypatch.setattr(outrocard, "replace_into", boom)
    settings = {"photo_board": {"layers": {"stamp": {"duration": 2.0}}}}
    assert len(_write_board(tmp_path, monkeypatch, settings)) == 1
    monkeypatch.setattr(outrocard, "replace_into", real)
    assert not (tmp_path / "99_outro.board.key").exists()
    assert len(_write_board(tmp_path, monkeypatch, settings)) == 1  # the old clip is not taken for the new inputs
