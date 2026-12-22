"""The short speed test: how this PC compares with the one the reference rates come from."""

import pytest

from services import render_pieces, render_timings, speed_test
from services import render_estimate as re_
from services.render_pieces import Piece


@pytest.fixture
def parts(monkeypatch):
    """Each part's seconds, without running it; a part set to None fails."""
    seconds = dict(speed_test.REFERENCE)

    def part(name):
        def run():
            if seconds[name] is None:
                raise RuntimeError("no browser")
            return seconds[name]
        return run

    monkeypatch.setattr(speed_test, "_PARTS", {name: part(name) for name in seconds})
    monkeypatch.setattr(speed_test, "pc_id", lambda: "this pc")
    return seconds


def test_a_pc_that_draws_half_as_fast_doubles_the_drawn_pieces(parts):
    parts["draw"] *= 2
    assert speed_test.scale("leg") == 1.0  # not tested yet
    assert speed_test.run()["draw"] == parts["draw"]
    assert [speed_test.scale(k) for k in ("leg", "overview", "ending")] == [2.0, 2.0, 2.0]
    assert [speed_test.scale(k) for k in ("export", "clip", "voice", "photo", "stage")] == [1.0] * 5


def test_another_pc_is_asked_again(parts, monkeypatch):
    assert not speed_test.is_done()
    speed_test.run()
    assert speed_test.is_done()
    monkeypatch.setattr(speed_test, "pc_id", lambda: "a new pc")
    assert not speed_test.is_done() and speed_test.scale("leg") == 1.0


def test_a_failed_browser_leaves_the_rest(parts):
    parts["draw"], parts["encode"] = None, parts["encode"] * 3
    result = speed_test.run()
    assert result["success"] and result["draw"] is None
    assert speed_test.scale("leg") == 1.0 and speed_test.scale("export") == pytest.approx(3)
    assert speed_test.is_done()  # it would fail again: not asked on every start


def test_the_test_keeps_the_pieces_already_timed(parts):
    render_timings.save({"pieces": {"leg|1x1": [{"units": 1, "seconds": 2}]}, "pc": {}})
    speed_test.run()
    assert render_timings.rate("leg", "1x1") == (2.0, 1)


def test_the_estimate_uses_it_only_for_pieces_never_made(parts, monkeypatch):
    monkeypatch.setattr(re_, "hardware_profile", lambda: {"gpu": None})
    monkeypatch.setattr(render_pieces, "pieces", lambda _p: [Piece("leg", "1920x1080", "1", 100, True)])
    before = re_.estimate("x")
    parts["draw"] *= 2
    speed_test.run()
    after = re_.estimate("x")
    assert before["needs_speed_test"] and not after["needs_speed_test"]
    assert after["stages"]["route"] == pytest.approx(2 * before["stages"]["route"], rel=0.05)
    monkeypatch.setattr(speed_test, "is_done", lambda: False)
    render_timings.save({**render_timings.load(), "pieces": {"leg|1920x1080": [{"units": 1, "seconds": 3}]}})
    again = re_.estimate("x")
    assert again["stages"]["route"] == pytest.approx(300, abs=30) and not again["needs_speed_test"]
