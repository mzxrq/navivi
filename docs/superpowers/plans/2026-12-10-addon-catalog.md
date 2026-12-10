# Add-on Catalog Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Browse, install and update team-published add-ons from Settings > Add-ons.

**Architecture:** A static `index.json` in `AnpTeam/navivi-addons` lists `.nvaddon` release files. A new Python module reads it,
downloads and hash-checks a file, and hands it to the existing `install()`. The React tab only ever sends an add-on id.

**Tech Stack:** Python standard library (`urllib`, `hashlib`), pytest, React + Lingui, one Rust string list.

**Spec:** `docs/superpowers/specs/2026-12-10-addon-catalog-design.md`. The user chose option (a): voices and clip effects
are listed now, with no index signature.

## Global Constraints

- Index: `https://raw.githubusercontent.com/AnpTeam/navivi-addons/main/index.json`; timeout 10 s; at most 1 MB.
- Download address in the index must start with `https://github.com/AnpTeam/navivi-addons/releases/download/`.
  Redirects are expected and not checked; the sha256 guards the file.
- Download stops at `install.MAX_BYTES`.
- The frontend sends only `id` and `confirmCode`, never an address or hash.
- Listed kinds: `theme`, `card-style`, `component`, `voice`, `clip-effect`, and `storyboard` with id `walk`, `map` or `course`.
- No new dependency. No add-on code runs before the user confirms and switches it on.
- UI strings: American English plus Japanese. Section/Row style from `SettingsParts`.
- Python tests run from `src-tauri/src-python` with the system `python`. They never use the network.
- Commit only if the user has asked for commits; stage only the files a task names. The working tree already holds
  unrelated work (`builtin/ltx/`, `builtin/wan/`, `test_builtin_effects.py`): leave it alone. No attribution lines in commits.

## Review Focus

- Offline, repo missing (404) or an HTML error page: one readable error, never a traceback. (Task 1)
- One malformed entry in the index must not hide the others. (Task 1)
- A cut-off or wrong download leaves the installed version in place. (Task 2)
- A catalog entry that calls itself a theme but contains code still asks for confirmation. (Task 2)
- Updating a switched-on code add-on leaves it switched off. (Task 2)

---

### Task 1: Read and list the catalog

**Files:**
- Create: `src-tauri/src-python/services/addons/catalog.py`
- Modify: `src-tauri/src-python/services/cli/addon_commands.py`
- Test: `src-tauri/src-python/tests/addons/test_catalog.py`

**Interfaces:**
- Consumes: `addons.found() -> Found`, `addons.BUILTIN_DIR`, `manifest.SUPPORTED_API`, `manifest.DATA_KINDS`.
- Produces, in `catalog.py`:
  - `INDEX_URL`, `RELEASES`, `INDEX_BYTES = 1024 * 1024`, `TIMEOUT = 10`
  - `_open(url: str)`: `urllib.request.urlopen(url, timeout=TIMEOUT)`; the one place tests replace.
  - `entries() -> list[dict]`: the valid entries of the index. Raises `ManifestError` when the index cannot be used.
  - `listing(found: Found, lang: str) -> list[dict]`: `{id, name, description, kind, version, runsCode, state}`, with
    `state` one of `"install"`, `"installed"`, `"update"`.
- Produces, in `addon_commands.py`: action `addon_catalog {lang}` -> `{"success": True, "addons": [...]}`.

- [ ] **Step 1: Write the failing tests**

```python
import hashlib
import io
import json

import pytest

from services.addons import catalog
from services.cli import addon_commands
from tests.addons.test_manifest import THEME, VOICE, make

pytestmark = pytest.mark.usefixtures("no_built_ins")


def entry(ident="sunset", kind="theme", version="1.0.0", data=b"", **more):
    return {"id": ident, "name": {"en": "Sunset", "ja": "夕日"}, "description": {"en": "Warm"}, "kind": kind,
            "version": version, "api": 1, "url": f"{catalog.RELEASES}{ident}-{version}/{ident}.nvaddon",
            "sha256": hashlib.sha256(data).hexdigest(), **more}


def serve(monkeypatch, entries, files=None):
    pages = {catalog.INDEX_URL: json.dumps({"addons": entries}).encode(), **(files or {})}
    monkeypatch.setattr(catalog, "_open", lambda url: io.BytesIO(pages[url]))


def ask(lang="en"):
    return addon_commands.run_addon_action("addon_catalog", {"lang": lang})


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path / "Addons"))
    return tmp_path / "Addons"


@pytest.mark.parametrize("have, offered, state", [
    (None, "1.0.0", "install"), ("1.0.0", "1.0.0", "installed"), ("1.9.0", "1.10.0", "update"),
    ("2.0.0", "1.0.0", "installed"), ("1.0-beta", "1.0", "update")])
def test_state_follows_the_installed_version(folder, monkeypatch, have, offered, state):
    if have:
        make(folder, "sunset", {**THEME, "version": have})
    serve(monkeypatch, [entry(version=offered)])
    assert [a["state"] for a in ask()["addons"]] == [state]


def test_names_come_in_the_asked_language_else_english(monkeypatch):
    serve(monkeypatch, [entry()])
    got = ask("ja")["addons"][0]
    assert (got["name"], got["description"], got["runsCode"]) == ("夕日", "Warm", False)


@pytest.mark.parametrize("bad", [
    "text", {}, entry("Bad Id"), entry("far", api=99), entry("a", kind="scene"), entry("a", kind="importer"),
    entry("seaside", kind="storyboard"), entry("b", url="https://example.com/b.nvaddon"),
    entry("c", url=catalog.RELEASES + "../../../evil/x"), entry("d", sha256="zz"), entry("e", name="not a table")])
def test_a_bad_entry_is_left_out_and_the_rest_stay(monkeypatch, bad):
    serve(monkeypatch, [bad, entry()])
    assert [a["id"] for a in ask()["addons"]] == ["sunset"]


@pytest.mark.parametrize("page", [b"<html>404</html>", b"[]", b" " * (catalog.INDEX_BYTES + 1)])
def test_an_unusable_index_is_one_error(monkeypatch, page):
    monkeypatch.setattr(catalog, "_open", lambda url: io.BytesIO(page))
    reply = ask()
    assert reply["success"] is False and "add-on list" in reply["error"]


def test_offline_is_one_error(monkeypatch):
    def offline(url):
        raise OSError("no network")
    monkeypatch.setattr(catalog, "_open", offline)
    reply = ask()
    assert reply["success"] is False and "add-on list" in reply["error"]
```

Add one more test with a real built-in folder (not under `no_built_ins`, so put it in the style of
`test_registry.py`): `listing()` given a `Found` holding a built-in `voice` with id `robot` omits a `robot` voice entry,
and given a built-in `storyboard` `walk` lists a `walk` storyboard entry as `"install"`.

- [ ] **Step 2: Run** `python -m pytest tests/addons/test_catalog.py -q`. Expected: FAIL, no module `services.addons.catalog`.

- [ ] **Step 3: Implement `catalog.py` and the `addon_catalog` handler**

- An entry is valid when: id matches `manifest._ID`; `name` is a dict with a text `en`; `version` is text; `api` is in
  `SUPPORTED_API`; kind is in the listed kinds (Global Constraints); `sha256` is 64 hex characters; `url` starts with
  `RELEASES` and holds none of `..`, `\`, `%`. The first entry of an id wins.
- Omit an entry when a built-in has its id and (the built-in runs code, or the entry's kind is not a data kind).
- `state`: not found, or only the built-in -> `install`. Both versions dotted integers -> `update` only if the catalog's
  is higher; otherwise `update` whenever the two differ.
- `entries()` turns `OSError` and `ValueError` (and a non-list `addons`) into
  `ManifestError("the add-on list could not be loaded: ...")`.
- Add `"addon_catalog"` to `ADDON_ACTIONS` and `_HANDLERS`; `main.py` needs no change.

- [ ] **Step 4: Run** `python -m pytest tests/addons -q`. Expected: PASS.

- [ ] **Step 5: Commit** `feat: add-on catalog listing`

### Task 2: Install from the catalog

**Files:**
- Modify: `services/addons/catalog.py`, `services/addons/install.py`, `services/cli/addon_commands.py` (under `src-tauri/src-python/`)
- Modify: `src-tauri/src/commands/python.rs` (`UTILITY_MODES`), `src/services/sidecar.ts` (`READ_ONLY_MODES`)
- Test: `src-tauri/src-python/tests/addons/test_catalog.py`

**Interfaces:**
- Consumes: Task 1's `entries()`, `_open`, `RELEASES`.
- Produces:
  - `catalog.download(addon_id: str, folder: Path) -> Path`
  - `install(archive, addons_dir, allow_code=False, taken=frozenset(), expect_id: str | None = None) -> Manifest`
  - action `addon_install_catalog {id, confirmCode}` -> the same reply as `addon_install`.

- [ ] **Step 1: Write the failing tests** (append to `test_catalog.py`)

```python
def nvaddon(manifest):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as bundle:
        bundle.writestr("addon.json", json.dumps(manifest))
    return out.getvalue()


def offer(monkeypatch, manifest, sent=None, **change):
    data = nvaddon(manifest)
    item = {**entry(manifest["id"], manifest["kind"], manifest["version"], data), **change}
    serve(monkeypatch, [item], {item["url"]: data if sent is None else sent})


def get(ident="sunset", confirm=False):
    return addon_commands.run_addon_action("addon_install_catalog", {"id": ident, "confirmCode": confirm})


def test_a_listed_addon_installs(folder, monkeypatch):
    offer(monkeypatch, THEME)
    assert get()["success"] and (folder / "sunset" / "addon.json").is_file()


@pytest.mark.parametrize("sent", [b"", b"not the file"])
def test_a_wrong_or_cut_off_download_keeps_what_is_installed(folder, monkeypatch, sent):
    make(folder, "sunset", {**THEME, "version": "0.9.0"})
    offer(monkeypatch, THEME, sent=sent)
    assert "does not match" in get()["error"]
    assert "0.9.0" in (folder / "sunset" / "addon.json").read_text(encoding="utf-8")


def test_a_download_over_the_limit_is_refused(folder, monkeypatch):
    monkeypatch.setattr(catalog, "MAX_BYTES", 10)
    offer(monkeypatch, THEME)
    assert "too large" in get()["error"] and not (folder / "sunset").exists()


def test_an_id_that_is_not_listed_is_refused(monkeypatch):
    serve(monkeypatch, [])
    assert "not in the add-on list" in get()["error"]


def test_a_file_with_another_id_is_refused(folder, monkeypatch):
    data = nvaddon({**THEME, "id": "other"})
    item = entry(data=data)
    serve(monkeypatch, [item], {item["url"]: data})
    assert get()["success"] is False and not (folder / "other").exists()


def test_code_calling_itself_a_theme_still_asks(folder, monkeypatch):
    offer(monkeypatch, {**VOICE, "id": "robot"}, kind="theme")
    assert "needs the user's confirmation" in get("robot")["error"]
    assert get("robot", confirm=True)["success"]


def test_an_update_of_a_switched_on_code_addon_is_switched_off(folder, monkeypatch):
    make(folder, "robot", VOICE)
    addon_commands.run_addon_action("addon_enable", {"id": "robot", "enabled": True})
    offer(monkeypatch, {**VOICE, "version": "2.0.0"})
    assert get("robot", confirm=True)["success"] and "robot" not in enabled_ids()
```

Imports to add: `zipfile`, `from services.addons.loader import enabled_ids`.

- [ ] **Step 2: Run** `python -m pytest tests/addons/test_catalog.py -q`. Expected: new tests FAIL, unknown action.

- [ ] **Step 3: Implement**

- `download`: take url and sha256 from a fresh `entries()` (unknown id -> `ManifestError("<id>: not in the add-on list")`);
  stream into `folder/<id>.nvaddon` in 1 MB chunks, counting against `MAX_BYTES` (imported from `install`), hashing as
  it goes; a mismatch -> `ManifestError("<id>: the download does not match the add-on list")`; `OSError` ->
  `ManifestError("<id>: download failed: ...")`.
- `install`: when `expect_id` is given and `manifest.id` differs, raise `ManifestError` before anything moves.
- `addon_commands`: move the body of `addon_install` into `_install(path, confirm, expect_id=None)`, so both actions share
  the `taken` and `_switch_off` rules. `addon_install_catalog` downloads into a `tempfile.TemporaryDirectory()` first.
- Add `"addon_catalog", "addon_install_catalog"` to `UTILITY_MODES` and `READ_ONLY_MODES`, so neither stops a running job.

- [ ] **Step 4: Run** `python -m pytest tests/addons -q` (PASS), `cargo check` in `src-tauri` and `npx tsc --noEmit` (both clean).

- [ ] **Step 5: Commit** `feat: install add-ons from the catalog`

### Task 3: "Browse" section and docs

**Files:**
- Create: `src/components/ui/settings/AddonCatalog.tsx`
- Modify: `src/components/ui/settings/AddonsTab.tsx`, `src/locales/{en,ja}/messages.po` (and compiled files)
- Modify: `docs/addons/README.md`, `docs/CONTRACTS.md` (the "Add-ons" modes row), `.agents/CODEMAP.md` ("Add-ons" section)

**Interfaces:**
- Consumes: `callSidecar("addon_catalog", {lang: i18n.locale})`, `addon_install_catalog {id, confirmCode}`.
- Produces: `AddonCatalog({ installed, onInstall }: { installed: Addon[]; onInstall: (id: string) => Promise<unknown> })`

- [ ] **Step 1: `AddonCatalog.tsx`**
  - Asks for the list on mount and again when `installed` changes (that is how a state updates after install or remove).
  - A `Section` titled `Browse`; one `Row` per add-on: title `name version`, description, `secondaryButton` labeled
    `Install` or `Update`; `installed` shows muted text `Installed` instead.
  - A code add-on with state `update` adds `Switch it on again after updating.` to its description.
  - While an install runs, all its buttons are disabled.
  - A failed list shows `The add-on list could not be loaded.` in the section; an empty one shows `Nothing to add yet.`

- [ ] **Step 2: `AddonsTab.tsx`**
  - Render `AddonCatalog` after the installed sections.
  - Generalize the confirm flow: `needsConfirm` holds a `() => void` retry instead of a path, and one helper sends
    `mode, payload` with `confirmCode: false`, then asks and resends with `true`. "Install from file" and the catalog
    both use it, so the "This add-on runs code" dialog is unchanged.

- [ ] **Step 3:** `npm run extract`, add the Japanese strings, `npm run compile`, `npx tsc --noEmit`. Expected: clean,
  no new untranslated `ja` entry.

- [ ] **Step 4: Check in the app** (`npm run tauri dev`, restart if already running, since Rust changed). Settings >
  Add-ons shows Browse; until the catalog repo exists it shows the "could not be loaded" line and the rest of the tab works.

- [ ] **Step 5: Docs.** In `docs/addons/README.md` add "Publishing to the catalog": `pack.py`, then
  `certutil -hashfile <file> SHA256`, upload as a release asset tagged `<id>-<version>`, add the entry to `index.json`
  by pull request (copy the example from the spec), never replace a published file, bump `version` to publish a change.
  State that the repo needs two-factor sign-in and a protected `main`, because there is no signature. Add the two modes
  to `CONTRACTS.md` and one line to `CODEMAP.md`.

- [ ] **Step 6: Commit** `feat: browse add-ons in Settings`

---

## After the tasks (needs the user)

Creating the public repo `AnpTeam/navivi-addons` with an `index.json` is outward-facing: ask first. Until then the install
path is proven only by tests; do one real install from the live repo once it exists.
