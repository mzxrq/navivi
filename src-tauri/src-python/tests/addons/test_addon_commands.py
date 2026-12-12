import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

from services.cli import addon_commands
from tests.addons.test_manifest import THEME, VOICE, make

import pytest

pytestmark = pytest.mark.usefixtures("no_built_ins")

SRC = Path(__file__).resolve().parents[2]


def test_the_list_has_each_addon_its_settings_and_each_problem(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    settings = {"seconds": {"type": "number", "default": 6, "min": 3, "max": 15}}
    make(tmp_path, "sunset", {**THEME, "settings": settings})
    make(tmp_path, "robot", VOICE)
    make(tmp_path, "broken", {**THEME, "id": "Bad Id"})

    reply = addon_commands.run_addon_action("addons_list", {})

    assert reply["success"] and reply["userDir"] == str(tmp_path)
    assert [(a["id"], a["kind"], a["runsCode"], a["builtin"]) for a in reply["addons"]] == [
        ("sunset", "theme", False, False), ("robot", "voice", True, False)]
    assert reply["addons"][0]["settings"] == settings and reply["addons"][0]["renderVersion"] == 1
    assert len(reply["problems"]) == 1 and reply["problems"][0]["error"].startswith("id:")


def test_nothing_installed_is_an_empty_list_not_an_error(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path / "none"))
    reply = addon_commands.run_addon_action("addons_list", {})
    assert reply["success"] and reply["addons"] == [] and reply["problems"] == []


def test_a_failure_is_a_json_error_not_an_exception(monkeypatch):
    monkeypatch.setitem(addon_commands._HANDLERS, "addons_list", lambda _p: 1 / 0)
    reply = addon_commands.run_addon_action("addons_list", {})
    assert reply["success"] is False and "division" in reply["error"]


def test_main_py_prints_one_json_object(tmp_path):
    make(tmp_path, "sunset", THEME)
    done = subprocess.run([sys.executable, "main.py", "addons_list"], cwd=SRC, capture_output=True, text=True,
                          encoding="utf-8", env={**os.environ, "NAVIVI_ADDONS_DIR": str(tmp_path)})
    assert done.returncode == 0, done.stderr
    assert [a["id"] for a in json.loads(done.stdout)["addons"] if not a["builtin"]] == ["sunset"]


def test_enable_writes_enabled_json_keeps_others_and_is_read_fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    make(tmp_path, "robot", VOICE)
    make(tmp_path, "sunset", THEME)
    (tmp_path / "enabled.json").write_text('{"enabled": ["other"]}', encoding="utf-8")

    assert addon_commands.run_addon_action("addon_enable", {"id": "robot", "enabled": True})["success"]
    assert json.loads((tmp_path / "enabled.json").read_text(encoding="utf-8"))["enabled"] == ["other", "robot"]
    robot = lambda: next(a for a in addon_commands.run_addon_action("addons_list", {})["addons"] if a["id"] == "robot")
    assert robot()["enabled"] is True
    addon_commands.run_addon_action("addon_enable", {"id": "robot", "enabled": False})
    assert robot()["enabled"] is False
    assert json.loads((tmp_path / "enabled.json").read_text(encoding="utf-8"))["enabled"] == ["other"]


def test_enable_refuses_unknown_and_data_addons(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    make(tmp_path, "sunset", THEME)
    for ident in ("sunset", "nope"):
        reply = addon_commands.run_addon_action("addon_enable", {"id": ident, "enabled": True})
        assert reply["success"] is False
    assert not (tmp_path / "enabled.json").exists()


def test_a_translation_gives_the_name_and_setting_labels(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    folder = make(tmp_path, "sunset", {**THEME, "settings": {"seconds": {"type": "number", "default": 6}}})
    (folder / "locales").mkdir()
    (folder / "locales" / "ja.json").write_text('{"name": "夕焼け", "settings": {"seconds": "秒数"}}', encoding="utf-8")

    ja = addon_commands.run_addon_action("addons_list", {"lang": "ja"})["addons"][0]
    assert ja["name"] == "夕焼け" and ja["settings"]["seconds"]["label"] == "秒数"
    en = addon_commands.run_addon_action("addons_list", {"lang": "en"})["addons"][0]
    assert en["name"] == "Sunset" and "label" not in en["settings"]["seconds"]
    assert addon_commands.run_addon_action("addons_list", {"lang": "../x"})["addons"][0]["name"] == "Sunset"


def test_removing_an_addon_switches_its_id_off_so_a_new_one_under_that_id_starts_disabled(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    make(tmp_path, "robot", VOICE)
    (tmp_path / "enabled.json").write_text('{"enabled": ["other", "robot"]}', encoding="utf-8")

    assert addon_commands.run_addon_action("addon_remove", {"id": "robot"})["success"]
    assert json.loads((tmp_path / "enabled.json").read_text(encoding="utf-8"))["enabled"] == ["other"]


def test_a_theme_sends_its_layout_template(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    folder = make(tmp_path, THEME["id"], THEME)
    (folder / "layout.navilayout.json").write_text('{"format": "navivi-page-layout"}', encoding="utf-8")
    make(tmp_path, "plain", {**THEME, "id": "plain"})
    found = {a["id"]: a for a in addon_commands.addons_list({})["addons"]}
    assert found[THEME["id"]]["layout"] == '{"format": "navivi-page-layout"}'
    assert "layout" not in found["plain"]


def test_an_addon_action_runs_only_on_an_enabled_addon(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    folder = make(tmp_path, "robot", VOICE)
    (folder / "main.py").write_text("class Robot:\n    def action_ping(self, p):\n        return {'got': p}\n"
                                    "    def setup_get(self):\n        return {}\n", encoding="utf-8")
    call = {"addonId": "robot", "action": "ping", "payload": {"a": 1}}
    try:
        assert "not enabled" in addon_commands.run_addon_action("addon_action", call)["error"]
        (tmp_path / "enabled.json").write_text('{"enabled": ["robot"]}', encoding="utf-8")
        assert addon_commands.run_addon_action("addon_action", call) == {"success": True, "got": {"a": 1}}
        assert addon_commands.run_addon_action("addon_setup", {"addonId": "robot", "action": "get"}) == {"success": True}
        assert "no action 'nope'" in addon_commands.run_addon_action("addon_action", {**call, "action": "nope"})["error"]
        assert "no installed" in addon_commands.run_addon_action("addon_action", {**call, "addonId": "x"})["error"]
    finally:
        for name in [n for n in sys.modules if n.startswith("navivi_addon_")]:
            del sys.modules[name]


def test_a_failed_update_keeps_the_working_version(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path / "installed"))
    old = make(tmp_path / "installed", "robot", VOICE)
    new = make(tmp_path / "source", "robot", {**VOICE, "version": "9.0.0"})
    bundle = tmp_path / "robot.nvaddon"
    with zipfile.ZipFile(bundle, "w") as archive:
        for file in new.rglob("*"):
            archive.write(file, file.relative_to(new))
    before = (old / "addon.json").read_text(encoding="utf-8")

    def no_network(_manifest):
        raise ValueError("no network")

    monkeypatch.setattr(addon_commands, "install_requirements", no_network)
    reply = addon_commands.run_addon_action("addon_install", {"path": str(bundle), "confirmCode": True})

    assert reply["success"] is False and "no network" in reply["error"]
    assert (old / "addon.json").read_text(encoding="utf-8") == before
    assert [f.name for f in (tmp_path / "installed").iterdir()] == ["robot"]
