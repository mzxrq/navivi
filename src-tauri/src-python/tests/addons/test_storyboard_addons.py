"""Storyboards found through the add-on registry (docs/ADDON_PLAN.md Phase 1.4)."""

import json

import pytest

from services.vdoprocessing import storyboard
from tests.addons.test_manifest import make

BOARD = json.loads((storyboard._BUILTIN_STYLES / "course" / "storyboard.json").read_text(encoding="utf-8"))


@pytest.fixture
def addons_dir(tmp_path, monkeypatch):
    folder = tmp_path / "Addons"
    folder.mkdir()
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(folder))
    return folder


def _board_addon(root, ident, board, folder="board"):
    path = make(root, folder, {"id": ident, "name": ident, "version": "1.0.0", "api": 1, "kind": "storyboard"})
    (path / "storyboard.json").write_text(json.dumps(board), encoding="utf-8")
    return path


def test_without_addons_the_three_styles_and_walk_for_the_rest(addons_dir):
    assert storyboard.names() == ("walk", "map", "course")
    assert [storyboard.of(s).name for s in ("walk", "map", "course", None, "nope")] == [
        "walk", "map", "course", "walk", "walk"]


def test_an_addon_with_a_builtin_id_replaces_its_storyboard(addons_dir):
    assert storyboard.of("course").cards_stay is True
    _board_addon(addons_dir, "course", {**BOARD, "cards_stay": False})

    assert storyboard.of("course").cards_stay is False
    assert storyboard.of("walk").name == "walk"


def test_an_addon_with_a_new_id_is_listed_and_readable(addons_dir):
    _board_addon(addons_dir, "slowcourse", {**BOARD, "name": "slowcourse", "arrival_slow_seconds": 9.0})

    assert storyboard.names() == ("walk", "map", "course", "slowcourse")
    assert storyboard.of("slowcourse").arrival_slow_seconds == 9.0


@pytest.mark.parametrize("change", [{"colour": 1}, {"timings": None}, {"timings": 5}])
def test_a_storyboard_that_does_not_fit_gives_the_builtin_one(addons_dir, change, caplog):
    _board_addon(addons_dir, "course", {**BOARD, **change})

    assert storyboard.of("course") == storyboard._builtin("course")
    assert "cannot be used" in caplog.text


def test_a_missing_key_gives_the_builtin_one_or_walk_for_a_new_id(addons_dir):
    broken = {k: v for k, v in BOARD.items() if k != "traced_route"}
    _board_addon(addons_dir, "course", broken, "a")
    _board_addon(addons_dir, "fresh", {**broken, "name": "fresh"}, "b")

    assert storyboard.of("course").traced_route is True
    assert storyboard.of("fresh").name == "walk"


def test_editing_the_file_is_read_again(addons_dir):
    folder = _board_addon(addons_dir, "course", {**BOARD, "cards_stay": False})
    assert storyboard.of("course").cards_stay is False

    (folder / "storyboard.json").write_text(json.dumps({**BOARD, "cards_stay": True, "name": "course"}),
                                            encoding="utf-8")
    assert storyboard.of("course").cards_stay is True


def test_an_addon_without_a_storyboard_file_leaves_the_builtin(addons_dir):
    make(addons_dir, "course", {"id": "course", "name": "c", "version": "1", "api": 1, "kind": "storyboard"})
    assert storyboard.of("course") == storyboard._builtin("course")


def test_the_documented_example_storyboard_works(addons_dir):
    from pathlib import Path
    import shutil

    example = Path(__file__).resolve().parents[4] / "docs" / "addons" / "examples" / "quiet-course"
    shutil.copytree(example, addons_dir / "quiet-course")
    assert storyboard.of("quiet-course").cards_stay is False and "quiet-course" in storyboard.names()
