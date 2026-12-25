"""Two parts of a video are made by two processes at the same time: neither loses what the other wrote."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from services.projectfiles import locked

SRC = Path(__file__).parents[1]


def _both(code: str, tmp_path, *names):
    env = {**os.environ, "NAVIVI_TIMINGS_FILE": str(tmp_path / "timings.json"), "PYTHONPATH": str(SRC)}
    runs = [subprocess.Popen([sys.executable, "-c", code, str(tmp_path), name], cwd=SRC, env=env) for name in names]
    assert [run.wait(60) for run in runs] == [0] * len(names)


def test_render_times_of_two_processes_are_all_kept(tmp_path):
    _both("import sys\nfrom services import render_timings as t\n"
          "for i in range(20):\n    with t.piece('clip', sys.argv[2]) as p: p.units = 1", tmp_path, "a", "b")
    pieces = json.loads((tmp_path / "timings.json").read_text(encoding="utf-8"))["pieces"]
    assert {k: len(v) for k, v in pieces.items()} == {"clip|a": 20, "clip|b": 20}


def test_what_two_processes_remember_of_their_clips_is_all_kept(tmp_path):
    _both("import sys\nfrom pathlib import Path\nfrom services.vdoprocessing.videopipeline import clip_cache as c\n"
          "for i in range(20): c.remember(Path(sys.argv[1]), Path(f'{sys.argv[2]}{i}.mp4'), 'k')", tmp_path, "a", "b")
    from services.vdoprocessing.videopipeline.clip_cache import _load

    assert set(_load(tmp_path)) == {f"{name}{i}.mp4" for name in "ab" for i in range(20)}


def test_a_lock_left_by_a_killed_process_is_taken_over(tmp_path):
    lock = tmp_path / ".x.json.lock"
    lock.write_text("")
    os.utime(lock, (time.time() - 60,) * 2)
    started = time.monotonic()
    with locked(tmp_path / "x.json"):
        assert lock.exists()
    assert time.monotonic() - started < 1
    assert not lock.exists()


def test_a_lock_that_is_held_only_delays(tmp_path):
    (tmp_path / ".x.json.lock").write_text("")
    started = time.monotonic()
    with locked(tmp_path / "x.json", timeout=0.3):
        pass
    assert 0.25 < time.monotonic() - started < 2
    assert (tmp_path / ".x.json.lock").exists()  # the other one's


def test_two_parts_at_once_need_memory_for_both(monkeypatch):
    from types import SimpleNamespace

    import psutil

    from services import tuning

    for gb, cores, two in ((8, 8, False), (11.9, 8, False), (15.4, 12, True), (32, 2, False)):
        monkeypatch.setattr(psutil, "virtual_memory", lambda gb=gb: SimpleNamespace(total=gb * 2**30))
        monkeypatch.setattr(os, "cpu_count", lambda cores=cores: cores)
        assert tuning.two_at_once() is two


def test_the_list_of_parts_says_when_it_was_looked_up(tmp_path):
    from services.draft_timeline import draft

    config = tmp_path / "job_config.json"
    config.write_text(json.dumps({"directory_path": str(tmp_path), "waypoints": [], "settings": {}}), encoding="utf-8")
    before = time.time()
    first, second = draft(str(config)), draft(str(config))
    assert isinstance(first["two_at_once"], bool)
    assert before <= first["at"] <= second["at"] <= time.time()
