# Writing Navivi add-ons

An add-on is a folder (or a `.nvv.addon` file, a zip of one) that adds something to the video maker: a card theme, a narration voice, a photo effect.
Navivi finds it on start-up and offers it where the built-in ones are offered. The design and its reasons are in
`docs/ADDON_PLAN.md`; this folder is the author's side.

## Kinds

| `kind` | What it adds | Runs code | Page | Status |
|---|---|---|---|---|
| `voice` | a narration voice | yes | [voice.md](voice.md) | works end to end |
| `clip-effect` | a motion for a stop's photo | yes | [clip-effect.md](clip-effect.md) | works end to end |
| `scene` | a part of the video | yes | [scene.md](scene.md) | the scene list is built in; **third-party scene add-ons are not loadable yet** |
| `theme` | colors and artwork of the cards | no | [data.md](data.md#theme) | works end to end |
| `card-style` | the HTML/SVG of a card | no | [data.md](data.md#card-style) | works end to end |
| `storyboard` | the beats and flags of an overview style | no | [data.md](data.md#storyboard) | works end to end |
| `component` | an item a user can put in a HUD banner | no | [data.md](data.md#component) | works end to end |
| `script-writer` | writes the narration script | yes | - | only the built-in Ollama writer; **third-party writers are not used yet** |
| `importer` | reads another track format | yes | - | only the built-in GPS reader; **third-party importers are not used yet** |

A *data* add-on holds only files (JSON, HTML, SVG) and can never run code. A *code* add-on is a Python program on the user's computer.

## Folder

```
my-addon/
  addon.json      required, at the top
  main.py         code add-ons: the module named by "entry"
  tests/          optional: `addon_check` runs it with pytest
  ...             anything else the add-on reads itself (assets, locales)
```

Install location: `Documents/Navivi/Addons/<id>/` (the `NAVIVI_ADDONS_DIR` environment variable points elsewhere). The app also reads
`services/addons/builtin/` (the built-in voice, Kokoro, and the other built-in add-ons). The team's own downloadable add-ons are in the repo's `addons/` folder.

## addon.json

```json
{
  "id": "silent-voice",
  "name": "Silent voice",
  "version": "1.0.0",
  "api": 1,
  "kind": "voice",
  "entry": "main:SilentVoice",
  "renderVersion": 1,
  "settings": {
    "secondsPerCharacter": {"type": "number", "default": 0.08, "min": 0.01, "max": 0.5, "step": 0.01}
  }
}
```

| Field | Rule |
|---|---|
| `id` | required; lower-case letters, digits and `-`, starting with a letter or digit (`[a-z0-9][a-z0-9-]*`). It names the folder, the cache keys and the preset `addon:<id>`. Never reuse another add-on's id: the first one found wins, the second is reported as a problem. A *data* add-on may take a built-in data id (a theme `sea` replaces the built-in `sea`); a code add-on may not take over a built-in one. |
| `name`, `version` | required, non-empty text |
| `kind` | one of the kinds above |
| `api` | required whole number, the SDK version you wrote for (see Versions) |
| `entry` | code kinds only, `"module:Class"`. The module is one file, `<folder>/<module>.py` (dots mean sub-folders); it may not leave the folder. A data add-on must not have `entry`. |
| `renderVersion` | whole number from 1, default 1. Part of every cache key: raise it whenever your output changes, or old results are reused. |
| `python_deps` | optional list of plain requirements (`"pypdf>=4"`; no options, URLs or paths), code add-ons only. Installed with uv into the app's Python when the add-on is installed; if that fails the add-on is not installed. |
| `requires_browser` | optional `true`: the headless Chromium used for drawing is downloaded once at install if it is missing. |
| `settings` | optional object, below |

Other keys (the plan mentions `needs`) are ignored today.

### settings

Each setting is `"name": {spec}`. The app builds a form from it, and a value from a project is checked against it: a wrong or unknown
value is dropped and the default is used. Your code gets the checked values (`ctx.settings`, or `settings=` for a voice).

| `type` | Value | Spec |
|---|---|---|
| `number` | number | `default`; optional `min`, `max`, `step` (a form hint) |
| `text` | string | `default` |
| `switch` | true/false | `default` |
| `choice` | one of a list | `choices` (non-empty list of strings), `default` must be in it |

The `default` is required and must fit the type. The setting's name is its label in the form.

## Turning an add-on on

Data add-ons work as soon as their folder is there. A code add-on is imported only if its id is in
`Documents/Navivi/Addons/enabled.json`:

```json
{"enabled": ["silent-voice", "slow-zoom"]}
```

The app's settings screen writes this file; until it does for you, edit it by hand. Only that file counts: a project, a `.nvv` or a
`job_config.json` can never turn an add-on on.

## Security rules for authors

- Installing a code add-on asks the user to confirm it "can read and change files on this computer". Write in your description what it does.
- Import only `services.addon_sdk` (the interfaces) and the standard library or packages you tell the user to install. Do not import other
  parts of Navivi (`JobConfigManager`, `tuning`): they change without notice, and `tests/addons/test_sdk.py` keeps the SDK itself free of them.
- Write only to the `output_dir` / `out` / `ctx.work_dir` you are given. Never touch the project's files.
- An add-on's failure is shown with its id and the render goes on without it where it can: raise a plain error message, do not swallow errors.
- Card HTML/SVG is filled in a sandbox with scripts off and the network blocked; do not rely on loading anything from a URL or a file path.
- A `.nvv.addon` is checked before anything is written: absolute paths, `..`, links, drive letters, `:` in a name, Windows device names
  (`CON`, `NUL`...) and two names differing only in case are all refused.

## Checking your add-on

```
cd src-tauri/src-python
python main.py addon_check <path/to/my-addon>
```

It prints one JSON object, `{"success": true/false, "checks": [{"name", "ok", "detail"}]}`, and exits 1 on failure. It works on any folder,
enabled or not (it imports your code, so only run it on a folder you trust). The checks:

| Check | When |
|---|---|
| `manifest` | always: `addon.json` is valid |
| `load` | code add-ons: the class named by `entry` imports |
| `protocol` | the class has what its kind needs (voice, clip-effect: an instance passes `isinstance` against the SDK protocol; scene: has `plan` and `render`) |
| `sample line` | voice: says "Hello from Navivi." into a temp folder and checks the WAV |
| `sample clip` | clip-effect: renders 1 second from a generated test photo (skipped, with a note, when `ffmpeg` is not on PATH) |
| `tests` | if the folder has a `tests/` directory: runs `pytest` there (120 s limit), `detail` is the last lines of its output |

`docs/addons/examples/silent-voice` shows a `tests/` folder.

## Packaging a .nvv.addon

A `.nvv.addon` is a zip with `addon.json` at its top (not inside a sub-folder). Limits: 2000 files, 200 MB unpacked, no links. Full format: [FILE_FORMAT.md](FILE_FORMAT.md).
Installing a code add-on needs the user's confirmation; installing an id that already exists replaces it after the new one is checked.

```
python docs/addons/pack.py docs/addons/examples/silent-voice out/silent-voice.nvv.addon
```

`pack.py` zips the folder, leaves out `__pycache__`, hidden files and other `.nvv.addon` files, and fails if `addon.json` is missing.
The app installs it with the `addon_install` action (`python main.py addon_install '{"path": "...", "confirmCode": true}'`).

## Publishing to the catalog

Settings > Add-ons > Marketplace lists what `index.json` on `main` of `github.com/AnpTeam/navivi-addons` names. Only the Navivi team publishes.

1. Pack the add-on with `pack.py` (above).
2. Get its hash: `certutil -hashfile <file> SHA256`.
3. Upload the file as a release asset of that repo, tagged `<id>-<version>`.
4. Add the entry to `index.json` by pull request:

```json
{"addons": [{
  "id": "seaside-theme", "name": {"en": "Seaside", "ja": "海辺"}, "description": {"en": "...", "ja": "..."},
  "kind": "theme", "version": "1.0.0", "api": 1,
  "url": "https://github.com/AnpTeam/navivi-addons/releases/download/seaside-theme-1.0.0/seaside-theme.nvv.addon",
  "sha256": "..."
}]}
```

Never replace a published file: bump `version` to publish a change. An updated code add-on is switched off until the user switches it on again.
Listed kinds are `theme`, `card-style`, `component`, `voice`, `clip-effect`, and `storyboard` with id `walk`, `map` or `course`.
There is no signature, so whoever can write to the repo can offer code to users: it needs two-factor sign-in for the team and a protected `main`.

## Versions

`api` is the SDK version (`services/addon_sdk.API_VERSION`, now 1).

- Additive changes (a new optional method or setting type, a new kind) do **not** change it: an add-on written for `api: 1` keeps working.
- A breaking change raises `API_VERSION`. For one release after that the core still accepts the previous number
  (`SUPPORTED_API` in `services/addons/manifest.py` becomes `{API_VERSION, API_VERSION - 1}`); the release after drops it.
- An add-on that names a higher `api` than the app supports is refused with: "api: this add-on needs a newer Navivi (it says N, this app supports M)".

## Examples in this folder

| Folder | Kind | Used by |
|---|---|---|
| `examples/silent-voice` | voice | `tests/addons/test_example_addons.py`, `addon_check` |
| `examples/slow-zoom` | clip-effect | same (needs ffmpeg) |
| `examples/quiet-course` | storyboard | `tests/addons/test_storyboard_addons.py` |
