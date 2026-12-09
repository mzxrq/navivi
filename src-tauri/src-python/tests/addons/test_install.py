import json
import os
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from services.addons import install as installer
from services.addons.install import install, remove
from services.addons.manifest import ManifestError
from services.addons.registry import scan
from tests.addons.test_manifest import THEME, VOICE

SRC = Path(__file__).resolve().parents[2]


def bundle(path, files):
    with zipfile.ZipFile(path, "w") as out:
        for name, text in files.items():
            out.writestr(name, text)
    return path


def good(tmp_path, name="Sunset", data=THEME):
    return bundle(tmp_path / "a.nvaddon", {"addon.json": json.dumps({**data, "name": name}), "theme.json": "{}"})


def test_installs_into_a_folder_named_by_the_id(tmp_path):
    found = install(good(tmp_path), tmp_path / "Addons")
    assert found.folder == tmp_path / "Addons" / "sunset" and (found.folder / "theme.json").is_file()
    assert [p.name for p in (tmp_path / "Addons").iterdir()] == ["sunset"]  # no staging folder left behind


def test_files_in_folders_come_out_in_their_folders(tmp_path):
    archive = bundle(tmp_path / "a.nvaddon", {"addon.json": json.dumps(THEME), "title/ribbon.html": "x"})
    assert (install(archive, tmp_path / "Addons").folder / "title" / "ribbon.html").read_text() == "x"


@pytest.mark.parametrize("name", [
    "../evil.py", "a/../../evil.py", "/abs.py", "C:/abs.py", r"..\evil.py", r"a\..\..\evil.py",
    "theme.json:stream", "CON", "con.txt", "dir/NUL.json", "LPT1", "trailing.", "trailing ", "a/b?.txt", "star*.txt"])
def test_a_name_that_leaves_the_folder_or_means_something_to_windows_is_refused(tmp_path, name):
    archive = bundle(tmp_path / "a.nvaddon", {"addon.json": json.dumps(THEME), name: "x"})
    with pytest.raises(ManifestError, match="unsafe path"):
        install(archive, tmp_path / "Addons")
    assert not list((tmp_path / "Addons").iterdir()) and not (tmp_path / "evil.py").exists()


def test_a_link_is_refused(tmp_path):
    link = zipfile.ZipInfo("link")
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(tmp_path / "a.nvaddon", "w") as out:
        out.writestr("addon.json", json.dumps(THEME))
        out.writestr(link, "target")
    with pytest.raises(ManifestError, match="links"):
        install(tmp_path / "a.nvaddon", tmp_path / "Addons")


def test_two_names_that_differ_only_by_case_are_refused(tmp_path):
    archive = bundle(tmp_path / "a.nvaddon", {"addon.json": json.dumps(THEME), "Theme.json": "1", "theme.JSON": "2"})
    with pytest.raises(ManifestError, match="one name"):
        install(archive, tmp_path / "Addons")


def test_too_many_or_too_big_is_refused_and_the_real_size_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(installer, "MAX_FILES", 2)
    with pytest.raises(ManifestError, match="too large"):
        install(bundle(tmp_path / "a.nvaddon", {"addon.json": json.dumps(THEME), "a": "1", "b": "2"}), tmp_path / "Addons")
    monkeypatch.setattr(installer, "MAX_FILES", 2000)
    monkeypatch.setattr(installer, "MAX_BYTES", 100)
    archive = bundle(tmp_path / "b.nvaddon", {"addon.json": json.dumps(THEME), "big": "x" * 1000})
    with pytest.raises(ManifestError, match="too large"):
        install(archive, tmp_path / "Addons")
    # a zip that declares less than it holds: the header check sees 0 (stood in for here), the copy itself is counted
    monkeypatch.setattr(installer, "sum", lambda sizes: 0, raising=False)
    with pytest.raises(ManifestError, match="too large"):
        install(archive, tmp_path / "Addons")
    assert not [p for p in (tmp_path / "Addons").iterdir()]


def test_a_file_that_is_not_a_zip_is_a_manifest_error(tmp_path):
    (tmp_path / "a.nvaddon").write_text("not a zip", encoding="utf-8")
    with pytest.raises(ManifestError, match="cannot be opened"):
        install(tmp_path / "a.nvaddon", tmp_path / "Addons")
    with pytest.raises(ManifestError, match="cannot be opened"):
        install(tmp_path / "missing.nvaddon", tmp_path / "Addons")


def test_an_update_replaces_and_a_broken_update_keeps_the_installed_one(tmp_path):
    install(good(tmp_path), tmp_path / "Addons")
    assert install(good(tmp_path, "Newer"), tmp_path / "Addons").name == "Newer"
    bad = bundle(tmp_path / "b.nvaddon", {"addon.json": "{"})
    with pytest.raises(ManifestError):
        install(bad, tmp_path / "Addons")
    assert (tmp_path / "Addons" / "sunset" / "theme.json").is_file()
    assert [p.name for p in (tmp_path / "Addons").iterdir()] == ["sunset"]


def test_an_addon_that_runs_code_needs_the_users_confirmation(tmp_path):
    archive = bundle(tmp_path / "v.nvaddon", {"addon.json": json.dumps(VOICE), "main.py": "x = 1"})
    with pytest.raises(ManifestError, match="runs code"):
        install(archive, tmp_path / "Addons")
    assert not list((tmp_path / "Addons").iterdir())
    assert install(archive, tmp_path / "Addons", allow_code=True).runs_code


def test_a_staging_folder_is_not_an_addon_problem(tmp_path):
    (tmp_path / ".staging-x").mkdir()
    assert scan(tmp_path / "none", [tmp_path]).problems == {}


def test_remove_deletes_only_an_installed_addon(tmp_path):
    folder = tmp_path / "Addons"
    install(good(tmp_path), folder)
    builtin = tmp_path / "builtin"
    (builtin / "core").mkdir(parents=True)
    (builtin / "core" / "addon.json").write_text(json.dumps({**THEME, "id": "core"}), encoding="utf-8")
    found = scan(builtin, [folder])

    for wrong in ("core", "nope", "../x", ""):
        with pytest.raises(ManifestError, match="no installed add-on"):
            remove(wrong, folder, found)
    assert (builtin / "core").is_dir()

    remove("sunset", folder, found)
    assert not (folder / "sunset").exists()


def _run(action, payload, addons_dir):
    done = subprocess.run([sys.executable, "main.py", action, json.dumps(payload)], cwd=SRC, capture_output=True,
                          text=True, encoding="utf-8", env={**os.environ, "NAVIVI_ADDONS_DIR": str(addons_dir)})
    return done.returncode, json.loads(done.stdout)


def test_main_py_installs_lists_and_removes(tmp_path):
    folder = tmp_path / "Addons"
    code, reply = _run("addon_install", {"path": str(good(tmp_path))}, folder)
    assert (code, reply["success"], reply["id"], reply["runsCode"]) == (0, True, "sunset", False)
    assert [a["id"] for a in _run("addons_list", {}, folder)[1]["addons"] if not a["builtin"]] == ["sunset"]
    assert _run("addon_remove", {"id": "sunset"}, folder) == (0, {"success": True})
    assert [a for a in _run("addons_list", {}, folder)[1]["addons"] if not a["builtin"]] == []


def test_main_py_says_why_a_bad_archive_failed_and_exits_1(tmp_path):
    archive = bundle(tmp_path / "a.nvaddon", {"addon.json": json.dumps(THEME), "../evil.py": "x"})
    code, reply = _run("addon_install", {"path": str(archive)}, tmp_path / "Addons")
    assert code == 1 and reply["success"] is False and "unsafe path" in reply["error"]
    code, reply = _run("addon_remove", {"id": "sunset"}, tmp_path / "Addons")
    assert code == 1 and "no installed add-on" in reply["error"]


def test_a_code_addon_with_a_taken_id_is_refused_and_a_theme_is_not(tmp_path):
    voice = bundle(tmp_path / "v.nvaddon", {"addon.json": json.dumps({**VOICE, "id": "kokoro"}), "main.py": "class A: pass"})
    with pytest.raises(ManifestError, match="already used"):
        install(voice, tmp_path / "Addons", allow_code=True, taken=frozenset({"kokoro"}))
    assert not (tmp_path / "Addons" / "kokoro").exists()
    assert install(good(tmp_path), tmp_path / "Addons", taken=frozenset({"sunset"})).id == "sunset"
