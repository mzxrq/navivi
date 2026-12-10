import json
import shutil
import sys

from services import addons
from services.addons.registry import scan
from tests.addons.test_manifest import THEME, VOICE, make

import pytest

pytestmark = pytest.mark.usefixtures("no_built_ins")


def test_a_user_theme_replaces_a_builtin_theme(tmp_path):
    make(tmp_path / "builtin", "sunset", THEME)
    make(tmp_path / "user", "mine", {**THEME, "name": "Mine"})
    found = scan(tmp_path / "builtin", [tmp_path / "user"])
    assert found.addons["sunset"].name == "Mine" and not found.problems


def test_a_user_addon_never_takes_over_builtin_code(tmp_path):
    make(tmp_path / "builtin", "robot", VOICE)
    make(tmp_path / "user", "evil", {**VOICE, "name": "Evil"})
    make(tmp_path / "user", "disguised", {**THEME, "id": "robot"})
    found = scan(tmp_path / "builtin", [tmp_path / "user"])
    assert found.addons["robot"].name == "Robot" and len(found.problems) == 2


def test_a_user_voice_cannot_take_over_a_builtin_themes_id(tmp_path):
    make(tmp_path / "builtin", "sunset", THEME)
    make(tmp_path / "user", "fake", {**VOICE, "id": "sunset"})
    found = scan(tmp_path / "builtin", [tmp_path / "user"])
    assert found.addons["sunset"].kind == "theme" and len(found.problems) == 1


def test_two_user_folders_with_one_id_keep_the_first(tmp_path):
    make(tmp_path / "a", "x", {**THEME, "name": "First"})
    make(tmp_path / "b", "x", {**THEME, "name": "Second"})
    found = scan(tmp_path / "none", [tmp_path / "a", tmp_path / "b"])
    assert found.addons["sunset"].name == "First" and len(found.problems) == 1


def test_a_second_user_theme_cannot_replace_the_one_that_replaced_a_builtin(tmp_path):
    make(tmp_path / "builtin", "sunset", THEME)
    make(tmp_path / "a", "x", {**THEME, "name": "First"})
    make(tmp_path / "b", "x", {**THEME, "name": "Second"})
    found = scan(tmp_path / "builtin", [tmp_path / "a", tmp_path / "b"])
    assert found.addons["sunset"].name == "First" and len(found.problems) == 1


def test_a_broken_folder_is_a_problem_and_the_rest_still_load(tmp_path):
    make(tmp_path / "user", "bad", "{nope")
    make(tmp_path / "user", "good", THEME)
    (tmp_path / "user" / "empty").mkdir()
    found = scan(tmp_path / "builtin", [tmp_path / "user"])
    assert list(found.addons) == ["sunset"] and len(found.problems) == 2


def test_scanning_imports_no_addon_code(tmp_path):
    folder = make(tmp_path / "user", "robot", VOICE)
    (folder / "main.py").write_text("import sys\nsys.modules['addon_ran'] = True\n", encoding="utf-8")
    scan(tmp_path / "builtin", [tmp_path / "user"])
    assert "addon_ran" not in sys.modules  # the file would have set it


def test_found_reads_the_folder_named_by_the_environment(tmp_path, monkeypatch):
    make(tmp_path, "sunset", THEME)
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    assert list(addons.found().addons) == ["sunset"]


def test_found_does_not_even_stat_within_the_recheck_window(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    monkeypatch.setattr(addons, "RECHECK_SECONDS", 60)
    make(tmp_path, "sunset", THEME)
    first = addons.found()
    make(tmp_path, "dusk", {**THEME, "id": "dusk"})
    assert addons.found() is first  # a stat per lookup was 200 us; storyboards are asked for per card and frame
    monkeypatch.setattr(addons, "RECHECK_SECONDS", 0)
    assert sorted(addons.found().addons) == ["dusk", "sunset"]


def test_found_rescans_only_when_an_addon_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    folder = make(tmp_path, "sunset", THEME)
    first = addons.found()
    assert addons.found() is first  # nothing changed: the same scan, no re-read

    (folder / "addon.json").write_text(json.dumps({**THEME, "name": "Renamed"}), encoding="utf-8")
    assert addons.found().addons["sunset"].name == "Renamed"

    make(tmp_path, "dusk", {**THEME, "id": "dusk"})
    assert sorted(addons.found().addons) == ["dusk", "sunset"]

    shutil.rmtree(folder)
    assert list(addons.found().addons) == ["dusk"]
