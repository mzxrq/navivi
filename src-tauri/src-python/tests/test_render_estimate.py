"""What a render costs: this PC's own speed for the pieces it makes, a range for the ones it never made."""

import pytest

from services import render_estimate as re_
from services import render_pieces, render_timings
from services.render_pieces import Piece

HD = "1920x1080"
STAGE_IDS = ("gps", "narration", "subtitles", "photos", "attractions", "route", "finish")


@pytest.fixture
def ask(monkeypatch):
    monkeypatch.setattr(re_, "hardware_profile", lambda: {"gpu": None, "cpu_cores": 12})

    def run(*found, **rates):
        monkeypatch.setattr(render_pieces, "pieces", lambda _path: list(found))
        # No time around the pieces, so the numbers below are the pieces' own.
        rows = {f"stage|{s}:{m}": [{"units": 1, "seconds": 0}] for s in STAGE_IDS for m in ("made", "idle")}
        for kind, rate in rates.items():
            rows[f"{kind}|{HD}"] = [{"units": 10, "seconds": 10 * rate}]
        render_timings.save({"pieces": rows, "pc": {}})
        return re_.estimate("job_config.json")

    return run


def leg(units, make=True, name="1", size=HD):
    return Piece("leg", size, name, units, make)


def test_a_measured_piece_uses_its_own_rate(ask):
    e = ask(leg(20), leg=3)
    assert e["low_seconds"] == e["total_seconds"] == e["high_seconds"] == 60


def test_an_unmeasured_piece_gives_a_range(ask):
    e = ask(leg(20))
    seconds = 20 * re_.REFERENCE_RATES["leg"]
    assert (e["low_seconds"], e["total_seconds"], e["high_seconds"]) == (round(seconds * 0.7), round(seconds), round(seconds * 1.5))


def test_a_kept_piece_counts_only_for_a_forced_render(ask):
    e = ask(leg(20, make=False), leg(10, name="2"), leg=3)
    assert e["total_seconds"] == 30 and e["full_seconds"] == e["full_low_seconds"] == e["full_high_seconds"] == 90
    assert e["stages"]["route"] == 30 and e["full_stages"]["route"] == 90


def test_nothing_new_when_only_the_always_made_remain(ask):
    always = [Piece(k, HD, k, 5, True) for k in ("intro", "outro", "export")]
    assert ask(*always, leg(20, make=False))["nothing_new"] is True
    assert ask(*always, leg(20))["nothing_new"] is False


def test_the_rows_add_up_to_the_total(ask):
    found = [Piece("voice", "kokoro:best", "a", 90, True), Piece("voice_start", "kokoro", "", 1, True),
             Piece("photo", "cpu", "p", 1, True), Piece("clip", "still", "c", 20, True), Piece("overview", HD, "overview", 60, True),
             Piece("ending", HD, "ending", 6, True), Piece("export", HD, "export", 200, True), leg(12)]
    e = ask(*found)
    assert sum(e["stages"].values()) == pytest.approx(e["total_seconds"], abs=1)
    assert all(e["stages"][row] > 0 for row in ("tts", "upscale", "attraction", "route", "intro", "export"))


def test_a_longer_leg_and_a_larger_frame_cost_more(ask):
    assert ask(leg(60))["total_seconds"] > 5 * ask(leg(10))["total_seconds"]
    assert ask(leg(10, size="3840x2160"))["total_seconds"] == pytest.approx(4 * ask(leg(10))["total_seconds"], abs=2)


def test_time_around_the_pieces_follows_whether_the_stage_makes_any(ask):
    ask()
    data = render_timings.load()
    data["pieces"].update({"stage|route:made": [{"units": 1, "seconds": 20}], "stage|route:idle": [{"units": 1, "seconds": 2}],
                           f"leg|{HD}": [{"units": 1, "seconds": 1}]})
    render_timings.save(data)
    assert re_.estimate("x")["stages"]["route"] == 2
    render_pieces.pieces = lambda _path: [leg(10)]
    assert re_.estimate("x")["stages"]["route"] == 30
