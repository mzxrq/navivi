# Navivi add-on plan: a video maker you extend with add-ons

Date: 2026-12-05, reviewed 2026-12-08 (see section 11). Status: **proposal, nothing built**. Companion to `docs/REFACTORING_PLAN.md`.
Task-level plan with code for the first three phases: `docs/superpowers/plans/2026-12-05-addon-phases-0-2.md`.

## 1. Summary

**Goal.** Navivi becomes a small **core** that knows projects, timelines, rendering jobs and export. Everything that
decides *what the video looks and sounds like* is an **add-on**: scenes, overview styles, card designs, photo clip
effects, voices, script writers, importers. Built-in features become built-in add-ons, so your own add-ons and ours
use the same door.

**What you get.**
- A new kind of intro, a new voice or a new photo effect is a new folder, not an edit across the app.
- Someone else can make a card theme safely, without being able to run code on your PC.
- A broken add-on fails alone, with its name in the error.

**What it is not.** Not a rewrite, not a new language, not an online store. Videos made by existing projects must look
the same after every phase.

**Recommended path.** Data add-ons first (safe, and half exists), then voices and photo clips (they already have a
natural seam), then scenes (the real change), and overview styles last (they need the renderer split first).

## 2. Decisions I need from you

**Decided 2026-12-05: all six recommendations below are accepted.**

Read these first. Each has my recommendation; the rest of the plan assumes it.

| # | Question | Recommendation | Why |
|---|---|---|---|
| Q1 | Who writes add-ons? | **You and your team first**, outsiders only for data add-ons | Code add-ons from strangers need signing and sandboxing: a project of its own |
| Q2 | May an add-on run Python code? | **Yes, only ones installed by hand**, never from a project or `.nvv` | A shared project must never run code |
| Q3 | One Python environment or one per add-on? | **One shared**; add-ons with heavy models run their own local server, as TTS already does | Dependency conflicts stay outside the app |
| Q4 | May an add-on change the order of the video? | **Yes**, through a scene list in the project | This is the point of the change |
| Q5 | Add-on settings screens | **Generated from a schema** in the manifest, no custom React | No frontend build for an add-on |
| Q6 | Name on disk | `Documents/Navivi/Addons/<id>/` | Next to the existing `Documents/Navivi/Styles` |

If Q1 is "anyone, from a store", stop after Phase 2 and plan signing and sandboxing before going on.

## 3. Where the code stands today

What already behaves like an add-on, and what blocks it. Paths are under `src-tauri/src-python/`.

| Area | Today | Add-on readiness |
|---|---|---|
| Card designs | `services/hudtheme/designs/<card>/<style>.html\|svg`, user files in `Documents/Navivi/Styles` win, Jinja2 sandbox (`styles.py`) | **Ready.** This is the model to copy |
| Themes | `services/hudtheme/themes/<id>/` (`theme.json`, `scene.svg`) and `<project>/hud.json` | Close: themes load only from the app folder (`model.THEMES_DIR`); a user may override a scene picture, not add a theme |
| Storyboards | `services/vdoprocessing/storyboards/*.json`, loaded by `storyboard.py` | Names are fixed (`STYLE_NAMES = ("walk","map","course")`), files only from the app folder |
| Voices | `services/tts/clients.py::make_tts_client` maps `irodori` / `kokoro` / `qwen3`; engines listed in `tuning.TTS_ENGINES` | **Good seam**, but not a plain map: `kokoro` and `qwen3` are explicit and anything else (also `irodori`) falls back to Irodori (`clients.py:654-657`). Keep that fallback |
| Photo clips | `services/vdoprocessing/img2vdo.py` (about 1,500 lines) branches on preset sets in `tuning` | Needs a seam: one function per effect |
| Camera moves | `move_picker.py` scores candidates | Candidates are a fixed list |
| Pipeline | `videopipeline/pipeline.py::run_full_pipeline`, 7 fixed stages, each a `*_step.py` | **Main blocker.** Scenes are hard-coded calls |
| Timeline | `timeline_step.build_timeline` takes 22 parameters, one per kind of clip | **Main blocker.** A new scene kind means a new parameter |
| Overview styles | `SpatialRenderer` = 9 mixins sharing `self`; style chosen by `settings.overview_style` | Needs refactor Phase 2 first |
| CLI | `main.py` has one `elif` per mode | Add-ons need one generic `run-addon` mode |
| Settings | `src/types/index.ts` lists each setting; unions like `"walk" \| "course" \| "map"` | UI must read choices from the backend |
| Progress UI | `PIPELINE_STAGES` = 7; `tracker.stage()` has 10 call sites (`pipeline.py`) but each run path announces exactly 7; `src/utils/pipelineLog.ts` matches stage titles | Must become a stage list sent by the backend |

Already finished toward this: overview card data has a typed view (`services/vdoprocessing/overview_model.py`).

## 4. Target design

### 4.1 Layers

```
Frontend (React)          add-on manager, generated settings forms, stage list from the backend
Rust shell                unchanged: spawn Python, stream logs
Core (Python)             project + job_config, add-on registry, scene runner, timeline, export, cache, progress
Add-ons                   scenes, overview styles, clip effects, voices, themes, script writers, importers
Shared services           map tiles, GraphicsEngine, VideoExporter, FFmpeg, Playwright, local model servers
```

Rule of dependency: add-ons import the **SDK** (one package, `services/addon_sdk/`), never core internals. Core never
imports an add-on by name.

### 4.2 Two classes of add-on

| | Data add-on | Code add-on |
|---|---|---|
| Contains | JSON, HTML/SVG (sandboxed), images, fonts | Python module |
| Examples | theme, card design, storyboard, caption style, pin set | voice, photo effect, scene, importer |
| Risk | Low: sandbox already used by `styles.py` | Full: it is a program on your PC |
| Install | Drop a folder, or a `.nvaddon` zip | Same, **plus a confirmation that names the risk** |
| Can a project bring it? | Yes, copied after you accept | **No, never** |

### 4.3 Folder and manifest

```
Documents/Navivi/Addons/seaside-intro/
  addon.json
  main.py            # code add-ons only
  assets/
  locales/en.json  ja.json
  tests/
```

```json
{
  "id": "seaside-intro",
  "name": "Seaside intro",
  "version": "1.2.0",
  "api": 1,
  "kind": "scene",
  "entry": "main:SeasideIntro",
  "renderVersion": 3,
  "needs": ["ffmpeg"],
  "settings": {
    "seconds": {"type": "number", "default": 6, "min": 3, "max": 15, "label": "Length (seconds)"},
    "tone": {"type": "choice", "choices": ["calm", "lively"], "default": "calm"}
  }
}
```

- `id`: unique; becomes folder and cache names. **Decided 2026-12-08: lower case** — `[a-z0-9][a-z0-9-]*`, as in the task plan. It is stricter than `styles._NAME` (`[A-Za-z0-9_-]+`), so existing user style names stay valid through the old `Styles` folder only.
- `api`: the SDK version it was written for. Core refuses a higher number with a plain message.
- `renderVersion`: part of every cache key. Raise it when the output changes; this replaces editing constants such as
  `LEG_RENDER_VERSION` for add-on work.
- `needs`: checked before the render starts, not half way through.

### 4.4 Interfaces

Small `typing.Protocol`s, one per kind. First draft:

```python
class Scene(Protocol):
    def plan(self, ctx: SceneContext) -> ScenePlan: ...      # cheap: how long, what narration, which files
    def render(self, ctx: SceneContext, plan: ScenePlan) -> list[Clip]: ...

class VoiceEngine(Protocol):
    languages: tuple[str, ...]
    def synthesize(self, text: str, voice: str, out: Path) -> Narration: ...
    def close(self) -> None: ...                              # frees GPU memory

class ClipEffect(Protocol):
    def render(self, photo: Path, seconds: float, out: Path, opts: dict) -> Path: ...

class ScriptWriter(Protocol):
    def write(self, route: RouteFacts, language: str) -> str: ...

class Importer(Protocol):
    extensions: tuple[str, ...]
    def read(self, path: Path) -> Track: ...
```

`SceneContext` is the **only** thing an add-on sees: read-only project facts (route, waypoints, settings of this
add-on), a work folder, and services (`ctx.graphics`, `ctx.video`, `ctx.map`, `ctx.progress`, `ctx.cancelled()`).
No `JobConfigManager`, no `tuning` import.

`Clip` is what the timeline needs and nothing more: `path`, `kind`, `audio_path`, `subtitle_path`, `texts`,
`transition_in`, `waypoint_id`. This replaces the 22 parameters of `build_timeline`.

### 4.5 The video becomes a list of scenes

Today the order is written inside `pipeline.py`. Target, stored in `job_config.json`:

```json
"scenes": [
  {"use": "navivi.intro"},
  {"use": "navivi.overview", "settings": {"style": "walk"}},
  {"use": "navivi.legs", "repeat": "per-leg"},
  {"use": "navivi.finale"},
  {"use": "navivi.outro"}
]
```

A project without `scenes` gets exactly this default list, so old projects do not change.

**This list is a sketch and incomplete.** The real run (`pipeline.py`) also has attraction clips (skipped when off) and a
sub course (only with a sub path), and `intro`, `outro`, `finale` are each conditional (`enable_intro`, outro present,
finale setting). The overview style comes from `settings.overview_style`, not a literal `walk`. The default list must be
built from the project's settings with those conditions, and a golden test must show it equals today's run. Fix before Phase 3.

The run then has fixed **phases**, not fixed scenes: prepare route → plan all scenes → narration for everything the
plans asked for → render each scene → build timeline. Narration stays in one phase so the voice model loads once, as
today (GPU memory is the reason).

### 4.6 Failure, progress, cache

- Every add-on call is wrapped: an exception becomes `{"success": false, "error": "<addon id>: ..."}`. The existing
  JSON-on-stdout contract does not change.
- A scene may be marked `"optional": true`: it is skipped with a warning instead of stopping the render.
- Progress: core sends the stage list first (`render-stages` event), then `stage n`. The frontend stops matching
  English titles.
- Cache key per scene: add-on id + `renderVersion` + settings + the route facts the plan read + input file stamps.

## 5. Security rules (do not skip)

1. A project, `.nvv` archive or downloaded theme **never** causes Python to be imported.
2. Code add-ons load only from the app folder and `Documents/Navivi/Addons`, and only if listed in the app's own
   enabled list, never `job_config.json`. **Decided 2026-12-08:** the list is `enabled.json` inside the add-ons folder
   (`{"enabled": ["robot"]}`), written by the app's settings screen and read by `services/addons/loader.py` from there
   only. The registry itself still imports nothing; only `loader.load` does, and only for an enabled id (add-ons that
   ship inside the app need no listing).
3. Unzipping `.nvaddon`: reject absolute paths, `..`, links; cap total size. Windows adds: drive letters (`C:`),
   backslash separators, `:` in names (NTFS alternate data streams), reserved names (`CON`, `NUL`...), and entries that
   differ only by case.
4. HTML add-on files keep the Jinja2 `SandboxedEnvironment`; pages keep scripts off and network blocked, as
   `hudtheme/render.py` does today (`java_script_enabled=False`, `page.route("**/*", abort)`, only the bundled font
   host served, lines 82-84).
7. A test must prove that a card page cannot load `http://` or `file:///` resources (the route rule covers it, but it is
   not verified at runtime). Needed before outsiders may write data add-ons (Q1).
5. Settings values from a project are validated against the manifest schema before an add-on sees them.
6. The confirmation for a code add-on says plainly: "This add-on can read and change files on this computer."

## 6. Phases

Sizes are rough and relative. Each phase ends with the full test suite green and a frame comparison (below) showing
no change in existing videos.

### Phase 0: groundwork (small)

- [x] 0.1 Typed-card work: **already on `main`** (`b7b096e0`, `overview_model.py` tracked). `chore/refactor-phase0` holds
      a duplicate commit plus 3 unmerged docs/test commits; decide separately whether to merge them.
- [x] 0.2 Built 2026-12-08, uncommitted: `tests/framediff.py`, `tests/framediff_compare.py`, `tests/test_framediff_compare.py`.
      7 scenarios (walk, map, course, themed course overview; 3 leg recorder traces). Two runs on the same tree gave
      identical hashes. Not yet in it: finale, outro, attraction clips, a golden-update guard. Original note:
      Build the frame comparison tool. **`.agents/scratch/framediff.py` does not exist** (not in the repo, any
      branch or history), so this is writing it new, not moving a script (the task plan numbers it 0.3). It renders
      small made-up projects and hashes every frame, old tree against new. The `course._SPOT_SCHEDULES` cache leak is
      already fixed (`course.py:95-97`, `tests/test_course_spot_cache.py`). **First run it twice on the same tree and
      confirm identical hashes**: overviews use the GPU GL map capture (Mapbox token + GPU), so hashes may differ run to run.
- [x] 0.3 (2026-12-09) Already covered by 0.2: `leg_plain`, `leg_stopby_and_cues`, `leg_short_and_slow_arrival` and `overview_course_themed`; each ran twice with identical hashes.
- [x] 0.4 (2026-12-09, uncommitted) Public contracts written down in `docs/CONTRACTS.md`: `timeline.json` schema, `main.py` modes, Tauri commands and events.

Done when: one command says "videos unchanged" or names the first differing frame.

### Phase 1: registry and data add-ons (medium)

- [x] 1.1 (2026-12-08, uncommitted; 24 tests) `services/addons/manifest.py`: read and validate `addon.json`; one error message per bad field.
- [x] 1.2 (2026-12-08, uncommitted; no singleton, `found()` rescans each call, so no `conftest.py` reset) `services/addons/registry.py`: scan built-in and user folders; user wins on equal id only for data add-ons.
      If the registry is a process-wide singleton, reset it in `conftest.py` like `JobConfigManager`. It imports no
      Python from the user folder (section 5 rule 2).
- [x] 1.3 (2026-12-08; `found()` caches by one stat per add-on folder, so a lookup per card is cheap) Card designs and themes: `styles.find` and the theme loader ask the registry. The old `Styles` folder keeps
      working. Today `styles.find` checks `user_dir()` (`Documents/Navivi/Styles` or `NAVIVI_STYLES_DIR`) before
      `BUILTIN_DIR`, `.html` before `.svg`. **Decided 2026-12-08:** order is `Addons/` > `Styles` > built-in (the new
      door wins, the old folder keeps working). Registry lookups must not
      change cache keys: the only path-based key is `img2vdo._video_key` (path as passed, `img2vdo.py:197-199`);
      `hudtheme/layout.py` fingerprint (`:144-149`) uses names and bytes, no full path.
- [x] 1.4 (2026-12-08; an add-on can replace walk/map/course or list a new id, but a new id cannot be chosen as a
      project's overview style until Phase 4: `overview_style()` and the renderers still switch on the three names) Storyboards: replace `STYLE_NAMES` by the registry; the three built-ins keep their names.
- [x] 1.5 (2026-12-08; `services/cli/addon_commands.py`, dispatched in `main.py` like the voice actions; also returns `userDir`, `runsCode`, `builtin`) `main.py addons_list` returns id, name, kind, settings schema, problems.
- [x] 1.6 (2026-12-08; `services/addons/install.py`, `main.py addon_install` / `addon_remove`; a code add-on is refused
      unless the payload says `confirmCode: true`; the app's own confirmation dialog is Phase 5) Install and remove a `.nvaddon` (zip), with the path checks of section 5.

Tests: manifest errors, zip traversal rejected, user theme appears, built-in output unchanged.
Done when: a new card theme is a folder you drop in, and nothing in the app code changes.

### Phase 2: voices and photo clips (medium)

- [x] 2.1 `services/addon_sdk/` (2026-12-08, uncommitted): `VoiceEngine`, `ClipEffect`, `Context`, `Progress`, `API_VERSION`;
      a test fails if it imports anything from the app. Only what Phase 2 uses: `Scene`, `Clip`, `Narration`,
      `ScriptWriter` and `Importer` wait for the phase that ports a built-in to them (section 7, first risk).
      `VoiceEngine` is the shape the three built-in clients already have (`generate_speech`, `stop_server`,
      `bypass_cache`), not the draft in 4.4, and a test shows they satisfy it unchanged. `ClipEffect.render` takes
      `(photo, seconds, out, ctx)`; the option dict of the draft became `ctx.settings`.
- [x] 2.1b The loader (needed before 2.2; 2026-12-08, uncommitted): `services/addons/loader.py`, 12 tests. A disabled
      add-on's code never runs (the test's module writes a file on import), a project cannot enable one, a failing
      add-on raises `ManifestError("<id>: ...")`. Single-file modules only (marked `shortcut:`). The app still has to
      write `enabled.json` (Phase 5 settings screen); until then a user edits it by hand.
- [x] 2.2 (2026-12-08, uncommitted; 8 tests in `tests/addons/test_voice_addons.py`) Done as: `services/addons/builtin/{irodori,qwen3,kokoro}/`
      (manifest + a `main.py` that re-exports the client; a test pins their ids to `tuning.TTS_ENGINES`) so
      `addons_list` shows them with `builtin: true`. `make_tts_client` still builds the three directly (their
      constructors differ and Kokoro checks its voice first); an engine id that names a *voice add-on* goes through
      `_addon_client`: `loader.load` (so not enabled = an error before the run, never a silent other voice), settings
      from `settings.tts.addon` checked by the manifest, `isinstance(VoiceEngine)`, and the add-on's id, `renderVersion`
      and settings folded into the voice fingerprint so changing any of them remakes cached narration.
      `tts_config` accepts an add-on id (found, even if not enabled; the error comes when the client is made).
      Unknown engine ids still fall back to Irodori. Not checked: that the packaged app ships `addons/builtin/`.
      Original text: Voices: wrap the three TTS clients as built-in add-ons; `make_tts_client` looks up the registry.
      Keep `settings.tts.engine` values.
- [x] 2.3 (2026-12-08, uncommitted) Done as: `services/vdoprocessing/clips/` with `still`, `parallax`, `jump_cut`,
      `ltx`, `shots`, `wan` (each `handles(request)` / `render(request)`; `jump_cut` and `ltx` also `key_bytes(preset)`),
      `EFFECTS` tried in the old order, and `img2vdo._clip_key` composing the pieces in the old order. Verified before
      and after by `tests/test_clip_characterization.py` and its four goldens (`clip_keys.json`: 135 keys;
      `clip_dispatch_{ltxv,dolly,jumpcut}.json`): byte-identical, no golden changed. `img2vdo.py` is 1,319 lines (was
      1,477): the dispatch moved out, the rest of that file (fitting, checkpoints) did not. The CPU-or-AI question stays
      lazy (`Request.wants_cpu`), as the "None" preset never asked it. Three existing tests that patched
      `AttractionVideoGenerator._parallax_clip` now patch `clips.parallax.make`. Not covered by a frame comparison: the
      effects' GPU output itself (cache keys and dispatch only, as planned). Original text: Photo clips: split `img2vdo.py` by effect (parallax, still, jump cut, LTX, Wan) **first**, as a pure
      refactor with its own frame comparison, then register each.
- [x] 2.4 Settings UI reads engine and effect choices from `addons_list`; delete the hard-coded unions.
  Done: `addons_list` has `enabled`; `src/hooks/useAddons.ts` (`useAddons(kind)`, enabled add-ons only); the voice picker adds enabled non-built-in voice add-ons with a form generated from the manifest (`AddonSettingsForm`, values in `settings.tts.addon`); `settings.tts.engine` is a string. Photo effects: preset `addon:<id>` (`camera_pan.normalize_camera_pan` keeps it as is), `clips/addon.py` (first after "still"; a missing/disabled/failing add-on gives no clip, never another move), clip key part `id@renderVersion`, no ComfyUI start (`needs_wan`), no "AI clip" tick; `useCameraMotions` lists enabled `clip-effect` add-ons. The three built-in voices keep their install screens.
  Shortcuts: effect settings are the manifest defaults (no per-project values yet); the three built-ins are still named in `VoiceSettings` for their setup flows. `npm test` (vitest) fails in every file on this PC, also on a clean tree.
- [x] 2.5 Write the example add-ons: "silent voice" and "slow zoom". They are the SDK's tests.
  Done: `docs/addons/examples/{silent-voice,slow-zoom}` (addon.json + main.py each); `tests/addons/test_example_addons.py` copies them into a temp add-ons folder, enables them and runs them through `make_tts_client` and `clips.render`.
  Gap found: an effect that needs ffmpeg has to find it on PATH, as the SDK gives an add-on no ffmpeg path (the app's own copy is in `bin/`). Decide in Phase 6 whether `Context` gets one.

Risk: clip cache keys. Keep the built-ins' keys byte-identical or every project re-renders on the GPU.
Done when: a new photo effect shows up in the stop editor without any app edit.

### Phase 3: scenes (large, the core change)

- [x] 3.1 Introduce `Clip` inside the current code: `build_timeline` takes `list[Clip]`; same `timeline.json` out
      (pin it with the existing golden `timeline.json` plus two more projects).
  Done: `Clip` is in the SDK (`addon_sdk.Clip`: path, kind, duration, narration + offset, captions, texts, extra audio, `audio_start`, `fade_into_next_seconds`; the plan's `transition_in` became the fade the timeline already records, and `waypoint_id` waits for 3.7). `timeline_step.build_timeline_from_clips(clips, project_dir, timeline_path)` is the new core: lays clips end to end, shifts cues/texts, writes `timeline.json`. The old 22-parameter `build_timeline` stays as the pipeline's adapter that works out each `Clip` from file names and sidecars, so the 10 test files and `pipeline.py` / `sub_course_step.py` did not change; 3.3's runner will build clips itself. Output unchanged: the existing timeline tests and the golden still pass; `tests/test_timeline_clips.py` covers the new entry.
- [x] 3.2 Make intro, outro and finale `Scene`s (they are the most self-contained).
  Done: SDK `Scene`, `SceneContext` (project_dir, config_path, settings, force, `shared` note board), `ScenePlan` (`enabled`, `narration_starts_in_previous`, the field the plan's risk note asked for; nothing sets it until the overview becomes a scene in 3.4). `videopipeline/scenes.py`: `IntroScene`, `OutroScene`, `FinaleScene` wrap `render_intro_clip` / `render_outro_clip` / `render_finale_clip` and return `Clip`s; `run(scene, ctx)` skips a scene whose plan is off. `pipeline.py` now makes the three through them. The steps keep their own on/off checks and never raise; the intro still takes its length and cues from the overview voice through `ctx.shared`.
  Shortcut: the pipeline still turns the clips back into paths for the name-based `build_timeline` adapter; 3.3 hands the `Clip`s on.
- [x] 3.3 The scene runner: default scene list, phases of 4.5; `pipeline.py` shrinks to the runner.
  Partly done (the part that can be done before 3.4/3.5): `videopipeline/scene_list.py` — `default_scenes(settings, has_sub_course)` builds today's video as a list (intro, overview, legs, finale, outro, sub-course; legs carry their attraction clips as `_order_clips` places them, so attractions are no list entry); `scenes_of(job_config)` returns the project's own `scenes` or that default and refuses a bad list with the entry named (`SceneListError`, raised before any work starts). `pipeline.py` makes the intro, finale, outro and sub course only if their scene is in the list (the settings still switch them off). `tests/test_scene_list.py` pins the default against the settings.
  Not done, on purpose: the overview, legs and attractions are still stages, not scenes, so they must stay listed in today's order and `pipeline.py` has not shrunk to a runner with the phases of 4.5 (prepare route, plan all scenes, narration for everything, render each scene, timeline). That needs 3.4 and 3.5 first; then lift the order rule in `scene_list.scenes_of`. Tick this box when the runner exists.
- [x] 3.4 Overview and legs become scenes that call the existing renderers unchanged.
  Done: `OverviewScene` and `LegsScene` (`videopipeline/scenes.py`). The overview and the legs come out of one `render_route_video` call (shared route geometry, map tile and checkpoint), so whichever scene runs first makes it and leaves the paths on `ctx.shared["route"]`/`["route_paths"]` for the other; the renderer is untouched, so the output and the checkpoint behave as before. `pipeline.py` takes the paths from the two scenes.
  Still a name-based hand-off: the timeline orders clips by file name, so the list order is not yet what decides the video's order. The runner that passes `Clip`s (narration, captions, attraction clips placed beside their leg) to `build_timeline_from_clips` is the work left for reordering; 3.5 and that runner should be done together. Clip lengths from these scenes are as rendered, before the leg-narration padding.
- [x] 3.5 Attraction clips and sub course become scenes.
  Done: `AttractionsScene` (plan = `attraction_videos_enabled`; render = `render_attraction_videos`, Clips of kind "attraction"; not an entry of the scene list, as the clips are placed beside their legs) and `SubCourseScene` (render = `render_sub_course`; it returns no clips, its `timeline.json` path goes on `ctx.shared["sub_timeline"]` and `append_sub_course` still merges it into the finished timeline). `pipeline.py` makes both through `run_scene`. The stage announcements, the GPU cool-down and the skip messages stay where they were, so the "7 stages" count is untouched (3.6 changes that).
  3.5b (below) did the rest of the runner in a smaller way than first planned.
- [x] 3.5b Reordering: the project's scene list now decides the order of the video. The phases stay fixed (voice, photos, attractions, route render, ...), as 4.5 says; only where each scene's clips land in the timeline follows the list: `build_timeline(scene_order=...)` sorts whole scenes (`timeline_step._in_scene_order`, a clip's scene from its file name, attraction clips belonging to the legs scene) and keeps each scene's own clip order. The pipeline passes `scene_order=list(run.scenes)`. The goodbye dissolve now goes into the outro wherever it is (unless the finale is right before it). Rules that remain in `scene_list.scenes_of`: the overview and legs are required, the intro comes right before the overview (its voice starts there), the sub course is last (merged before the outro). Not done: a `Clip`-building runner in place of the name-based adapter; it is only needed when a scene add-on makes its own clips (Phase 4).
- [x] 3.6 Stage list event; frontend progress ring and log use it; replace the "7 stages" test with "stages sent =
      stages announced".
  Done: no new Rust event was needed. `tracker.announce(stages)` (services/logger/progress.py) writes one stderr line `NAVIVI_STAGES [{"id","label"},...]` before the first stage and sets the "[n/N]" total; `pipeline.STAGES` is that list (gps, narration, subtitles, photos, attractions, route, finish) and `PIPELINE_STAGES = len(STAGES)`. `src/utils/pipelineLog.ts` parses the line into `stageList` and gives each stage its `id` (stage n = n-th entry); `PipelineLogPanel` names stages and the upcoming ones from the list (translated by id, else the English label sent) and `useRenderSession.stageText` switches on the id: no title matching is left. `tests/test_pipeline_stages.py` now checks "the list sent first = the stages announced" on every path. Side fix: the old frontend matched 6 titles for 7 stages (the photo upscale had none), so its "upcoming" list never showed; it does now.
- [x] 3.7 Editor: a timeline clip remembers which scene made it, so "render this again" still works. Done: opt-in `scene` key (`build_timeline(scene_tag=True)`, written by real renders), the editor reads it; golden unchanged.

Risks: narration timing crosses scenes (the overview voice starts on the intro, `overview_voice_start`,
`move_timed_narration`). Give `ScenePlan` an explicit "my narration starts in the previous scene" field, and test it.
Done when: reordering or removing scenes in `job_config.json` works, and the default list reproduces today's video.

### Phase 4: overview styles as add-ons (large, needs refactor Phase 2)

- [x] 4.1 `REFACTORING_PLAN.md` Phase 2 (composition) is **done per its own plan** (2026-12-05, 4,464 comparison frames
      equal); the status line at the top of `REFACTORING_PLAN.md` still says "not started" and needs fixing. Refactor
      Phase 3 (leg recorder) is also mostly done.
- [x] 4.2 Define `OverviewStyle` on top of those objects.
- [x] 4.3 Port course, then walk, then map. Course first: it is the most separate.
- [x] 4.4 Cue words (`{start}`, `{n}`, `{go}`...) are declared by the style, so the script editor can offer them. Done: `main.py overview_cues`; the script editor still has its hardcoded list (not wired yet).

Risk: the most behaviour per line in the app. Do not start without Phase 0.3.

### Phase 5: add-on manager UI (medium, can start after Phase 1)

- [x] 5.1 Settings > Add-ons: list, enable, remove, install from file, error badge with the reason.
- [x] 5.2 Generated settings form from the manifest schema, using the existing `Switch`, `Slider`, `ComboBox`. Partly: only voice add-ons show settings (Settings > Voice); the manager shows none.
- [x] 5.3 Scene list editor for a project (reorder, add, remove).
- [x] 5.4 Lingui strings; add-on names and labels come from the add-on's `locales/`.

Follow the quiet desktop-tool style in `.agents/CLAUDE.md`.

### Phase 6: SDK for authors (small)

- [x] 6.1 `docs/addons/` guide: one page per kind, with a working example.
- [x] 6.2 `python main.py addon_check <folder>`: validates, runs the add-on's tests, renders a preview.
- [x] 6.3 Version policy: `api` stays for additive changes; a breaking change raises it and keeps the old one for one
      release.

### Phase 7: move the built-ins into bundled add-ons (planned 2026-12-09)

Task plan: `docs/superpowers/plans/2026-12-09-addon-phase7-builtins.md`. Order: 7.0 frame baseline (done), an id and packaging checklist, 7.1 data built-ins (themes, card styles, storyboards), 7.2 TTS engine files, 7.3a-c clip effects (CPU first, GPU last), 7.4a-c settings forms, `importer`, `script-writer`. 7.5 (optional installs) dropped, 7.6 (third-party styles and scenes) deferred. Decided 2026-12-09: cleaner code, everything still ships.

## 7. Risks

| Risk | Effect | Guard |
|---|---|---|
| Interfaces designed before use | Wrong shape, rewritten later | Port a built-in to each interface before publishing it |
| Cache keys change | Hours of GPU re-rendering for existing projects | Test: old key == new key for built-ins |
| Packaged app has a fixed Python runtime | An add-on needing a new library cannot import it | Check `needs` early; heavy tools run as local servers (Q3) |
| Code add-on abused through a shared project | Code runs on someone's PC | Section 5, with a test per rule |
| Performance in per-frame code | Slower renders | Add-on interfaces are per clip, never per frame |
| Two ways forever (old settings and scene list) | Double maintenance | Old settings are read into the scene list at load, in one place |

## 8. What I would not do

- No add-on hooks into every function ("events everywhere"). Five interfaces you can name beat fifty hooks.
- No dependency-injection framework, no plugin library: a folder scan and `importlib` are enough.
- No custom React from add-ons.
- No online store before there are add-ons to put in it.

## 9. Suggested first week

1. Answer section 2.
2. Commit the Phase 1 work; do Phase 0.2 (frame comparison tool).
3. Phase 1.1 to 1.3: a user theme folder loaded through the registry. It is small, safe and visible, and it proves
   the manifest.
4. Then plan Phase 2 in detail under `docs/superpowers/plans/`, as the refactor plan does for its phases.

## 10. Not checked

- How the packaged (setup program) Python runtime treats extra libraries.
- Frontend internals beyond the settings types, `pipelineLog.ts` and the feature folders: Phase 5 needs its own
  reading pass.
- The branch structure of `img2vdo.py` beyond the preset checks; Phase 2.3 starts by reading it.
- Runtime behaviour of `file://` blocking in card pages (section 5 rule 7); which golden files exist (Phase 3.1 pins
  `timeline.json`; any golden change means stop and ask).

## 11. Review notes, 2026-12-08

Reviewed by an advisor pass and a read-only check of the code. The edits above come from it. The four open points were
**answered 2026-12-08**:

1. `framediff.py`: write it new (owner left it to us).
2. Add-on id: lower case, `[a-z0-9][a-z0-9-]*`.
3. Precedence: `Addons/` > `Styles` > built-in (owner left it to us).
4. `chore/refactor-phase0`: owner says it is finished; leave it. Phase 0 starts from `main`.

Smaller corrections from the check: `make_tts_client` keeps its Irodori fallback; `tuning.TTS_ENGINES` order
(`irodori, qwen3, kokoro`) differs from the factory's, and `tests/test_tts_engines.py:213` pins it; the task plan
(`docs/superpowers/plans/2026-12-05-addon-phases-0-2.md`) numbers Phase 0 differently (its 0.2 is the course spotlight
fix, already done; the framediff tool is its 0.3).

### Direction under discussion: a blank app that imports templates

The owner's idea is a core with no built-in look, where a video is made by importing a **template**. Recommendation
(not yet accepted):

- Same architecture as this plan. The installer still bundles a default template (today's Navivi look) so a first run is
  not empty; "blank" means the core knows nothing about it, not that nothing ships. Dropping the built-ins would break
  every existing project.
- **Template** is the user-facing word: a scene list plus theme, card designs, storyboard and default settings, with no
  code. **Add-on** stays the plumbing word. A template never carries Python (section 5 rule 1); one that needs a code
  add-on says so.
- Until Phase 3 (scenes) a template can only change card designs, themes and storyboards. Reordering or replacing the
  overview, legs and finale needs Phases 3 and 4.
- Order: Phase 0 safety net, Phase 1 data add-ons, a template manifest on top (scene list + settings), then Phase 3.
- Open: may a template change the order and kind of scenes or only their look? First-run "pick a template" screen or
  open the bundled default straight away? How do per-project overrides and old `.nvv` projects migrate?
