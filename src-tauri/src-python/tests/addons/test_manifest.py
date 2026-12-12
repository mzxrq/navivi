import json

import pytest

from services.addons.manifest import ManifestError, read_manifest, settings_for

THEME = {"id": "sunset", "name": "Sunset", "version": "1.0.0", "api": 1, "kind": "theme"}
VOICE = {"id": "robot", "name": "Robot", "version": "1.0.0", "api": 1, "kind": "voice", "entry": "main:Robot"}


def make(root, folder, data):
    path = root / folder
    path.mkdir(parents=True)
    (path / "addon.json").write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def test_a_theme_reads_and_runs_no_code(tmp_path):
    found = read_manifest(make(tmp_path, "sunset", THEME))
    assert (found.id, found.runs_code, found.render_version) == ("sunset", False, 1)


def test_a_code_addon_reads_and_says_it_runs_code(tmp_path):
    found = read_manifest(make(tmp_path, "robot", VOICE))
    assert (found.entry, found.runs_code) == ("main:Robot", True)


@pytest.mark.parametrize("change, message", [
    ({"id": "Bad Id"}, "id:"),
    ({"id": "Upper"}, "id:"),
    ({"id": "../up"}, "id:"),
    ({"name": ""}, "name:"),
    ({"kind": "virus"}, "kind:"),
    ({"api": 99}, "api:"),
    ({"api": "1"}, "api:"),
    ({"api": True}, "api:"),
    ({"entry": "main:X"}, "entry:"),
    ({"renderVersion": 0}, "renderVersion:"),
    ({"settings": {"a": {"type": "number", "default": True}}}, "settings.a:"),
    ({"settings": {"a": {"type": "switch", "default": 1}}}, "settings.a:"),
    ({"settings": {"a": {"type": "choice", "choices": ["x"], "default": "y"}}}, "settings.a:"),
    ({"settings": {"a": {"type": "number", "default": 99, "max": 10}}}, "settings.a:"),
])
def test_each_bad_field_says_which(tmp_path, change, message):
    with pytest.raises(ManifestError, match=message):
        read_manifest(make(tmp_path, "t", {**THEME, **change}))


@pytest.mark.parametrize("entry", [None, "main", "../evil:X", "a/b:X", "main:", "main:X y"])
def test_a_code_addon_needs_a_plain_module_and_class(tmp_path, entry):
    data = {k: v for k, v in VOICE.items() if k != "entry"}
    with pytest.raises(ManifestError, match="entry:"):
        read_manifest(make(tmp_path, "v", {**data, **({"entry": entry} if entry else {})}))


def test_a_broken_or_missing_file_is_a_manifest_error(tmp_path):
    with pytest.raises(ManifestError, match="cannot be read"):
        read_manifest(make(tmp_path, "t", "{not json"))
    with pytest.raises(ManifestError, match="cannot be read"):
        read_manifest(tmp_path / "nothing-here")
    with pytest.raises(ManifestError, match="object"):
        read_manifest(make(tmp_path, "list", "[]"))


def test_project_values_outside_the_schema_are_ignored(tmp_path):
    spec = {"seconds": {"type": "number", "default": 6, "min": 3, "max": 15}, "on": {"type": "switch", "default": True}}
    manifest = read_manifest(make(tmp_path, "t", {**THEME, "settings": spec}))
    assert settings_for(manifest, {"seconds": 99, "on": "yes", "extra": 1}) == {"seconds": 6, "on": True}
    assert settings_for(manifest, {"seconds": True, "on": False}) == {"seconds": 6, "on": False}
    assert settings_for(manifest, {"seconds": 9, "on": False}) == {"seconds": 9, "on": False}
    assert settings_for(manifest, None) == {"seconds": 6, "on": True}


@pytest.mark.parametrize("deps", ["pypdf", ["-r evil.txt"], ["git+https://x/y"], ["../pkg"], ["a; rm"], [1]])
def test_bad_python_deps_are_refused(tmp_path, deps):
    with pytest.raises(ManifestError, match="python_deps"):
        read_manifest(make(tmp_path, "robot", {**VOICE, "python_deps": deps}))


def test_deps_and_browser_are_read_for_a_code_addon_only(tmp_path):
    found = read_manifest(make(tmp_path, "robot", {**VOICE, "python_deps": ["pypdf>=4,<7", "pillow-heif[x]==1.*"], "requires_browser": True}))
    assert found.python_deps == ("pypdf>=4,<7", "pillow-heif[x]==1.*") and found.requires_browser
    with pytest.raises(ManifestError, match="data add-on"):
        read_manifest(make(tmp_path, "sunset", {**THEME, "requires_browser": True}))
