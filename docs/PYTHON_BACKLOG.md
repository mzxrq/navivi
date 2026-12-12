# Python backlog: refactors, add-on moves, missing features

Date: 2026-12-11, branch `chore/irodori-v5`. Covers the 258 non-test `.py` files in `src-tauri/src-python`
(about 64,100 lines) plus the packaged add-ons in `addons/`.

This does not replace `REFACTORING_PLAN.md`, `ADDON_PLAN.md`, `BACKEND_GAPS.md` or
`superpowers/plans/navivi_architecture_modularization_advisor.md` ("the modularization plan" below). It gathers what
is still open; rows already in one of those plans say so.

Sizes: **S** = hours, **M** = a few days, **L** = a week or more.

## Decide first: how small should the installer get?

Two plans disagree, and part B depends on the answer.

| Direction | Source | Meaning |
|---|---|---|
| A. Everything ships; add-ons only clean up the code | `2026-12-09-addon-phase7-builtins.md` | Optional installs dropped (7.5) |
| B. Slim core; features install on demand | `navivi_architecture_modularization_advisor.md` (2026-12-10) | Remove heavy wheels and Chromium from first run |

**Recommendation: B, but only for parts with one user of a heavy library (B1 and B3).** Irodori, Qwen3, Wan and LTX
are already installed on demand. Splitting the card renderer or the 3D leg renderer costs far more than it saves.

## A. Refactors

| # | Item | Evidence | Size | Why |
|---|---|---|---|---|
| A1 | **Test done** (SDK move still open). Packaged add-ons import core internals, private names included (`_run`, `_download`, `_lab_stats`). Add a test that pins the allowed list, then move those names into `addon_sdk` | `addons/ltx/main.py`, `addons/irodori/main.py`, `addons/qwen3/main.py` | S (test), M (SDK) | An add-on installed earlier from the catalog keeps the old import after core renames it, and `api` in its manifest does not cover private names. `ADDON_PLAN.md` 4.1 forbids these imports |
| A2 | Engine names are still hard-coded outside the add-ons; read cost, install and voice facts from the manifest | `services/render_estimate.py:153`, `services/cli/voice_commands.py:54`, `services/tts/tts_config.py:109` | M | A new voice add-on needs core edits |
| A3 | Split the leg render function (288 lines, 55 parameters) using a settings and state object; `_record_leg` also takes 55 | `pydeckrecorder/pedestrian.py:553`, `:843` | M, needs a GPU check | The largest function left. `_leg_layers` (`:268`, 22 parameters) goes with it |
| A4 | Load the job config once and pass it down (about 30 `JobConfigManager(...)` calls), then remove the singleton | `videopipeline/*_step.py`, `services/cli/*` | M | `REFACTORING_PLAN.md` Phase 4, still open |
| A5 | Split `outrocard.py` (2,023 lines), `vdoexporter.py` (1,775), `img2vdo.py` (1,322), `route2vdo.py` (1,312), `overview_script.py` (1,258) | `services/vdoprocessing`, `services/localization` | M each | Hard to change safely |
| A6 | **Done.** Merge 4 copies of `_output_is_valid` | `route2vdo.py:47`, `spatial_renderer/leg_parts.py:44`, `overview_checkpoint.py:15`, `videopipeline/helpers.py:57` | S | Identical bodies |
| A7 | **Done** (`idle_watchdog.py` keeps its copy: it runs as a script). Merge 3 copies of `_kill_process_tree` and 2 of `_pidfile_pid` | `tts/idle_watchdog.py:35`, `tts/server_client.py:33,133`, `comfyui_i2v_client.py:126,608` | S | A process-cleanup fix must now be made 3 times |
| A8 | **Done** (the easing in `parallax_generator` and `course_timing` is a different curve). Merge smaller copies: `_ass_bgr`/`_bgr`, `_fmt_km`/`_fmt_distance`, `_ease`, `_number`, "read saved inputs" (3 copies), nested `merc_y`/`merc_lat` | `introclip.py:45`, `outrocard.py:289,1545`, `finale_step.py:51`, `paint.py:25`, `shapes.py:14`, `street_photos.py:95`, `overview_framing.py:66,92`, `leg_camera.py:180,226` | S | Identical bodies |
| A9 | **Done.** Give the 9 `except Exception: pass` blocks a log line (132 broad handlers in total; the rest were not reviewed) | `render_estimate.py` (3), `online_llm.py`, `ollama_memory.py`, `ffmpeg_tools.py`, `pydeckrecorder/browser.py`, `overview_plan.py`, `outro_step.py` | S | Failures there leave no trace |
| A10 | **Done:** only `websocket-client` leaves the install; the other two arrive through other packages. Check `pydantic`, `websocket-client`, `tqdm` and drop them if unused: no import found in `services/` or `addons/` | `requirements-runtime.in` | S | Less to download. `pydantic` still arrives through `ollama` |
| A11 | **Done.** Correct stale status text: the header says Phase 2 not started (it is done); Phase 3 boxes do not show that `_record_leg` fell from 1,663 to 126 lines (its exit rule is still unmet, see A3) | `docs/REFACTORING_PLAN.md` | S | Agents and people plan from it |

## B. Built-in to add-on

| # | Candidate | Weight it removes | Used by | Size | Note |
|---|---|---|---|---|---|
| B0 | **Prerequisite:** let an add-on declare Python packages and install them (modularization plan, Phase 3) | n/a | `services/addons/install.py` | M | Without it, B1 and B3 move code but not weight |
| B1 | Spoken-name check | `faster-whisper`, `ctranslate2`, `av` | `tts/name_check.py`, `localization/cue_alignment.py:72` | M | Cue alignment shares the model, so it needs a fallback |
| Keep | Sign lock (`rapidocr-onnxruntime`) | | `vdoprocessing/sign_lock.py`, called from `img2vdo.py:991,1011` | | Runs on CPU photo clips too (every preset but still and jump cut), not only AI ones |
| B3 | Script drafting from documents | `pypdf` | `services/documents.py` | S after B0 | Small gain |
| B4 | Optional, code tidy-up: the rest of the AI clip stack | little weight | `comfyui_i2v_client.py`, `comfyui_setup.py`, `upscale_step.py`, `jump_cut.py` | M | Do A1 first; `jump_cut` also serves the dolly zoom |
| B5 | **Done 2026-12-12** (`online-ai` built-in add-on). Optional, code tidy-up: online AI providers as `script-writer` add-ons, like Ollama | none | `localization/online_llm.py` | S | One path for all writers |
| B6 | Low: Kokoro as a packaged voice, like Irodori and Qwen3 | none at first run | `services/addons/builtin/kokoro` | M | It is the default engine, so first run still installs it. Worth doing only with A2 |
| Keep | Japanese word tools (`fugashi`, `unidic-lite`) | | `localization/japanese_words.py` | | The app is Japanese first |
| Keep | 3D legs, card renderer, Chromium | | `pydeckrecorder/`, `hudtheme/` | | Both need Playwright, so moving one saves no download |

## C. Features worth adding

C1 to C3 are already planned (modularization plan: guardrails 2 and 1, and `required_addons`) and still open.

| # | Feature | Evidence it is missing | Size | Why |
|---|---|---|---|---|
| C1 | **Done** (not tried in the running app). **Safe redo:** make new audio and clips beside the old ones, then swap | `src/hooks/useRenderSession.ts:444,487,500` delete first | M | A failed redo leaves the user with nothing |
| C2 | **Real bug fixed:** `imageAi` was not read back. Unknown fields are still dropped. Keep unknown stop fields when a project is opened | `src/utils/workspaceModel.ts:74` copies a fixed field list | S | A newer or add-on field is silently lost |
| C3 | Warn when a project needs an add-on that is not installed, and offer to install it | `vdoprocessing/clips/__init__.py` `package_missing` falls back quietly | M | The video differs and the user is not told why |
| C4 | Loudness normalization at export | no loudness filter in the voice or export code (`loudnorm`, `dynaudnorm`, `ebur128`) | S | Voice and music levels vary between videos |
| C5 | Chapter list for video sites, from the scene tag on timeline clips | no chapter output found | S | Cheap, uses data already written |
| C6 | Vertical 9:16 output | 1920x1080 assumed in `text_style.py`, `street_photos.py`, `parallax_generator.py`, `shot_builder.py` | L | Short-video sites. Every layout needs work |

C1 and C2 are not Python, but they protect what the pipeline produces.

## Suggested order

1. A1 (test only), C1, C2: prevent breakage and loss.
2. A6 to A11, C4, C5: small and safe.
3. The installer decision, then B0, B1 and B3.
4. A2, A4, then A3 and A5 as those files are next touched.

## Not checked

- No tests, renders or packaged build were run. `ruff check .` passes with the project's rules.
- Dependency weight was not measured in MB.
- The scan for long functions, duplicates and silent excepts covered `src-python` only, not `addons/` (about 1,500 lines).
- Duplicates are exact-body matches only; near-copies are not listed.
- The frontend and Rust were read only where a row cites them.
