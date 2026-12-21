import json
from pathlib import Path

import pytest

from services.photoboard.model import board_key, layers_json, read_board

CASES = json.loads((Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "photo_board.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_read_board(case):
    assert layers_json(read_board(case["settings"])) == case["expected"]


def test_board_key_is_stable_and_follows_settings():
    assert board_key({}) == board_key({"photo_board": {"layers": {"photos": {"in": "pop"}}}})
    assert board_key({}) != board_key({"photo_board": {"layers": {"photos": {"in": "drop"}}}})
