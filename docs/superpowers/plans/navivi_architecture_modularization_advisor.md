# Navivi Architecture & Modularization Advisor

> **Purpose:** Engineering guide for AI coding agents (Claude) refactoring Navivi into a lightweight **Core + User-Selectable Add-ons** architecture.
> **Constraints:** Keep source files lean (document non-obvious behavior in `CODEMAP.md`), preserve backward compatibility with existing projects, and maintain graceful fallbacks when optional packages are absent.

---

## 1. Strategic Goal

Navivi already has a working add-on foundation (`services/addons/`, `services/addon_sdk/`, `AddonCatalog`, `AddonSettingsForm`), but heavy optional features remain hardwired into:
- The base installer (`tools/gpsbabel/`, bundled assets)
- First-run setup (`requirements-runtime.txt`, forced Playwright + Chromium download)
- Rust/TS mode whitelists (`UTILITY_MODES`, `INSTALL_MODES`, `READ_ONLY_MODES`)
- Core React screens (`VoiceSettings.tsx`, `ComponentsChecklist.tsx`, `WaypointEditor.tsx`)

**Objective:** Shrink the main application to a fast, Chromium-optional **Core**, and extract non-essential features into `.nvaddon` packages that users install on demand.

---

## 2. Core vs. Optional Package Boundaries

### Lean Core (Always Installed)
- Project Manager, Workspace state, Undo/Redo, Atomic Save (`job_config.json.tmp`)
- 2D Map Editor (standard routing, manual draw/bezier, GPX XML, JPG/PNG/MP4 media)
- Classic 2D Video Pipeline (`local_pan_generator.py`, classic titles/subtitles, FFmpeg exporter)
- Timeline Editor & Preview
- Add-on Manager (`services/addons/`, `AddonCatalog`, `AddonsTab.tsx`)

### Optional Packages (`.nvaddon`)

| Package ID | Features / Modules to Extract | Weight Removed from Core |
|---|---|---|
| `voice-kokoro`, `voice-qwen3`, `voice-irodori` | Engine setups, server scripts, voice lists, `render_estimate.py` cost formulas, engine-specific branches in `VoiceSettings.tsx`. | 2.5–4+ GB of venvs/models; removes hardcoded engine UI from core. |
| `clip-comfyui` | `comfyui_setup.py`, `ltx_keyframed.py`, `jump_cut.py`, `photo_sharpen.py`, `parallax_generator.py`. | 26 GB GPU workflow plumbing hidden from CPU-only users. |
| `ai-assistant` | `features/assistant/`, `AutoDirectorModal`, `services/ai/`, `ollamaApi.ts`, `online_llm.py`, `languageVersion.ts`, `services/documents.py` (`pypdf`). | LLM streaming, OAuth, PDF parsing, and chat UI. |
| `studio-illustrated` | `services/hudtheme/`, `default-cards`, `sea`/`mine` themes, `outro_themed.py`, `features/page/` (`PageLayoutEditor`, `page_compose.py`). | Jinja2 card rendering, layout editor, themed outro Chromium capture. |
| `renderer-3d` | `pydeckrecorder/` (3D tilted legs, WebGL2 headless capture) and 3D terrain heatmap rendering. | `pydeck` + headless browser capture. |
| `pack-japan` | `services/localization/japanese_words.py` (`fugashi`, `unidic-lite`), `utils/gsiPaths.ts` (GSI vector tile gap-closing & Topo). | Japanese NLP wheels in `requirements-runtime.txt` and Japan-only routing. |
| `helpers-media` | `tools/gpsbabel/` (FIT/TCX/KML), `services/imageconvert.py` (`pillow-heif` HEIC), `services/placePhotos.ts` (Wikimedia/Zone.Identifier), `ExportCsvDialog.tsx`. | GPSBabel binaries, `pillow-heif`, and extra import/export UI. |

> **Key Win — Defer Chromium:** Move Playwright + Chromium (~150 MB) out of `SetupGate` first-run setup. Treat it as a shared add-on runtime dependency installed only when a user enables `studio-illustrated` or `renderer-3d`.

---

## 3. Architectural Contracts to Implement

### A. Generic Rust/Python Add-on Dispatch
Eliminate the need to edit `UTILITY_MODES` / `INSTALL_MODES` (`src-tauri/src/commands/python.rs`) and `READ_ONLY_MODES` (`services/sidecar.ts`) for every new feature.

- **Utility slot (non-destructive, concurrent-safe):**
  `addon_action(addon_id: String, action: String, payload: Value)`
  Replaces per-feature modes like `card_styles`, `extract_words`, `tts_voices_list`, `tts_engines`.
- **Install slot (long-running, progress-streaming):**
  `addon_setup(addon_id: String, action: String)`
  Replaces `tts_install_*`, `comfyui_install`, `ollama_install`.
- **Security:** Rust verifies `addon_id` exists in the enabled registry before spawning Python; Python routes to the add-on's declared handler.

### B. Extended `addon.json` Manifest & `services/addon_sdk/`
1. **Manifest fields:**
   - `capabilities: string[]` (e.g., `["assistant", "page_layout", "kanji_scan", "importer:.heic"]`)
   - `python_deps?: string[]` (installed via `uv` into the runtime or an isolated venv during `addon_install`)
   - `requires_browser?: boolean` (triggers Playwright Chromium install if missing)
   - `settings_schema?: object` (rendered automatically by `AddonSettingsForm`)
2. **New SDK Protocols** (add to `services/addon_sdk/`, importing nothing from app internals):
   - `RouteRenderer` — plugs 3D `pydeckrecorder` into `render_step`.
   - `ScriptProvider` — plugs AI generation, document parsing, and translation into `WaypointEditor` and `ProjectManager`.
   - `MediaImporter` — registers file extensions (`.heic`, `.fit`, `.tcx`, `.kml`, `.pdf`) dynamically into `useFileActions`.
   - `LanguageTools` — registers tokenizers, furigana extractors, and path gap-closers.

### C. Frontend Code-Splitting & Capability Guards
- Expose `hasCapability(cap: string)` from `hooks/useAddons.ts`.
- Wrap optional UI suites (`AssistantPanel`, `PageLayoutEditor`, `AutoDirectorModal`, `LanguageVersionDialog`, `ExportCsvDialog`) in `React.lazy()` + `<Suspense>` so Vite splits them into separate chunks that stay unloaded until enabled.
- Make `VoiceSettings.tsx` and `ComponentsChecklist.tsx` manifest-driven: each `VoiceEngine` add-on supplies its own settings schema, voice list, speed bounds, and `render_estimate` cost parameters.

### D. Project Compatibility (`required_addons`)
- On save, write `required_addons: [{ id, kind }]` into `job_config.json`.
- On open, if a project references uninstalled add-ons, display a non-blocking banner with two actions:
  1. **Install missing packages** (queues them via `AddonCatalog`).
  2. **Open with Core fallbacks** (e.g., ComfyUI → `local_pan_generator`, themed HUD → classic HUD, missing voice → prompt/default).

---

## 4. Phased Migration Plan

Execute one phase at a time. Keep `npm run typecheck`, `npm test`, and `pytest` green after every phase.

### Phase 1: Decouple Existing Built-ins (Lowest Risk)
- [x] Remove hardcoded `irodori` / `qwen3` / `kokoro` conditionals from `VoiceSettings.tsx`, `ComponentsChecklist.tsx`, and `render_estimate.py`; read metadata from the `VoiceEngine` registry.
  - **Done, narrowed** (2026-12-10): Irodori and Qwen3 are add-on packages. The engine screens and the time estimate still name engines; making them manifest-driven moves to after Phase 2.
- [x] Extract `comfyui_setup.py`, `ltx_keyframed.py`, `jump_cut.py`, and `photo_sharpen.py` into a self-contained `clip-comfyui` `ClipEffect` add-on.
  - **Done, narrowed** (2026-12-10): Wan and LTX are add-on packages, and `ltx_keyframed.py` has moved to `addons/ltx`. `comfyui_setup.py`, the ComfyUI client, upscaling, `jump_cut.py` (still used by the dolly zoom and LTX) and `photo_sharpen.py` stay in core.
- **Done when (narrowed 2026-12-10):** Wan, LTX, Irodori and Qwen3 engine code lives in add-ons. The shared ComfyUI client, upscaling, Kokoro and the engine screens stay in core. Checked 2026-12-10: pytest 2326 passed, Vitest 613 passed, `tsc --noEmit` clean.

### Phase 2: Generic Sidecar Dispatch
- [x] Add `addon_action` (utility slot) and `addon_setup` (install slot) to `src-tauri/src/commands/python.rs` and `services/sidecar.ts`.
  - **Done, narrowed** (2026-12-12): both modes are listed once; Python (`cli/addon_commands.py`) runs `action_<name>` / `setup_<name>` on an enabled add-on's class (`callAddon`, `callAddonSetup` in `sidecar.ts`), and `loader.load` refuses one that is missing or not enabled, so Rust keeps no registry. The existing per-feature modes (`card_styles`, `extract_words`, `tts_install_*` ...) are not moved onto it yet.
- [x] Move stateless short calls (`estimate`, `tts_voice_preview`, `convert_images`) off the destructive `run_python_blueprint` slot so they never kill active jobs.
  - **Done** (2026-12-12): `tts_voice_preview`, `estimate` and `convert_images` are on the utility slot.
- **Done when:** Adding a new add-on action requires zero Rust changes.

### Phase 3: Slim the Base Installer & First-Run Venv
- [x] Remove `fugashi`, `unidic-lite`, `pillow-heif`, `pypdf`, and `playwright` from `requirements-runtime.txt`.
  - **Done for four, `playwright` blocked** (2026-12-12): `fugashi` + `unidic-lite` now come with the `pack-japan` add-on and `pillow-heif` + `pypdf` with `helpers-media` (`addons/`, installed through `python_deps`). Core degrades without them (pykakasi readings; HEIC and PDF say which add-on to install). `playwright` stays: the default route render, the cards and the outro all use headless Chromium, so removing it needs the `renderer-3d` / `studio-illustrated` split first.
- [x] Implement `python_deps` and `requires_browser` handling in `services/addons/install.py`.
  - **Done** (2026-12-12): the manifest reads both (`python_deps` only plain requirements, code add-ons only); `services/addons/deps.py` runs `uv pip install` and the one-time headless Chromium download from `addon_install`, and removes the add-on if either fails. A failed reinstall also removes the version it was replacing.
- [ ] Replace the long `ComponentsChecklist` in `SetupGate` with 2–3 starter presets (**Lightweight**, **AI Creator**, **Custom**) that queue packages from `AddonCatalog`.
  - **Not done** (2026-12-12): a UI redesign of `ComponentsChecklist`/`SetupGate` that needs the app run to check; with Chromium still first-run, presets would not make the install lighter yet.
- **Done when:** A fresh Lightweight install completes without downloading Chromium, GPSBabel, or Japanese NLP wheels.

### Phase 4: Frontend Code-Splitting & Remaining Extractions
- [ ] Guard `features/assistant/`, `features/page/`, and `LanguageVersionDialog` behind `hasCapability()` and `React.lazy()`.
  - **Partial** (2026-12-12): `React.lazy` + `Suspense` for `AssistantPanel`, `AutoDirectorModal`, `LanguageVersionDialog` and `PageLayoutEditor`, each mounted only when open (own chunks in the Vite build). Not done: `hasCapability()` (no add-on declares `capabilities` yet) and `ExportCsvDialog` (it listens for a window event, so it must stay mounted).
- [x] AI script generation out of core code (Python side).
  - **Done, narrowed** (2026-12-12): `localization/online_llm.py` moved to the installable `online-ai` add-on (`addons/online-ai`, a `script-writer`); `script_engine` finds it through the registry and falls back to local Ollama (with a log line) when it is missing or off. A project that picked an online provider gets the "add-ons not installed" toast on open. **Still to do outside this repo:** publish `online-ai` to the add-on index (`navivi-addons`), or nobody can install it. Not done: the `ai-assistant` frontend (`features/assistant`, `services/ai`, `AutoDirectorModal`, `ollamaApi.ts`) is bundled TypeScript an add-on cannot carry; it is only lazy-loaded. `overview_script.ollama_generate` and `documents.py` stay in core.
- [ ] Extract `studio-illustrated`, `renderer-3d`, `pack-japan`, and `helpers-media` into `.nvaddon` packages.
  - **Partial** (2026-12-12): `pack-japan` and `helpers-media` exist as packages (new kinds `language-pack`, `helper`) carrying the packages, not the code: `japanese_words.py`, `imageconvert.py` and `documents.py` stay in core and fall back. `gsiPaths.ts` and GPSBabel stay in core. Not done: `studio-illustrated` and `renderer-3d` (`hudtheme/`, `pydeckrecorder/`): the default pipeline and its goldens use them, so moving them needs a decision on a core fallback and likely golden updates.
- [x] Wire `required_addons` detection into `useWorkspace.loadProject`.
  - **Done, narrowed** (2026-12-12): not a saved list. On open, the add-on ids the project names (HUD theme, voice engine, `addon:<id>` photo moves) are derived (`utils/requiredAddons.ts`) and a toast names any missing or switched-off one; Python already falls back. No install/fallback buttons.
- **Done when:** Vite build outputs separate chunks for optional suites and opening a themed/AI project on a Core-only install gracefully offers install or fallback.

---

## 5. High-Priority Reliability Guardrails (Fix Alongside Refactor)

While touching these boundaries, resolve these known fragility points from `CODEMAP.md`:

1. **Single-source Waypoint schema:** Replace the two manual field lists in `fileSystem.saveProjectData` and `utils/workspaceModel.waypointsFromProject` with one shared schema (preserving unknown fields) + a round-trip unit test.
   - **Done** (2026-12-12): unknown fields of a saved stop are kept in `Waypoint.extra` and written back first (`workspaceModel.ts`, `fileSystem.ts`), with a test. The two field lists still exist; a single schema is not done.
2. **Atomic Redo Staging:** Stop deleting `.wav` / clip files before regeneration in `ReviewStep` and background redo. Write to `.navivi/staging/` and swap atomically on success.
   - **Done** (2026-12-12, found already in place): `useRenderSession.ts` sets files aside (`utils/setAside.ts`) and restores them if the run fails. Not through `.navivi/staging/`, but with the same effect.
3. **Pronunciation Cache Invalidation:** Hash post-dictionary spoken text (or matched dictionary entries) in `.wav.voice.json` so dictionary edits invalidate affected clips.
   - **Done** (2026-12-10, read in `audio_step.py`, not tested): the voice note records the spoken text and dictionary words.
4. **Auto-Prune Staged Imports:** Clean up `Documents/Navivi/Imports/<time>/` after files are copied into a saved project (or purge folders >7 days old on startup).
   - **Done** (2026-12-12): `services/pruneImports.ts` removes timestamped folders older than 7 days at startup.
5. **Single-Source Cross-Language Constants:** Consolidate duplicated defaults (`test1` vs `jvs004`, provider defaults in `providers.ts` vs `online_llm.py`, style math in `tuning.py` vs `utils/*.ts`) into a shared JSON contract verified by tests.
   - **Partial** (2026-12-12): the default voice now agrees (`jvs004` in both). Provider addresses and default models are now checked against each other by `test_online_llm.py` (no shared JSON file). The leg speeds, mode aliases and climb rate in `tuning.py` and `legEstimate.ts` are checked by `tests/utils/tuningParity.test.ts`; the caption box (`subtitleLook.ts` `CAPTION` vs `CAPTION_*`) is checked in the same file; the text-style math (`textStyle.ts`) is still duplicated and unchecked.

---

## 6. Agent Working Rules
- **Update `CODEMAP.md`** whenever a module moves into an add-on or a new SDK protocol is introduced; prune superseded chronological notes so the map stays canonical.
- **Never break the single-source `runtime_paths.py` rule** or leak API keys into `job_config.json` / `.nvaddon` archives.
- **Test both states:** For every extracted package, verify behavior when the package is **installed** and when it is **absent** (graceful fallback, no unhandled rejections or broken UI buttons).

---

## 7. Decided not to do (2026-12-12)
- **`hasCapability()` with a manifest `capabilities` field:** nothing needs it yet; add it when a second add-on must advertise an optional feature.
- **Moving `card_styles`, `extract_words`, `tts_install_*` onto `addon_action` / `addon_setup`:** these are core features, not add-on ones, so moving them adds churn and no benefit.
- **Single waypoint schema:** `Waypoint.extra` already keeps unknown fields; a shared schema is a large change with no current bug behind it.
- **Extracting `studio-illustrated` and `renderer-3d` (so `playwright` can leave the base install), and the setup presets:** blocked on golden updates, which CLAUDE.md says need a person to approve. Do this when someone can review the golden diff.
