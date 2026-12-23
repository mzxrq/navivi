"""One rule for a walk's color (shared with src/utils/walkColor.ts), and what a new color makes again."""

import json
from pathlib import Path

import pytest

from services.vdoprocessing.route2vdo import _leg_fingerprint_parts, input_hash, leg_changed_parts
from services.vdoprocessing.videopipeline.helpers import walk_color

CASES = json.loads((Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "walk_colors.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_walk_color(case):
    assert walk_color(case["settings"], case["stop"]) == case["color"]


def test_the_mode_can_be_given():
    settings = {"mode_line_colors": {"driving": [4, 5, 6]}}
    assert walk_color(settings, {}, "driving") == [4, 5, 6]


def test_the_leg_gets_its_stops_and_modes_color():
    from types import SimpleNamespace

    from services.vdoprocessing.videopipeline.leg_sequence import _leg_timing_fields

    narration = SimpleNamespace(total_time=5.0, start_cue_seconds=None, piece_start_cues=None, arrival_wait_seconds=None)
    settings = {"line_color": [1, 2, 3], "mode_line_colors": {"driving": [4, 5, 6]}}
    color = lambda pos, mode: _leg_timing_fields(  # noqa: E731
        SimpleNamespace(start_pos=pos, mode=mode), narration, ([],) * 4, [{"lineColor": [7, 8, 9]}, {}], settings)["line_color"]
    assert [color(0, "driving"), color(1, "driving"), color(1, "walking"), color(5, "walking")] == [
        [7, 8, 9], [4, 5, 6], [1, 2, 3], [1, 2, 3]]


def test_the_stored_part_is_the_colors_hash():
    parts = _leg_fingerprint_parts([], "", {"walker_color": [1, 2, 3]})
    assert parts["kw.walker_color"] == input_hash([1, 2, 3])


def test_a_new_color_makes_a_walk_out_of_date():
    old = {"route_inputs": "a", "render_version": "43", "kw.walker_color": input_hash([1, 2, 3])}
    assert leg_changed_parts({**old, "kw.walker_color": input_hash([9, 9, 9])}, old) == ["kw.walker_color"]
    assert leg_changed_parts(dict(old), old) == []


def test_a_walk_recorded_before_colors_were_noted_stays():
    old = {"route_inputs": "a", "render_version": "43"}
    assert leg_changed_parts({**old, "kw.walker_color": "x"}, old) == []
