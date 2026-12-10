# Add-on Phase 7: move the built-ins into bundled add-ons

Status: **7.0 done, 7.1 built (install-over-an-older-build check and cue-list wiring still open); 7.2 built (same install check open); 7.3a done for the CPU (GPU repeatability not measured); 7.3b built (same install check open); 7.3c: LTX and Wan listed as add-ons, the `jumpcut` zoom style removed (7.3c done apart from the install check and a GPU render); 7.4a skipped; 7.4b built (same install check open); 7.4c built (same install check open).** Follows `docs/ADDON_PLAN.md` (phases 0 to 6 done). Facts below were read from the code on 2026-12-09. Revised the same day after an outside review; what the review said and what I checked is in "Review notes" at the end.

## Goal (decided 2026-12-09)
**Cleaner code, everything still ships.** Each feature lives behind an add-on interface, but the installer carries every built-in and a first run looks exactly as it does today. Nothing becomes an optional download, so "needs add-on" states and an installer split are out of scope.

## What the code does today
| Fact | Where |
|---|---|
| `services/addons/builtin/` holds 8 add-ons: voices `irodori`, `kokoro`, `qwen3`; scene `legs`; components `compass-dial`, `elevation-chart`, `hud-icon`, `progress-bar`. No clip effects, themes, card styles or storyboards. | `ls builtin` |
| Built-ins skip the `enabled.json` gate; a user folder may replace a built-in only if it runs no code. | `loader.py:37-39`, `registry.py:32` |
| Themes and card styles are files in `hudtheme/designs`; storyboards are `vdoprocessing/storyboards/*.json` (course, finale, leg, map, outro, walk). Data, but not add-on folders. | tree |
| Clip presets are dispatched by hardcoded names (`STILL_PRESET`, `ATTRACTION_JUMP_CUT_PRESETS`, `ATTRACTION_LTX_PRESETS`) plus `is_addon(pan)` for `addon:<id>`. | `img2vdo.py:445-450,880-893` |
| Jump cut is **hybrid**: a crop plus ffmpeg on the CPU, but the wide shot is SDXL-outpainted when `ATTRACTION_AI_SURROUNDINGS` (default `True`) and CUDA is available. | `jump_cut.py`, `tuning.py:880` |
| Overview styles: `overview_style()` still switches on `tuning.OVERVIEW_STYLES = (walk, course, map)`; the registry holds built-ins only. | `overview_script.py:55`, `overview_style.py:6` |
| Kinds `importer` and `script-writer` are accepted in `KINDS` but nothing consumes them; third-party `scene` add-ons are not loadable. | `manifest.py:14`, `docs/addons/README.md` |
| The installer stages the whole `src-python` tree (`installer-staging/src-python`), and the setup program keeps a file list so files that are no longer shipped get removed on update. Not read: the staging script's filters. | `tauri.installer.conf.json`, `setup/src/install.rs` |

## Rules for every phase
1. **Old projects keep working.** Presets and styles are stored as plain ids (`"parallax"`, `"walk"`) or `addon:<id>`. A moved built-in keeps its id.
2. **Cache keys do not change.** They contain `renderVersion` and the preset key (`"c3"` for the CPU clip).
3. **The installer still bundles every built-in**, and no feature may depend on a user installing something.
4. **Frames must match.** Run `tests/framediff.py` on the changed tree and compare against the baseline. A golden that needs updating: stop and ask.
5. `PIPELINE_STAGES` stays 7 (`tests/test_pipeline_stages.py`). A new sidecar mode goes in `UTILITY_MODES` (`commands/python.rs`) and needs a Rust rebuild.
6. Port a built-in to each interface before publishing the interface.
7. **Every phase that moves files also updates the packaging and ends with a packaged-build check** (the files are in the installer tree, no duplicate copy, an update removes the old path). A dev checkout passing every test does not prove the installer works.
8. **Saved projects keep plain ids.** A project saved after a preset becomes an add-on still stores `"parallax"`, not `addon:<id>`; the alias is resolved where the preset is dispatched, never where `_clip_key` is made. Otherwise a re-saved project misses its caches and an older build cannot open it.

## Phases, in the order to do them
| # | Move | Effort | Risk to old projects | Exit gate |
|---|---|---|---|---|
| 7.0 | Frame baseline of the current build | S | none | **done** (below) |
| Pre-7.1 | Written checklist of every built-in id and the installer's staging filters and file list (no hosted templates exist) | S | none | **done** (below) |
| 7.1 | Themes, card styles, storyboards into built-in add-on folders (data, no code) | M | low | framediff matches the baseline; a test that `Addons/` > `Styles` > built-in; packaged-build check |
| 7.2 | TTS: move each engine's `*_setup.py` and `*_server.py` into its voice add-on folder | M | low-medium | `tests/test_tts_engines.py` (order pinned, line 213), `tests/test_pipeline_stages.py`; a test that a user folder with a built-in's id (`kokoro`) cannot replace it with code; packaged-build check |
| 7.3a | Audit `img2vdo.py` **and its sibling modules** (`parallax_generator`, `jump_cut`, `local_pan_generator`, `ltx_keyframed`, `comfyui_i2v_client`, `shot_builder`, `slow_move`...); add a CPU clip scenario to framediff and prove it stable with two runs; check whether GPU output is repeatable (two runs on the target GPU) | M | none | stable CPU clip baseline; a written GPU verification strategy |
| 7.3b | Port the simplest CPU preset (`STILL_PRESET`) together with the alias table as one small slice, then CPU parallax (`"c3"`). Add the negative test: `_clip_key` gives byte-identical hashes for legacy ids before and after alias registration | L | **medium** | `golden/clip_keys.json` byte-identical; `golden/clip_dispatch_*.json` and the CPU clip scenario pass; override-trust test for a built-in effect id; packaged-build check |
| 7.3c | Port the GPU effects: LTX, Wan/ComfyUI, and jump cut (hybrid, so it goes here); wire the clip-preset cue category | L | **medium-high** | full `tests/test_clip_characterization.py`; GPU strategy from 7.3a (exact hashes if repeatable, else dispatch goldens plus a similarity threshold); `main-a.json` framediff; packaged-build check |
| 7.4a | ~~Generated settings forms for non-voice kinds (ADDON_PLAN 5.2)~~ **skipped** (user, 2026-12-10): banner components already have forms; only installed clip effects lack one, and none with settings is known | n/a | n/a | not planned for now |
| 7.4b | `importer`: port `gpsparser` first, design binary lookup for `gpsbabel` into the interface | M | low | importer tests; packaged-build check |
| 7.4c | `script-writer`: port the Ollama writer first | M | low | writer tests; clean first-run check and bundle size |
| 7.5 | ~~Optional features as installs~~ **dropped** by the decision above. Street photos, heatmap, upscaling and furigana stay in the core | n/a | n/a | not planned |
| 7.6 | Overview styles and scenes loadable from third parties | L | n/a | **deferred**: needs a sandboxing and security design |

Order change from the first draft: TTS now goes before clip effects (medium risk before medium-high). TTS does **not** rehearse the clip path: it moves out-of-process server files and may touch Rust `UTILITY_MODES`, while clip effects are in-process Python dispatch.

Frontend cue lists (ADDON_PLAN 4.4) are wired **one category at a time as its kind enters the registry** (data cues in 7.1, clip presets in 7.3c), so no phase needs a temporary two-source fallback.

## 7.0 result (2026-12-09, on `main` at `9c106a0e`)
- **Frame baseline taken and stable.** `tests/framediff.py` rendered 7 scenarios twice (overview walk / map / course / course themed, three leg runs, about 38,000 frame hashes) and `framediff_compare.py` reported "videos unchanged: 7 scenarios match". Baseline: `.agents/scratch/framediff/main-a.json` (local, not in git). Compare a changed tree against it, running the tool from a checkout of the same commit.
- **Gap: framediff has no clip scenario** (overviews and legs only). Attraction clips are pinned by `tests/test_clip_characterization.py` (`golden/clip_keys.json`, `golden/clip_dispatch_*.json`). 7.3a adds the CPU clip scenario.
- **Alias table: no code yet.** It lands in 7.3b with the first preset that moves, so it has a caller (rule 8).

## Pre-7.1 checklist (done 2026-12-09, read from the code)

**Hosted templates: there are none.** The "blank app that imports templates" idea is only a recommendation in ADDON_PLAN section 11 ("not yet accepted"); nothing in the repo or the app is hosted. So the audit has no templates to check. What exists instead is the ids already saved inside users' own projects, listed below; those are what Phase 7 must keep.

| Kind | Built-in ids (today) | Where stored | Where it lives now |
|---|---|---|---|
| Themes | `dark`, `light`, `sea`, `mine` (all four ship in git) | `settings.theme`, `hud.theme` | `hudtheme/themes/<id>/` (theme.json + svgs) |
| Card styles | `default` for each card: backdrop, compass, custom, ferry, leg_rail, modes, next, outro, place, strip, title, totals; art `katsuragi` for backdrop, pattern, scene; shared `parts` | `hud.json` per-card `"style"` | `hudtheme/designs/<card>/<style>.html` |
| Storyboards | course, finale, leg, map, outro, walk | `settings.overview_style` (walk, course, map) | `vdoprocessing/storyboards/*.json` |
| Overview styles | `walk`, `course`, `map` | `settings.overview_style` | `tuning.OVERVIEW_STYLES` |
| Clip presets | `none`, `panleft`, `panright`, `panup`, `pandown`, `zoomin`, `zoomout`, `walkin`, `walkback`, `walkai`, `walkthrough` (normalised by `camera_pan.normalize_camera_pan`) | per photo in the stop's `imagePans` | hardcoded in `img2vdo.py` and `tuning.py` |
| TTS engines | `irodori`, `qwen3`, `kokoro` | `settings.tts.engine` | already add-ons in `addons/builtin`, order in `tuning.TTS_ENGINES` |

**Installer packaging (`scripts/stage-installer.mjs`, `tauri.installer.conf.json`, `setup/src/install.rs`):**
- The whole `src-python` tree is copied, so a moved data file ships. Nothing needs adding to the Tauri config.
- **Trap:** the copy skips any folder named `bin`, `tests`, `data`, `frames`, `logs`, `.venv`, `__pycache__`, `.pytest_cache` **at every depth**, and any file matching `*.pyc`, `pytest.ini`, `ruff.toml`, `requirements*.in`, `requirements-test.txt` or the secret patterns (`.env`, `*.key`, `*.pem`, `credentials*.json`, `secrets*.json`). An add-on id is allowed to be `data`, `bin` or `tests`, and a built-in add-on folder's own `tests/` is dropped. None of the trees Phase 7.1 and 7.2 move contains such a folder (checked), so nothing is lost today, but 7.1 must add a check in the staging script that fails when a moved file is skipped.
- The staging step ends with `assertNoSecrets`; it needs no change.
- The setup program writes a file list (`FILE_LIST`) and merges it on update, removing paths that are no longer shipped and keeping user files; a moved file should be removed at its old path and added at its new one. **Not tested:** run it once on a real update before 7.1 is called done.
- Packaged-build check for each phase: `npm run stage:installer`, then confirm the moved files are in `src-tauri/installer-staging/src-python`, then `npm run build:setup -- --skip-app` and install over an older build.

**Open question for the owner:** the `mine` theme ships in git. Is it a real built-in or a personal one? If personal, 7.1 should not turn it into a built-in add-on.

## 7.1a result (themes, 2026-12-09)

`dark light mine sea` moved to `services/addons/builtin/<id>/` with an `addon.json`. `model.builtin_theme_folders()` lists them; `layout.fingerprint` still hashes them as before (`tests/test_hud_fingerprint.py` pins the four values, recorded before the move). conftest now keeps the data built-ins (theme, card-style, storyboard) visible to every test; tests that count add-ons use the `no_built_ins` fixture. Full pytest 2275 green; framediff matches `main-a.json` (7 scenarios). `stage-installer.mjs` now fails if any built-in add-on file is missing from staging (40 files staged). Not yet done: real install-over-older-build test.

## 7.1b result (card designs and storyboards, 2026-12-10)

`hudtheme/designs/` moved whole to `services/addons/builtin/default-cards/` (kind `card-style`); it still ranks below the user's Styles folder. The `walk`, `map` and `course` storyboards moved to `addons/builtin/<id>/storyboard.json`. `finale.json`, `leg.json` and `outro.json` stay in `vdoprocessing/storyboards/`: they are not overview styles, and as `storyboard` add-ons they would be offered as styles. Full pytest 2279 green, theme fingerprints and storyboard keys unchanged, framediff matches a baseline taken at `0c51c0b3` (7 scenarios), moved files present in installer staging. Not done: install-over-older-build test; wiring the script editor's cue list (ADDON_PLAN 4.4) to `overview_cues`.

## 7.2 result (voice engine files, 2026-12-10)

`irodori_setup.py`, `kokoro_setup.py`, `kokoro_server.py`, `qwen3_setup.py` and `qwen3_server.py` moved from `services/tts/` to their add-on folders (names kept: the server's process marker matches the file name). What the installers share (`find_uv`, `_run`, `pick_backend`, `TORCH_INDEX`) went to `services/engine_setup.py`, so the video AI installer and the Voice tab do not import from voice add-ons. The server script path is built from the app's own folder (`_VenvEngineClient.server_script`), never from a user add-on (tested). Sidecar action names unchanged, so no Rust change. Full pytest green, ruff clean, files present in installer staging, one live Kokoro line generated from the new location. Not done: install-over-older-build test; a live Qwen3 line; running any of the three installers for real.

## 7.3a result (clip audit, 2026-12-10; GPU measurement not run)

**CPU clip baseline.** `tests/framediff.py ... clips` is a new scenario, `clips_cpu`: still, two flat pans, two depth walks and the two `dolly` zooms through `clips.render`, with a made-up depth map and no LaMa model (no download). Two runs of `662fdd66` matched (168 frames). Local baseline: `.agents/scratch/framediff/clips-662fdd66-a.json`. Not covered: `jumpcut` (below), Wan, LTX, AI surroundings, `shots`.

**The effects are already split** (Phase 2.3): `vdoprocessing/clips/{still,addon,parallax,jump_cut,ltx,shots,wan}.py`, tried in that order, each with `handles` / `render` / optional `key_bytes`. What 7.3b moves is those modules plus an alias table; `img2vdo.py` keeps the shared work (plan, keys, duration fit, join).

| Module | Used by | So |
|---|---|---|
| `camera_pan` | `img2vdo`, `clips`, `parallax_generator`, `ltx_keyframed`, `shot_builder`, `slow_move`, `comfyui_i2v_client`, attraction step | core |
| `parallax_generator` | `clips/parallax`, `ltx_keyframed`, `shot_builder`, `move_picker` | core |
| `jump_cut` | `clips/jump_cut`, `ltx_keyframed` | core, or split `outpaint` from the effect first |
| `local_pan_generator` | `jump_cut`, `ltx_keyframed` | core |
| `comfyui_i2v_client` | `clips/{ltx,wan}`, setup, pipeline steps, others | core |
| `ltx_keyframed` | `clips/ltx`, `img2vdo` | untangle from `img2vdo` before it can move |
| `shot_builder` | `clips/shots`, `img2vdo` | same |
| `slow_move`, `clip_worker` | `img2vdo` | core |

**Paths that tests with a mocked `subprocess` would not catch** if a module moved: `python -m services.vdoprocessing.{parallax_generator,jump_cut,clip_worker}`.

**GPU strategy (not measured: this PC has no CUDA and no ComfyUI).** Do not assume Wan, LTX or the SDXL surroundings repeat. 7.3c is gated on `golden/clip_keys.json` and `golden/clip_dispatch_*.json` (what is asked of which effect), plus, on a GPU PC, two renders of one project on the old commit with `--force` to see whether frames repeat: if they do, compare hashes with the new commit; if not, compare by eye and by similarity.

**Found, not fixed: the `jumpcut` zoom style fails in ffmpeg** (`concat`: the wide and tight shots differ in sample aspect ratio) for every photo size tried at 1280x704 with the AI surroundings off. The default style is `ltxv`, so no render uses it. A `setsar=1` on both shots should fix it; do that, and add the case to `clips_cpu`, before 7.3c ports the effect.

## 7.3b result, first slice (still photo, 2026-12-10)

`addons/builtin/still/` (kind `clip-effect`) wraps `clips/still.py`, which `clips.render` still calls directly: the same shape as the voices and the legs scene, so dispatch, goldens and clip keys are untouched and **no alias table was needed** (saved id `none` is handled where it always was; the table was meant for dispatch through the registry, which would hide the effect in tests and let the path differ from the app's). The editor's camera list now leaves built-in effects out, or it would offer `addon:still` and save a new id. Full pytest 2283, Vitest 610, `clips_cpu` matches, staged. 

**Second slice (CPU 3D move):** `addons/builtin/parallax/` wraps `clips/parallax.py` the same way. The camera move is the add-on's own `move` setting (the user's choice), so `ClipEffect.render` and the SDK are unchanged. 7.3b is done apart from the packaged install check.

## 7.3c result, first part (LTX and Wan, 2026-12-10)

`addons/builtin/{ltx,wan}/` wrap `clips/{ltx,wan}.py` the same way, each with a `move` setting. Nothing under `clips/` or `tests/golden/` changed, so real renders are as before; GPU frame repeatability is still unmeasured. `shots` is a generator setting, not a preset, so it gets no add-on. No clip-preset cue category was added: there is none in the code, and the editor's camera list already takes non-built-in `clip-effect` add-ons. The user no longer uses jump cut (2026-12-10), so the `jumpcut` zoom style was removed rather than fixed (the `setsar` note above no longer applies). Its goldens went with it (user's approval); the other clip keys are unchanged and `clips_cpu` matches. `jump_cut.py` keeps its name: it holds the AI wide frame LTX uses.

## 7.4b result (importer, 2026-12-10)

`addons/builtin/gps-files/` wraps `gpsparser` (`stays.read_file`, shared with `import_track`). New in the SDK: `Importer`, `Track` (points and named places; stay detection stays in the core) and `ImportContext.tool(name)`, which resolves only the names in `addons/tools.py` (`gpsbabel`). The core still calls the parser directly, so third-party importers are not used; wiring them needs the extensions in `addon.json` and the file dialogs, a separate decision. Not covered by the add-on: the Rust `convert_gps_to_gpx` command, which the map's file import uses. Found: no frontend code calls the `import_gps_track` action.

## 7.4c result (script writer, 2026-12-10)

`addons/builtin/ollama/` wraps `overview_script.ollama_generate`. The SDK's `ScriptWriter.write(prompt, max_chars, ctx)` is the shape the core already uses, not the draft `write(route, language)` in ADDON_PLAN 4.4: the core builds the prompt and checks the answer. The core still picks the model itself, so third-party writers are not used. Not covered: online providers (`online_llm`) and the editor's own Ollama calls (`ollamaApi.ts`). Bundle size is unchanged apart from these small files; the clean first-run check is part of the open install check.

## Review notes (2026-12-09)
An outside review made 14 points. Taken: GPU output may not repeat across runs (the 7.0 stability check proved only CPU scenarios); packaging checks in every phase that moves files; alias table merged with the first ported preset; the saved-id contract (rule 8) and the negative `_clip_key` test; sibling modules in the audit; cue lists wired per kind; one up-front id audit; 7.4 split in three; override-trust and precedence tests; 7.5 and 7.6 numbering kept. Checked and changed: the review guessed jump cut might be pure CPU, but it is hybrid (CPU crop, GPU outpainting by default), so it goes with the GPU group. Checked and softened: packaging is a wholesale copy of `src-python`, so moved files should ship, but the staging filters and the update file list were not read, hence the Pre-7.1 checklist.

## Not checked
How much of `img2vdo.py` (4,685 lines across its siblings) is effect code versus shared code; the installer size; whether Wan/LTX output repeats between runs.
