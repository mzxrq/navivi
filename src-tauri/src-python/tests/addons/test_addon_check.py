"""`main.py addon_check` (docs/addons/README.md), the api acceptance rule, and the examples' own checks."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from services.addons import loader, manifest as manifest_module
from services.addons.manifest import ManifestError, read_manifest
from services.cli import addon_check
from tests.addons.test_manifest import THEME, VOICE, make

SRC = Path(__file__).resolve().parents[2]
EXAMPLES = SRC.parents[1] / "docs" / "addons" / "examples"


@pytest.fixture(autouse=True)
def _clean(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path / "Addons"))  # nothing is enabled
    yield
    for name in [n for n in sys.modules if n.startswith("navivi_addon_")]:
        del sys.modules[name]


def _by_name(reply):
    return {c["name"]: c for c in reply["checks"]}


def test_the_voice_example_passes_without_being_enabled():
    reply = addon_check.check(EXAMPLES / "silent-voice")
    assert reply["success"], reply
    assert list(_by_name(reply)) == ["manifest", "load", "protocol", "sample line", "tests"]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_the_effect_example_makes_a_clip():
    reply = addon_check.check(EXAMPLES / "slow-zoom")
    assert reply["success"], reply
    assert _by_name(reply)["sample clip"]["detail"] == "1 s clip written"


def test_a_data_addon_only_has_its_manifest_checked():
    reply = addon_check.check(EXAMPLES / "quiet-course")
    assert reply["success"] and list(_by_name(reply)) == ["manifest"]


def test_normal_loading_still_refuses_what_the_check_loaded():
    manifest = read_manifest(EXAMPLES / "silent-voice")
    assert addon_check.check(EXAMPLES / "silent-voice")["success"]
    with pytest.raises(ManifestError, match="not enabled"):
        loader.load(manifest)


def test_a_bad_manifest_fails_with_the_reason(tmp_path):
    reply = addon_check.check(make(tmp_path, "bad", {**THEME, "id": "Bad Id"}))
    assert reply["success"] is False and reply["checks"][0]["detail"].startswith("id:")


def test_a_class_that_is_not_a_voice_fails_the_protocol_check(tmp_path):
    folder = make(tmp_path, "robot", VOICE)
    (folder / "main.py").write_text("class Robot:\n    def __init__(self, output_dir, settings): pass\n", encoding="utf-8")
    reply = addon_check.check(folder)
    assert reply["success"] is False and _by_name(reply)["protocol"]["ok"] is False


def test_an_import_error_is_a_failed_load_not_a_crash(tmp_path):
    folder = make(tmp_path, "robot", VOICE)
    (folder / "main.py").write_text("raise RuntimeError('boom')\n", encoding="utf-8")
    reply = addon_check.check(folder)
    assert reply["success"] is False and "boom" in _by_name(reply)["load"]["detail"]


def test_a_failing_addon_test_fails_the_check_and_shows_the_tail(tmp_path):
    folder = shutil.copytree(EXAMPLES / "silent-voice", tmp_path / "copy")
    (folder / "tests" / "test_main.py").write_text("def test_no():\n    assert 1 == 2\n", encoding="utf-8")
    reply = addon_check.check(folder)
    assert reply["success"] is False and "1 failed" in _by_name(reply)["tests"]["detail"]


def test_main_py_prints_one_json_object_and_exits_1_on_failure(tmp_path):
    ok = subprocess.run([sys.executable, "main.py", "addon_check", str(EXAMPLES / "quiet-course")], cwd=SRC,
                        capture_output=True, text=True, encoding="utf-8")
    assert ok.returncode == 0 and json.loads(ok.stdout)["success"] is True
    bad = subprocess.run([sys.executable, "main.py", "addon_check", str(tmp_path / "nope")], cwd=SRC,
                         capture_output=True, text=True, encoding="utf-8")
    assert bad.returncode == 1 and json.loads(bad.stdout)["success"] is False


def test_an_api_newer_than_the_app_is_refused_plainly(tmp_path):
    with pytest.raises(ManifestError, match="needs a newer Navivi"):
        read_manifest(make(tmp_path, "future", {**THEME, "api": manifest_module.API_VERSION + 1}))


def test_the_previous_api_is_one_edit_away(tmp_path, monkeypatch):
    assert manifest_module.SUPPORTED_API == {manifest_module.API_VERSION}  # today only the newest number is accepted
    monkeypatch.setattr(manifest_module, "SUPPORTED_API", frozenset({2, 1}))  # the one line a breaking release changes
    assert read_manifest(make(tmp_path, "two", {**THEME, "id": "two", "api": 1})).id == "two"
    assert read_manifest(make(tmp_path, "three", {**THEME, "id": "three", "api": 2})).id == "three"
    with pytest.raises(ManifestError, match="needs a newer Navivi"):
        read_manifest(make(tmp_path, "four", {**THEME, "id": "four", "api": 3}))


def test_the_pack_script_makes_an_archive_the_installer_accepts(tmp_path):
    import importlib.util

    from services.addons.install import install

    spec = importlib.util.spec_from_file_location("pack", EXAMPLES.parent / "pack.py")
    pack = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pack)
    archive = pack.pack(EXAMPLES / "silent-voice", tmp_path / "silent-voice.nvaddon")

    installed = install(archive, tmp_path / "Addons", allow_code=True)
    assert installed.id == "silent-voice" and (installed.folder / "tests" / "test_main.py").is_file()
    assert not list(installed.folder.rglob("__pycache__*"))
