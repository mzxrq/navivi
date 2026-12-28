"""An export encodes each clip once and keeps the pieces; parts start quickly and remember what they measured."""

import asyncio
import importlib
import os
import subprocess
import time

import cv2
import pytest

from services import media_facts
from services.mapfetcher import pydeck_overview
from services.projectfiles import media_facts_path
from services.runtime_paths import ffmpeg_exe
from services.vdoprocessing import export_pieces
from services.vdoprocessing.vdoexporter import VideoExporter

COLORS = {"red": (0, 0, 254), "lime": (0, 254, 0), "blue": (254, 0, 0)}


@pytest.fixture
def clips(tmp_path):
    made = []
    for color in COLORS:
        made.append(tmp_path / f"{color}.mp4")
        subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c={color}:s=320x180:r=25:d=2",
                        "-pix_fmt", "yuv420p", str(made[-1])], check=True)
    return made


def _tracks(clips, **first):
    return [{"file_path": str(c), "duration": 2.0, **(first if i == 0 else {})} for i, c in enumerate(clips)]


def _pieces(clips, tmp_path, keep, **first):
    timeline = {"video_tracks": _tracks(clips, **first)}
    work = tmp_path / f"work{time.monotonic_ns()}"
    work.mkdir()
    return export_pieces.make_pieces(ffmpeg_exe(), timeline, work, (320, 180), 25.0, lambda _f: None, keep)


@pytest.fixture
def encodes(monkeypatch):
    """How many times FFmpeg made a piece."""
    ran, run = [], subprocess.run
    monkeypatch.setattr(export_pieces.subprocess, "run",
                        lambda cmd, **k: (ran.append(cmd) if str(cmd[-1]).endswith(".partial.mp4") else None) or run(cmd, **k))
    return ran


def _middle(path):
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_FRAMES, cap.get(cv2.CAP_PROP_FRAME_COUNT) // 2)
    _, frame = cap.read()
    cap.release()
    return tuple(int(v) for v in frame[90, 160])


def test_kept_pieces_are_used_again_and_a_changed_clip_alone_is_made(clips, tmp_path, encodes):
    keep = tmp_path / "keep"
    first = _pieces(clips, tmp_path, keep, fade_into_next_seconds=0.4)
    assert len(encodes) == 3
    for piece, color in zip(first, COLORS.values()):  # in the timeline's order, though made several at once
        assert max(abs(a - b) for a, b in zip(_middle(piece), color)) < 12
    assert _pieces(clips, tmp_path, keep, fade_into_next_seconds=0.4) == first
    assert len(encodes) == 3
    os.utime(clips[2], (1, 1))
    changed = _pieces(clips, tmp_path, keep, fade_into_next_seconds=0.4)
    assert len(encodes) == 4 and changed[:2] == first[:2] and changed[2] != first[2]


def test_one_transition_encodes_every_clip_so_their_colors_match_at_the_joins(clips, tmp_path, encodes):
    _pieces(clips, tmp_path, None)
    assert encodes == []  # nothing is drawn: nothing to match
    _pieces(clips, tmp_path, None, fade_into_next_seconds=0.4)
    assert len(encodes) == 3


def test_the_export_cache_forgets_old_and_too_many_pieces_but_none_in_use(tmp_path, monkeypatch):
    monkeypatch.setattr(export_pieces, "_KEEP_BYTES", 25)
    for minutes in range(5):
        (tmp_path / f"{minutes}.mp4").write_bytes(b"x" * 10)
        os.utime(tmp_path / f"{minutes}.mp4", (time.time() - 60 * minutes,) * 2)
    os.utime(tmp_path / "1.mp4", (time.time() - 8 * 86400,) * 2)
    export_pieces._forget_old(tmp_path, [tmp_path / "4.mp4"])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["0.mp4", "2.mp4", "4.mp4"]


# What a file measures


@pytest.fixture
def new_process(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_CACHE_DIR", str(tmp_path / "cache"))

    def start():
        media_facts._known.clear()
        media_facts._new.clear()
        media_facts._read_from = None

    start()
    yield start
    start()


def test_a_file_is_measured_once_for_all_processes_until_it_changes(tmp_path, new_process):
    asked = []
    clip = tmp_path / "a.mp4"
    clip.write_bytes(b"1")
    ask = lambda: media_facts.remembered("seconds", clip, lambda: asked.append(1) or 2.5)  # noqa: E731
    assert ask() == ask() == 2.5
    media_facts.save()
    new_process()
    assert ask() == 2.5 and len(asked) == 1
    clip.write_bytes(b"22")
    ask()
    assert len(asked) == 2


def test_what_another_process_measured_meanwhile_is_kept(tmp_path, new_process):
    for name in "ab":
        (tmp_path / name).write_bytes(b"1")
        new_process()
        media_facts._read_from = media_facts_path()  # both started before either had saved
        media_facts.remembered("seconds", tmp_path / name, lambda: 1.5)
        media_facts.save()
    new_process()
    for name in "ab":
        assert media_facts.remembered("seconds", tmp_path / name, lambda: pytest.fail("measured again")) == 1.5


def test_a_file_that_said_nothing_is_asked_again_and_a_broken_memory_is_no_problem(tmp_path, new_process):
    clip = tmp_path / "a.mp4"
    clip.write_bytes(b"not a video yet")
    assert VideoExporter._video_size(clip) is None
    media_facts_path().parent.mkdir(parents=True)
    media_facts_path().write_text("{broken", encoding="utf-8")
    new_process()
    assert media_facts.remembered("size", clip, lambda: [4, 2]) == [4, 2]
    media_facts.save()
    new_process()
    assert VideoExporter._video_size(clip) == (4, 2)


# Maps and starting


@pytest.mark.parametrize("count, browsers", [(5, 1), (31, 2)])
def test_zoom_pictures_from_two_browsers_stay_in_order(monkeypatch, count, browsers):
    opened = []

    async def capture(_html, _dir, _size, views, into):
        opened.append(len(views))
        for view in views:
            await asyncio.sleep(0.002 if view < count // 2 else 0)  # the second browser is done first
            into.append(view)

    monkeypatch.setattr(pydeck_overview, "_capture_zoom_frames", capture)
    pictures = []
    asyncio.run(pydeck_overview._capture_shared("a.html", ".", (10, 10), list(range(count)), pictures))
    assert pictures == list(range(count)) and len(opened) == browsers


@pytest.mark.parametrize("package", ["services.cli", "services.vdoprocessing.videopipeline"])
def test_every_step_that_loads_late_is_there(package):
    module = importlib.import_module(package)
    assert module.__all__ and all(callable(getattr(module, name)) for name in module.__all__)
    with pytest.raises(AttributeError):
        module.no_such_step


def test_listing_the_modes_loads_no_heavy_library():
    code = "import sys, services.cli; print(sorted({'pandas', 'scipy', 'cv2'} & set(sys.modules)))"
    done = subprocess.run([os.sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "[]"


def test_a_missing_voice_is_no_estimate_for_the_start_or_the_recording_never_finds_its_plan(monkeypatch):
    from types import SimpleNamespace

    from services import draft_timeline
    from services.cli.gps_commands import _estimated_voices

    voice = SimpleNamespace(seconds=9.0)
    monkeypatch.setattr(draft_timeline, "read_course", lambda _path: SimpleNamespace(leg_voices={0: voice, 2: voice}))
    audio = {"audio_durations": [None, None, None]}
    _estimated_voices("job_config.json", audio)
    assert audio["audio_durations"] == [None, None, 9.0]
