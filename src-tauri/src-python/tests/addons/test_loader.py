import json
import sys

import pytest

from services import addons
from services.addons import loader
from services.addons.manifest import ManifestError, read_manifest
from tests.addons.test_manifest import THEME, VOICE, make


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "Addons"
    folder.mkdir()
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(folder))
    yield folder
    for name in [n for n in sys.modules if n.startswith("navivi_addon_")]:
        del sys.modules[name]


def _voice(home, code, ident="robot", entry="main:Robot"):
    folder = make(home, ident, {**VOICE, "id": ident, "entry": entry})
    (folder / "main.py").write_text(code, encoding="utf-8")
    return read_manifest(folder)


def _enable(home, *ids):
    (home / loader.ENABLED_FILE).write_text(json.dumps({"enabled": list(ids)}), encoding="utf-8")


MARKER = "from pathlib import Path\nPath(__file__).with_name('ran').write_text('x')\nclass Robot:\n    pass\n"


def test_an_addon_that_is_not_enabled_is_never_imported(home):
    manifest = _voice(home, MARKER)
    with pytest.raises(ManifestError, match="not enabled"):
        loader.load(manifest)
    _enable(home, "another")
    with pytest.raises(ManifestError, match="not enabled"):
        loader.load(manifest)
    assert not (manifest.folder / "ran").exists()  # its code never ran


def test_an_enabled_addon_loads_its_class(home):
    manifest = _voice(home, MARKER)
    _enable(home, "robot")
    assert loader.load(manifest).__name__ == "Robot" and (manifest.folder / "ran").exists()
    assert loader.load(manifest) is loader.load(manifest)  # imported once


def test_a_project_cannot_enable_an_addon(home, tmp_path, monkeypatch):
    manifest = _voice(home, MARKER)
    project = tmp_path / "project"
    project.mkdir()
    (project / "job_config.json").write_text(json.dumps({"enabled": ["robot"], "addons": ["robot"]}), encoding="utf-8")
    (project / loader.ENABLED_FILE).write_text(json.dumps({"enabled": ["robot"]}), encoding="utf-8")
    monkeypatch.chdir(project)
    with pytest.raises(ManifestError, match="not enabled"):
        loader.load(manifest)
    assert not (manifest.folder / "ran").exists()


@pytest.mark.parametrize("text", ["{nope", "[1]", '{"enabled": "robot"}', '{"enabled": [1, null]}', ""])
def test_an_unreadable_enabled_file_enables_nothing(home, text):
    (home / loader.ENABLED_FILE).write_text(text, encoding="utf-8")
    assert loader.enabled_ids() == set()


def test_an_addon_that_fails_fails_alone_with_its_name(home):
    _enable(home, "bad", "noclass", "notaclass")
    with pytest.raises(ManifestError, match=r"bad: ZeroDivisionError"):
        loader.load(_voice(home, "1/0\nclass Robot: pass\n", "bad"))
    with pytest.raises(ManifestError, match=r"noclass: AttributeError"):
        loader.load(_voice(home, "class Other: pass\n", "noclass"))
    with pytest.raises(ManifestError, match="notaclass: Robot is not a class"):
        loader.load(_voice(home, "Robot = 3\n", "notaclass"))
    assert not [n for n in sys.modules if n.startswith("navivi_addon_bad")]  # a failed import leaves nothing behind


def test_a_data_addon_has_no_code_to_load(home):
    _enable(home, "sunset")
    with pytest.raises(ManifestError, match="no code"):
        loader.load(read_manifest(make(home, "sunset", THEME)))


def test_the_module_must_be_a_file_inside_the_addon_folder(home):
    _enable(home, "robot")
    with pytest.raises(ManifestError, match="not in the add-on's folder"):
        loader.load(_voice(home, MARKER, entry="missing:Robot"))


def test_an_addon_shipped_inside_the_app_runs_without_being_listed(home, tmp_path, monkeypatch):
    builtin = tmp_path / "builtin"
    monkeypatch.setattr(addons, "BUILTIN_DIR", builtin)
    manifest = _voice(builtin, MARKER, "core")
    assert loader.enabled_ids() == set() and loader.load(manifest).__name__ == "Robot"
