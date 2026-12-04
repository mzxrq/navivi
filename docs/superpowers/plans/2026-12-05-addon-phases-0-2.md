# Add-ons, Phases 0 to 2: task plan

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:executing-plans or superpowers:subagent-driven-development,
> task by task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** a user can drop in a theme, a card style or a storyboard as a folder or a `.nvaddon`, and the app has the
registry that later phases hang voices and photo effects on.

**Spec:** `docs/ADDON_PLAN.md` (read its section 2 first: these tasks assume the recommended answers).

**Tech:** Python standard library only. No new dependency.

## Global constraints

- Videos of existing projects do not change: run the frame comparison (Task 0.2) after every task that touches
  rendering.
- Run commands from `src-tauri/src-python` with the system `python`. Checks: `python -m pytest -q tests`,
  `python -m ruff check .`.
- `main.py` always prints one JSON object; failures are `{"success": false, "error", "traceback"}`, exit 1.
- Finding and installing add-ons never imports their code.
- One task, one commit. Edit files directly; UTF-8 without BOM.

**Status of the code below:** the manifest reader, registry and installer were written and run as a prototype on
2026-12-05 (25 tests passing, ruff clean). Paths and imports are changed here to the package layout; run the tests
again after copying. Everything marked "sketch" has not been run.

---

## Phase 0: groundwork

### Task 0.1: land the refactor

- [ ] Commit the uncommitted work on `chore/refactor-phase0` (it was blocked for the agent by the permission
      classifier). `src-tauri/Cargo.toml` differs only in line endings: leave it out
      (`git checkout -- src-tauri/Cargo.toml`).
- [ ] `python -m pytest -q tests` -> 1,996 passed.

### Task 0.2: fix the course spotlight cache

`course._SPOT_SCHEDULES` is keyed by `id(scene)` at module level. A second course render in the same process can
reuse the first one's schedule; it made one of 28 comparison scenarios differ once on 2026-12-05.

- [ ] Test first (`tests/test_course_spot_cache.py`): put an entry in `_SPOT_SCHEDULES` under `id(scene)` of a new
      scene object, start a course render's setup, and assert the stale entry is not returned.
- [ ] Fix: `_SPOT_SCHEDULES.clear()` where a course render starts. (Better, if cheap: keep the cache on the renderer.)
- [ ] Commit `fix: a course render no longer reuses another render's spotlight schedule`.

### Task 0.3: the frame comparison as a tool

- [ ] Move `.agents/scratch/framediff.py` to `tests/framediff.py`. It takes `<src-python dir> <out.json> [filter]`.
- [ ] Add `tests/framediff_compare.py <old.json> <new.json>`: print each differing scenario and its first frame;
      exit 1 on any difference.
- [ ] Usage in its docstring:
      `git archive HEAD src-tauri/src-python | tar -x -C <tmp>`, render both trees, compare.
- [ ] Add one leg render and one themed course overview scenario (not covered today).
- [ ] Commit `test: compare every rendered frame between two source trees`.

---

## Phase 1: registry and data add-ons

File layout:

```
services/addons/__init__.py      # user_dir(), found()
services/addons/manifest.py
services/addons/registry.py
services/addons/install.py
services/addons/builtin/         # empty until Phase 2
tests/addons/test_manifest.py
tests/addons/test_install.py
```

### Task 1.1: manifest and registry

- [ ] Create `services/addons/manifest.py`:

```python
"""Reads and checks an add-on's addon.json. One plain message per bad field."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

API_VERSION = 1
KINDS = ("theme", "card-style", "storyboard", "scene", "voice", "clip-effect", "script-writer", "importer")
DATA_KINDS = ("theme", "card-style", "storyboard")
_ID = re.compile(r"[a-z0-9][a-z0-9-]*")
_SETTING_TYPES = {"number": (int, float), "text": str, "switch": bool, "choice": str}


class ManifestError(ValueError):
    """The add-on cannot be used; the message says why."""


@dataclass(frozen=True)
class Manifest:
    id: str
    name: str
    version: str
    kind: str
    folder: Path
    entry: str | None
    render_version: int
    settings: dict[str, dict]

    @property
    def runs_code(self) -> bool:
        return self.kind not in DATA_KINDS


def read_manifest(folder: Path) -> Manifest:
    path = folder / "addon.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise ManifestError(f"addon.json cannot be read: {error}") from None
    if not isinstance(data, dict):
        raise ManifestError("addon.json must hold an object")
    ident = data.get("id")
    if not isinstance(ident, str) or not _ID.fullmatch(ident):
        raise ManifestError("id: lower-case letters, digits and '-' only")
    for key in ("name", "version"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ManifestError(f"{key}: missing")
    kind = data.get("kind")
    if kind not in KINDS:
        raise ManifestError(f"kind: one of {', '.join(KINDS)}")
    api = data.get("api")
    if type(api) is not int or not 1 <= api <= API_VERSION:
        raise ManifestError(f"api: this app supports 1 to {API_VERSION}, the add-on says {api!r}")
    entry = data.get("entry")
    if kind in DATA_KINDS:
        if entry is not None:
            raise ManifestError("entry: a data add-on has no code")
    elif not isinstance(entry, str) or ":" not in entry:
        raise ManifestError("entry: 'module:Class' is required")
    render_version = data.get("renderVersion", 1)
    if type(render_version) is not int or render_version < 1:
        raise ManifestError("renderVersion: a whole number from 1")
    settings = data.get("settings", {})
    if not isinstance(settings, dict):
        raise ManifestError("settings: an object")
    for name, spec in settings.items():
        _check_setting(name, spec)
    return Manifest(ident, data["name"], data["version"], kind, folder, entry, render_version, settings)


def _check_setting(name: str, spec: Any) -> None:
    if not isinstance(spec, dict) or spec.get("type") not in _SETTING_TYPES:
        raise ManifestError(f"settings.{name}: type is one of {', '.join(_SETTING_TYPES)}")
    if spec["type"] == "choice" and not (isinstance(spec.get("choices"), list) and spec["choices"]):
        raise ManifestError(f"settings.{name}: choices is a list")
    if not _fits(spec, spec.get("default")):
        raise ManifestError(f"settings.{name}: default does not fit its type")


def _fits(spec: dict, value: Any) -> bool:
    expected = _SETTING_TYPES[spec["type"]]
    if isinstance(value, bool) and spec["type"] != "switch":  # bool is an int in Python
        return False
    if not isinstance(value, expected):
        return False
    if spec["type"] == "choice":
        return value in spec["choices"]
    if spec["type"] == "number":
        return spec.get("min", value) <= value <= spec.get("max", value)
    return True


def settings_for(manifest: Manifest, project_values: Any) -> dict:
    """The add-on's settings for a project: a bad or unknown value from the project is ignored."""
    given = project_values if isinstance(project_values, dict) else {}
    return {
        name: given[name] if name in given and _fits(spec, given[name]) else spec["default"]
        for name, spec in manifest.settings.items()
    }
```

- [ ] Create `services/addons/registry.py`:

```python
"""Finds add-ons on disk. Reading only: nothing here imports an add-on's code."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from services.addons.manifest import Manifest, ManifestError, read_manifest


@dataclass(frozen=True)
class Found:
    addons: dict[str, Manifest]
    problems: dict[str, str]  # folder -> why it was not loaded


def scan(builtin: Path, user: Iterable[Path] = ()) -> Found:
    """Built-in add-ons first. A user add-on may replace a built-in of the same id only if both are data add-ons:
    a user folder must never take over built-in code."""
    addons: dict[str, Manifest] = {}
    problems: dict[str, str] = {}
    for root, is_user in [(builtin, False), *((path, True) for path in user)]:
        if not root.is_dir():
            continue
        for folder in sorted(p for p in root.iterdir() if p.is_dir()):
            try:
                manifest = read_manifest(folder)
                existing = addons.get(manifest.id)
                if existing and not (is_user and not existing.runs_code and not manifest.runs_code):
                    raise ManifestError(f"id '{manifest.id}' is already used")
            except ManifestError as error:
                problems[str(folder)] = str(error)
                continue
            addons[manifest.id] = manifest
    return Found(addons, problems)
```

- [ ] Create `services/addons/__init__.py` (sketch):

```python
"""Add-ons found on this computer. See docs/ADDON_PLAN.md."""
import os
from pathlib import Path

from services.addons.registry import Found, scan

BUILTIN_DIR = Path(__file__).parent / "builtin"


def user_dir() -> Path:
    override = os.environ.get("NAVIVI_ADDONS_DIR")
    return Path(override) if override else Path.home() / "Documents" / "Navivi" / "Addons"


def found() -> Found:
    return scan(BUILTIN_DIR, [user_dir()])
```

- [ ] Create `tests/addons/test_manifest.py`:

```python
import json

import pytest

from services.addons.manifest import ManifestError, read_manifest, settings_for
from services.addons.registry import scan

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


@pytest.mark.parametrize("change, message", [
    ({"id": "Bad Id"}, "id:"),
    ({"id": "../up"}, "id:"),
    ({"name": ""}, "name:"),
    ({"kind": "virus"}, "kind:"),
    ({"api": 99}, "api:"),
    ({"api": "1"}, "api:"),
    ({"entry": "main:X"}, "entry:"),
    ({"renderVersion": 0}, "renderVersion:"),
    ({"settings": {"a": {"type": "number", "default": True}}}, "settings.a:"),
    ({"settings": {"a": {"type": "choice", "choices": ["x"], "default": "y"}}}, "settings.a:"),
])
def test_each_bad_field_says_which(tmp_path, change, message):
    with pytest.raises(ManifestError, match=message):
        read_manifest(make(tmp_path, "t", {**THEME, **change}))


def test_a_code_addon_needs_an_entry(tmp_path):
    with pytest.raises(ManifestError, match="entry:"):
        read_manifest(make(tmp_path, "v", {k: v for k, v in VOICE.items() if k != "entry"}))


def test_a_broken_file_is_a_manifest_error(tmp_path):
    with pytest.raises(ManifestError, match="cannot be read"):
        read_manifest(make(tmp_path, "t", "{not json"))


def test_project_values_outside_the_schema_are_ignored(tmp_path):
    spec = {"seconds": {"type": "number", "default": 6, "min": 3, "max": 15}, "on": {"type": "switch", "default": True}}
    manifest = read_manifest(make(tmp_path, "t", {**THEME, "settings": spec}))
    assert settings_for(manifest, {"seconds": 99, "on": "yes", "extra": 1}) == {"seconds": 6, "on": True}
    assert settings_for(manifest, {"seconds": 9, "on": False}) == {"seconds": 9, "on": False}
    assert settings_for(manifest, None) == {"seconds": 6, "on": True}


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


def test_one_broken_addon_does_not_hide_the_others(tmp_path):
    make(tmp_path / "builtin", "a", "{")
    make(tmp_path / "builtin", "b", THEME)
    found = scan(tmp_path / "builtin", [tmp_path / "missing"])
    assert list(found.addons) == ["sunset"] and len(found.problems) == 1
```

- [ ] `python -m pytest -q tests/addons` -> pass. Commit `feat: add-on manifest and registry`.

### Task 1.2: installer

- [ ] Create `services/addons/install.py`:

```python
"""Unpacks a .nvaddon (a zip) into the user's add-on folder. Nothing is imported or run."""
from __future__ import annotations

import shutil
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from services.addons.manifest import Manifest, ManifestError, read_manifest

MAX_BYTES = 200 * 1024 * 1024
MAX_FILES = 2000


def install(archive: Path, addons_dir: Path) -> Manifest:
    """Installs `archive`; an add-on of the same id is replaced only after the new one has been checked."""
    addons_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=addons_dir) as staging, zipfile.ZipFile(archive) as bundle:
        members = bundle.infolist()
        if len(members) > MAX_FILES or sum(m.file_size for m in members) > MAX_BYTES:
            raise ManifestError("the add-on is too large")
        for member in members:
            _check_member(member)
        unpacked = Path(staging) / "addon"
        bundle.extractall(unpacked)
        manifest = read_manifest(unpacked)
        target = addons_dir / manifest.id
        if target.exists():
            shutil.rmtree(target)
        shutil.move(str(unpacked), str(target))
    return read_manifest(target)


def _check_member(member: zipfile.ZipInfo) -> None:
    name = member.filename.replace("\\", "/")
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or ":" in name:
        raise ManifestError(f"unsafe path in the add-on: {member.filename}")
    if stat.S_ISLNK(member.external_attr >> 16):
        raise ManifestError(f"links are not allowed: {member.filename}")
```

- [ ] Create `tests/addons/test_install.py`:

```python
import json
import stat
import zipfile

import pytest

from services.addons.install import install
from services.addons.manifest import ManifestError

THEME = {"id": "sunset", "name": "Sunset", "version": "1.0.0", "api": 1, "kind": "theme"}


def bundle(path, files):
    with zipfile.ZipFile(path, "w") as out:
        for name, text in files.items():
            out.writestr(name, text)
    return path


def good(tmp_path, name="Sunset"):
    return bundle(tmp_path / "a.nvaddon", {"addon.json": json.dumps({**THEME, "name": name}), "theme.json": "{}"})


def test_installs_into_a_folder_named_by_the_id(tmp_path):
    found = install(good(tmp_path), tmp_path / "Addons")
    assert found.folder == tmp_path / "Addons" / "sunset" and (found.folder / "theme.json").is_file()
    assert [p.name for p in (tmp_path / "Addons").iterdir()] == ["sunset"]


@pytest.mark.parametrize("name", ["../evil.py", "a/../../evil.py", "/abs.py", "C:/abs.py", r"..\evil.py"])
def test_a_path_that_leaves_the_folder_is_refused(tmp_path, name):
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


def test_a_broken_update_keeps_the_installed_one(tmp_path):
    install(good(tmp_path), tmp_path / "Addons")
    bad = bundle(tmp_path / "b.nvaddon", {"addon.json": "{"})
    with pytest.raises(ManifestError):
        install(bad, tmp_path / "Addons")
    assert (tmp_path / "Addons" / "sunset" / "theme.json").is_file()
```

- [ ] Add `remove(addon_id, addons_dir)` with a test: it deletes only a direct child folder whose id passes the
      manifest's id pattern.
- [ ] `python -m pytest -q tests/addons` -> pass. Commit `feat: install a .nvaddon safely`.

Rule for later: code add-ons need the user's confirmation **in the app** before they are enabled. Installing alone
must never be enough to run one (Phase 2, Task 2.1).

### Task 1.3: command line

`main.py` handles named commands before it treats `argv[1]` as a job_config path. Add beside `list_fonts`:

- [ ] `addons_list` -> `{"success": true, "addons": [{id, name, version, kind, runsCode, settings}], "problems": {}}`
- [ ] `addon_install` with payload JSON `{"path": ...}`; `addon_remove` with `{"id": ...}`
- [ ] Add the three names to the usage text.
- [ ] Tests in `tests/addons/test_cli.py`: run `main.py` as a subprocess with `NAVIVI_ADDONS_DIR` set to a temp
      folder; check the JSON, and that a bad archive gives `success: false` and exit 1.
- [ ] Commit `feat: list, install and remove add-ons from the command line`.

### Task 1.4: themes from add-ons

Today `services/hudtheme/model.py` reads themes only from `THEMES_DIR`. A theme add-on folder has the same files as
a built-in theme (`theme.json`, `scene.svg`, `scene_dark.svg`, `pattern.svg`) plus `addon.json`.

- [ ] Test first: with `NAVIVI_ADDONS_DIR` holding a copy of the `sea` theme under id `dusk` with one color changed,
      `theme_ids()` contains `dusk` and `load_theme("dusk")` returns that color.
- [ ] In `model.py` (sketch):

```python
def _theme_folders() -> Dict[str, Path]:
    folders = {p.parent.name: p.parent for p in THEMES_DIR.glob("*/theme.json")}
    for manifest in addons.found().addons.values():
        if manifest.kind == "theme" and (manifest.folder / "theme.json").is_file():
            folders.setdefault(manifest.id, manifest.folder)  # a built-in theme keeps its name
    return folders
```

      `theme_ids()` returns `sorted(_theme_folders())`; `load_theme` uses `_theme_folders()[theme_id]` for `folder`.
- [ ] **Do not forget the cache:** `services/hudtheme/layout.py::fingerprint` lists the folders whose files change a
      leg's look (`styles.BUILTIN_DIR`, `styles.user_dir()`, `model.THEMES_DIR`). Add the chosen theme's add-on folder,
      with a test that editing its `theme.json` changes the fingerprint.
- [ ] A broken theme file must name the add-on and fall back, not stop the render (follow `_scene_art`).
- [ ] Frame comparison: unchanged. Commit `feat: themes can come from add-ons`.

### Task 1.5: card styles from add-ons

`services/hudtheme/styles.py::find(card, style)` searches the user's `Styles` folder, then the built-in designs.
A card-style add-on holds `<card>/<style>.html|svg`.

- [ ] Test first: a card-style add-on providing `totals/neon.html` appears in `available("totals")` and is used by
      `render`; the user's `Styles` folder still wins over it.
- [ ] Search order: user `Styles`, add-on folders, built-in. Keep the Jinja2 sandbox and the fallback to the default.
- [ ] Add the add-on folders to `fingerprint` here too.
- [ ] Commit `feat: card styles can come from add-ons`.

### Task 1.6: storyboards from add-ons

`services/vdoprocessing/storyboard.py` has `STYLE_NAMES = ("walk", "map", "course")` and `of()` maps anything else to
walk. **Read first:** which code branches on the three names (`tuning.OVERVIEW_STYLES`, the frontend union
`"walk" | "course" | "map"`, `overview_script`).

- [ ] A storyboard add-on is `storyboard.json` with `"base": "walk" | "map" | "course"` plus only the fields it
      changes. The base keeps deciding which renderer runs; the add-on changes flags and timings.
- [ ] Validate every field's type against the `Storyboard` dataclass; an unknown field is an error.
- [ ] `of(style)` resolves an add-on id to the merged board; `lru_cache` must be cleared when add-ons change.
- [ ] Tests: merge, unknown field, wrong type, unknown base, and that `walk`/`map`/`course` are byte-identical.
- [ ] Frame comparison: unchanged. Commit `feat: storyboard add-ons change a style's flags and timings`.

---

## Phase 2: voices and photo clips (outline; expand before starting)

### Task 2.1: loading code add-ons

- [ ] The enabled list lives in the app database, passed to Python by the app, never read from `job_config.json`.
- [ ] `load(manifest)` imports `entry` with `importlib.util.spec_from_file_location` under the module name
      `navivi_addon_<id>`; any exception becomes `ManifestError("<id>: ...")`.
- [ ] Tests: a disabled add-on is never imported (its module writes a file on import: the file must not exist); a
      project file naming an add-on does not enable it.

### Task 2.2: voices

What exists: `services/tts/clients.py::make_tts_client(settings, output_dir)` picks `KokoroTTSClient`,
`Qwen3TTSClient` or `IrodoriTTSClient` from `settings.tts.engine`. Callers use
`await client.generate_speech(text, output_filename)`, `client.stop_server()`, `client.bypass_cache`, and
`audio_step` also sets `pieces_dir`, `pieces_voice`, `redo_texts`.

- [ ] Protocol (sketch):

```python
class VoiceEngine(Protocol):
    bypass_cache: bool
    async def generate_speech(self, text: str, output_filename: str | None = None) -> str: ...
    def stop_server(self) -> None: ...
```

- [ ] The three built-ins stay where they are; the factory gains one branch: an unknown engine id that is an enabled
      voice add-on. `pieces_dir` and friends are only set on clients that have them.
- [ ] `tuning.TTS_ENGINES` and `tts_config.py`'s unknown-engine warning ask the registry.
- [ ] Add-on voice settings come from its manifest schema, under `settings.tts.addon`.
- [ ] Example add-on "silent": writes a quiet wav as long as the text. It is also the test.

### Task 2.3: split `img2vdo.py` (refactor only)

The dispatch in `_generate_single_clip_here` runs in this order: preset "none" (still), CPU-only project or photo
(parallax), jump-cut presets, LTX presets, "shots"/"parallax" generator, Wan.

- [ ] Frame or file-hash comparison for the CPU paths first (still, parallax); the GPU paths are compared by their
      cache keys only.
- [ ] One module per effect under `services/vdoprocessing/clips/`, each `handles(preset, options) -> bool` and
      `render(photo, out, seconds, preset, options) -> str | None`; the dispatch becomes an ordered list.
- [ ] `_clip_key` output must stay identical for every preset (table test over all presets, captured before the move),
      including the frozen walk-in string. A changed key re-renders clips on the GPU.

### Task 2.4: clip effect add-ons

- [ ] Add-on effects are appended to the list; their preset id is `addon:<id>`.
- [ ] Cache key: photo bytes + `addon:<id>` + `renderVersion` + settings.
- [ ] The editor's photo menu lists effects from `addons_list` (frontend read-through needed first).
- [ ] Example add-on "slow zoom" (FFmpeg only, CPU).

---

## Review focus

| Risk | Test that catches it |
|---|---|
| A zip writes outside the add-on folder | `test_a_path_that_leaves_the_folder_is_refused`, `test_a_link_is_refused` |
| A user folder replaces built-in code | `test_a_user_addon_never_takes_over_builtin_code` |
| One broken add-on hides the rest | `test_one_broken_addon_does_not_hide_the_others` |
| Editing a theme does not re-render | Task 1.4 fingerprint test |
| Existing projects re-render on the GPU | Task 2.3 `_clip_key` table test |
| A shared project runs code | Task 2.1 import-marker test |

## Out of scope

Scenes, overview styles, the add-on manager screen, signing, an online store (`docs/ADDON_PLAN.md` phases 3 to 6).
