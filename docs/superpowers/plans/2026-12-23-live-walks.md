# Live walks (live timeline, pull request 2 of 4)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Walks play live in the editor, a new line color shows at once, and an export records again only the walks whose color changed.

**Architecture:** The walk recorder already sends the map page one instruction at a time. It now also writes them down as a plan (`plan.json`), next to the page and its photos, in the shared cache. The editor plays the plan in a sandboxed iframe that follows the play position. Python stays the only place that decides which walks are out of date.

**Tech Stack:** Python (Playwright, pydeck), React 19 + TypeScript, Tauri v2 (Rust), deck.gl and Mapbox GL inside the page as today.

**Spec:** `docs/superpowers/specs/2026-12-22-live-timeline-design.md`, sections "Playing a walk", "Export", "Existing projects", "Done when".

## Global Constraints

- The map key is never in a file: the saved page reads it from its own address (after `#`), which the app adds when it loads the page.
- Plans live in `Documents/Navivi/Cache/live/`, never in the project folder.
- At most two walks are loaded at a time.
- The recorder's instructions do not change: `tests/golden/leg_recorder_trace.json` stays as it is.
- Only words the user approved, or words already in the app. New UI has Japanese.
- Line color of a walk: the stop's own `lineColor`, else the mode's in `mode_line_colors`, else `line_color`, else `[30, 136, 255]`.
- No new dependency. Icons via `icons.tsx`. Notes go to `.agents/CODEMAP.md` and `.agents/pymap/`.

## Known limits (accepted here)

- A walk drawn in height colors keeps them; its new color shows on the walker's ring only, as in the recorded video.
- Projects with a page layout (`sections_for`) and sub course walks keep playing their video. A sub course's new color needs a full Generate, as every sub course change does today.
- Walks without the themed look keep their boxes in the picture, live and exported.
- The overview and the ending are not live. A color change does not remake them here.

## Review Focus

1. A walk clip that is trimmed, split or moved: the live picture is the frame the video would show (Task 5).
2. No internet, no WebGL, or a page that never answers: the video plays, and the message appears only when the video has the wrong color (Task 5).
3. Dragging in the color picker: only the last color is applied and saved, no job per step (Task 6).
4. Another project is opened, or the editor closed, while a walk loads or is prepared: nothing of the old one appears in the new one (Tasks 5 and 6).
5. A walk made again (new voice, new route): its old plan is never played (Task 4).

## What was measured before writing this (trial walk, 321 frames)

In an iframe with `sandbox="allow-scripts"` the page has origin `null` and draws. Reading all 358 instructions takes 0.2 s. With a snapshot every 24 instructions, 10 jumps in random order took 0 to 70 ms and gave 0 different pixels against playing straight through.

---

### Task 1: The three proofs (stop here if one fails)

Throwaway code in `.agents/scratch/live-leg/` (never committed, its page has the key). Works on a copy of `16_katsuragi_no_michi_jp` in the job's temp folder; the project itself is only read.

- [ ] **Step 1: A walk with a stop-by pause.** Capture a walk that is cut in pieces (`*_cont2.mp4`), noting for each frame how many instructions came before its picture was taken. Record the same walk as video. Compare 10 moments, at least 4 inside the photo pause and 2 in the second piece.
  Expected: the same picture at each moment, apart from video compression (mean difference under 3 of 255) and the rings, which come in Task 5.
- [ ] **Step 2: Sound in time.** Play the walk with its narration in the sandboxed iframe, driven by a clock as in `Preview.tsx`. Every second, note the audio's time and the frame on screen.
  Expected: never more than 0.1 s apart over the whole walk.
- [ ] **Step 3: Inside Navivi's own window.** Start the app from this folder with a WebView2 debugging port and drive it through that port only (no mouse, no keyboard). The window appears on screen; close only that app. Load the walk from the app's asset addresses into the iframe.
  Expected: the map and photos draw; at least 20 frames a second; the iframe cannot call an app command (`__TAURI_INTERNALS__.invoke` is missing or refused); the console shows no error.
- [ ] **Step 4: Decide.** All three pass: note the numbers in the ledger and go on. One fails: stop, report the numbers and the choices to the user. Nothing is built on a failed proof.

---

### Task 2: One rule for a walk's color, and a new color makes the walk out of date

**Files:**
- Modify: `services/vdoprocessing/videopipeline/helpers.py`, `leg_sequence.py` (`_leg_timing_fields`), `services/vdoprocessing/route2vdo.py`, `services/render_pieces.py` (`_Course._leg`), `pydeckrecorder/pedestrian.py`, `services/tuning.py`
- Create: `tests/fixtures/walk_colors.json` (repository root, read by both test suites), `src/utils/walkColor.ts`
- Test: `src-tauri/src-python/tests/test_walk_color.py`, `tests/utils/walkColor.test.ts`

**Interfaces:**
- Produces: `walk_color(settings: dict, stop: dict, mode: str) -> Optional[list[int]]` in `helpers.py` (None when nothing is set, so such walks keep their fingerprint); `tuning.DEFAULT_WALK_COLOR = (30, 136, 255)`; `input_hash(value) -> str` in `route2vdo.py`, the hash `_leg_fingerprint_parts` uses today.
- Produces: `walkColor(stop: Waypoint, settings: ProjectSettings): [number, number, number]` in TypeScript.

- [ ] **Step 1: Write the fixture and failing tests.** The fixture is a list of `{settings, stop, mode, color}`: own color wins; mode color next; the alias `car` reads `driving`; project color next; nothing set gives `null` (TypeScript: the default); a broken value is skipped.

```python
def test_a_new_color_makes_a_walk_out_of_date():
    old = {"route_inputs": "a", "render_version": "43", "kw.walker_color": input_hash([1, 2, 3])}
    assert leg_changed_parts({**old, "kw.walker_color": input_hash([9, 9, 9])}, old) == ["kw.walker_color"]
    assert leg_changed_parts(dict(old), old) == []

def test_a_walk_recorded_before_colors_were_noted_stays():
    old = {"route_inputs": "a", "render_version": "43"}
    assert leg_changed_parts({**old, "kw.walker_color": "x"}, old) == []
```
  Also in `tests/test_render_estimate.py`: changing `line_color`, or one stop's `lineColor`, marks exactly the walks it colors as `make`.
- [ ] **Step 2: Run them.** `python -m pytest tests/test_walk_color.py tests/test_render_estimate.py -q` and `npx vitest run tests/utils/walkColor.test.ts`. Expected: the new ones FAIL.
- [ ] **Step 3: Implement.** `kw.walker_color` joins `_LEG_RECORDED_PARTS`. `_leg` in `render_pieces.py` compares `input_hash(walk_color(...))` with the stored part, so the estimate and the render agree.
- [ ] **Step 4: Run again, with `tests/test_leg_*.py`.** Expected: PASS, golden trace unchanged.
- [ ] **Step 5: Commit** `fix: a new line color makes the walks it colors again`

---

### Task 3: The recorder writes a live plan

**Files:**
- Create: `services/vdoprocessing/pydeckrecorder/live_plan.py`
- Modify: `pedestrian.py`, `frame_sink.py`, `popupsequence.py`, `services/vdoprocessing/route2vdo.py` (`_run_leg`), `services/projectfiles.py`, `services/cli/gps_commands.py`, `main.py`
- Test: `tests/test_live_plan.py` (uses `tests/leg_trace.py`)

**Interfaces:**
- Produces: `live_cache_dir(project_dir) -> Path` in `projectfiles.py`: `Cache/live/<folder name>-<first 8 of the path's sha1>/`.
- Produces: `render_residential_leg_pydeck(..., live_dir: Optional[Path] = None, pictures: bool = True)`; neither is part of the fingerprint. `pictures=False` takes no pictures and starts no FFmpeg.
- Produces: `main.py <config> leg NN --live`: the plan only, for one walk. Nothing beside the videos is written.
- Produces `<live_dir>/<NN>/` with `leg.html`, its photos and `plan.json`:

```json
{"version": 1, "fps": 24, "size": [1920, 1080], "color": [0, 200, 255], "gradient": false,
 "calls": [{"js": "...", "arg": []}, {"css": "..."}],
 "frames": [12, 13, 13],
 "clips": [{"file": "02_waypoint_01_X.mp4", "start": 0}],
 "rings": [{"at": 40, "x": 812.5, "y": 400.0, "color": [51, 51, 51]}],
 "ring": {"count": 1, "gap": 0.6, "seconds": 0.9, "radius": 64},
 "inputs": {"route_inputs": "..."}}
```
  `frames[i]` = how many calls had run when frame `i`'s picture was taken. `inputs` = the fingerprint parts without `kw.walker_color`. The `ring` values come from `tuning`. Addresses of the local server become `live:<file>`.

How: a page wrapper keeps every `evaluate` and `add_style_tag` (except the wait for a paint) and marks each picture with the count so far; `_write_frame` reads that mark before the rings are painted. The folder is written as `<NN>.part` and swapped in at the end.

- [ ] **Step 1: Write failing tests** on the pretend browser:
  - `test_the_recorder_does_the_same_with_a_plan`: the event trace with `live_dir` equals the one without.
  - `test_every_frame_knows_its_instructions`: `len(frames)` equals the frames written; a held frame repeats the number of the picture it repeats.
  - `test_a_stopby_pause_gives_two_clips`: `clips[1]["start"]` equals the frames in the first file.
  - `test_the_map_key_is_in_no_file`: with key `pk.secret`, no file in the folder contains it; `leg.html` reads `location.hash`.
  - `test_plan_only_takes_no_pictures`: 0 screenshots, no FFmpeg, same `frames` and `clips` as a recording, and no file changed in the route folder.
  - `test_a_failed_recording_leaves_the_old_plan`.
- [ ] **Step 2: Run them.** `python -m pytest tests/test_live_plan.py -q`. Expected: FAIL (no module `live_plan`).
- [ ] **Step 3: Implement.** With `pictures=False` the end view, the voice timing and the card files go into the live folder too, and `_pad_stopby_pieces` is skipped. A walk of a page layout project gets no plan.
- [ ] **Step 4: Run again, with `tests/test_leg_*.py` and `tests/test_stopby_*.py`.** Expected: PASS.
- [ ] **Step 5: Record one real walk with and without a plan** from the test copy. Expected: identical video frames (compare frame checksums), and no more than 1 s longer.
- [ ] **Step 6: Commit** `feat: the walk recorder writes a plan the editor can play`

---

### Task 4: Which walks can play live, and which need recording

**Files:**
- Create: `services/live_walks.py`
- Modify: `main.py`, `src-tauri/src/commands/python.rs` (`UTILITY_MODES`), `src/services/sidecar.ts` (`READ_ONLY_MODES`)
- Test: `tests/test_live_walks.py`

**Interfaces:**
- Consumes: `walk_color`, `input_hash` (Task 2), `live_cache_dir` and `plan.json` (Task 3).
- Produces: utility mode `live_walks`, payload `{"job_config": path}`, reply `{"success": true, "walks": [{"leg": 1, "color": [0, 200, 255], "recorded": true, "plan": "C:/.../plan.json"}]}`. Only walks that have a video. `recorded`: the video has this color. `plan`: null unless its `version` and `inputs` match the video's `_inputs.json`.

- [ ] **Step 1: Write failing tests:** a current walk; a new color gives `recorded: false` and keeps `plan`; a changed route or voice input gives `plan: null`; an unreadable `plan.json` gives null and no error; plans of walks unused for 30 days are removed, the open project's never.
- [ ] **Step 2: Run them.** `python -m pytest tests/test_live_walks.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** The check only reads the project. Measure it on the 13-stop project: under 2 s.
- [ ] **Step 4: Run again, then `cargo check`.** Expected: PASS, exit 0.
- [ ] **Step 5: Commit** `feat: tell the editor which walks can play live`

---

### Task 5: The editor plays walks live

**Files:**
- Create: `src/features/editor/live/page.js` (runs inside the iframe, loaded with `?raw`), `live/livePage.ts` (its address and messages), `live/useLiveWalks.ts`, `live/LiveWalks.tsx`
- Modify: `src/features/editor/Preview.tsx`
- Test: `tests/features/editor/live/page.test.ts`, `tests/features/editor/live/liveWalks.test.tsx`

**Interfaces:**
- Consumes: the `live_walks` reply (Task 4), `walkColor` (Task 2).
- Produces: `useLiveWalks(projectDir): { walks: LiveWalk[]; refresh(): void }`, `LiveWalk = { leg; color; recorded; plan: string | null }`.
- Produces: `liveFrame(clip: { start: number }, fps: number, seg: Segment, local: number): number` = `clip.start + Math.floor((seg.trimIn + Math.min(local, trimmedLength(seg))) * fps)`, never past the last frame of that piece in the plan (a stop-by piece's video can be longer: `leg_pieces.py` holds its last picture until the voice ends).
- Produces: `livePageUrl(planPath: string, key: string): string`: the asset address of `leg.html` with `#<key>`. (Not `srcdoc`: such a page inherits the app's policy, which blocks its scripts.)
- `index.html` allows frames from `http://asset.localhost` and `asset:`. `leg.html` has its own policy: it may connect to `https:` only.
- `leg.html` holds a small loader that runs the script its parent sends, so old plans get the newest player.
- Messages to the page: `{script}`, `{plan, base}`, `{show: frame}`, `{color: [r, g, b]}`. From the page: `{ready: true}`, `{failed: reason}`, `{shown: frame}`.

Behavior:
- A timeline clip finds its piece by file name (`sourceOf`), with `_padded` left out: a padded piece is `<name>_padded.mp4`.
- The iframe has `sandbox="allow-scripts"`, `tabIndex={-1}` and no pointer events. It lies over the video and under the dissolve, boxes, subtitles and titles. It is laid out at the plan's size and scaled to the video area.
- `page.js` reads the plan once and keeps a snapshot (map layers, camera, the elements over the map) every 24 calls. Only the newest `show` is drawn. Layers `walker-trail`, `prior-trail`, `walker-halo` (alpha 90) and `walker-dot` take the color; with `gradient` only the last two.
- Rings are drawn as SVG with the formula of `ripple.py`.
- Loaded: the current walk and the next one on the timeline; during a dissolve, the current one and the one before.
- The video stays underneath until the page answers `ready`, and comes back on `failed` or after 15 s without an answer. If its color is wrong, the picture says **Generating** while waiting, or **The live map could not be shown. Check the internet connection.** after a failure.

- [ ] **Step 1: Write failing tests.**
  - `page.test.ts` with a pretend `deckgl`: jumping back equals playing straight there; a burst of `show` draws the last; a color change recolors the four layers and survives a jump; a gradient trail is not recolored; a ring shows only in its frames.
  - `liveWalks.test.tsx`: `liveFrame` for a trimmed clip, both halves of a split one, the second piece of a cut walk, a held last frame, a `_padded` file, and a piece whose video is longer than its plan; never more than two iframes; the video is visible before `ready`, after `failed` and after 15 s; the message only when `recorded` is false; closing the editor or changing the project removes the iframes and ignores late answers; the key is in the iframe's address and in nothing else.
- [ ] **Step 2: Run them.** `npx vitest run tests/features/editor/live`. Expected: FAIL.
- [ ] **Step 3: Implement.** Voice, music, subtitles and boxes keep their code in `sync`; only the picture's source changes. A paused video is not decoded while the walk is live.
- [ ] **Step 4: Run again, then `npx tsc --noEmit` and `npm test`.** Expected: PASS.
- [ ] **Step 5: Look at it** in headless Edge with the test copy: playing, paused, full screen, large and normal size, a dissolve between two walks.
- [ ] **Step 6: Commit** `feat: walks play live in the video editor`

---

### Task 6: Changing the color in Video, and exporting it

**Files:**
- Modify: `src/features/editor/Inspector.tsx`, `src/features/editor/ExportDialog.tsx`, `src/hooks/useStopRegen.ts`, `src/services/stopRegen.ts`, `src/features/map/components/LegColorButton.tsx`
- Test: `tests/features/editor/walkColor.test.tsx`, `tests/features/editor/exportWalks.test.tsx`

**Interfaces:**
- Consumes: `leg NN --force` (exists), `leg NN --live` (Task 3), `useLiveWalks` (Task 5).
- Produces: `recordWalks(legs: number[], onStep: (done: number, total: number) => void): Promise<TimelineData>` in `useStopRegen`, through the existing queue. Job kind `"live"` in the same queue.

- [ ] **Step 1: Write failing tests.**
  - With a walk clip selected, the side panel shows the existing **Line color** control; picking a color updates that stop and reaches the page within one frame; dragging saves one change.
  - A walk whose color changed and that has no plan gets one `live` job, once; the picture says **Generating** until it is ready. A walk with a plan gets none.
  - Export with two walks out of date records exactly those two, shows **Generating walks: 1 of 2**, then exports the timeline with their new clips. With none out of date it exports at once.
  - Stop during recording ends the job, keeps the old clips and goes back to the dialog. A failed recording shows its error and exports nothing.
- [ ] **Step 2: Run them.** `npx vitest run tests/features/editor/walkColor.test.tsx tests/features/editor/exportWalks.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement.** The dialog saves the project, asks `live_walks` again, records what is not `recorded`, then exports.
- [ ] **Step 4: Run again, then `npm test` and `npx tsc --noEmit`.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: export records only the walks whose color changed`

---

### Task 7: Words, notes, measurements

- [ ] **Step 1:** `npm run extract`, fill the Japanese from the design's table, `npm run compile`. Expected: no new empty Japanese string.
- [ ] **Step 2:** `.agents/CODEMAP.md`, `.agents/CLAUDE.md` (modes `live_walks` and `leg NN --live`, `Cache/live`), `.agents/pymap/` for the changed Python files.
- [ ] **Step 3: Measure on the test copies** (one Shirahama walk, one cut walk) and write the numbers down:

| Check | Target |
|---|---|
| A paused live frame against its recording, 10 moments per walk | the same picture apart from video compression |
| New color on the playing walk | within 0.5 s |
| Voice against picture over a whole walk | within 0.1 s |
| Export after one color change | records that walk only, and the video has the color |
| `leg NN --live` with kept info boxes | under 6 s, plus the time the pipeline needs to start |

- [ ] **Step 4:** Full Python suite in five groups, `npm test`, `npx tsc --noEmit`, `cargo check`. Expected: only the five Python failures known on this PC.
- [ ] **Step 5: Commit** `docs: live walks`, then one final review (Sonnet) with one round of fixes. Ask the user before pushing.

**Measured (2026-12-23):**

| Check | Result |
|---|---|
| Live frame against its recording, 10 moments, cut Katsuragi walk and Shirahama walk | all 20 match their own frame best; average difference 1.2 of 255 (video compression) |
| New color on the picture | shown in the first picture taken, 0.5 s after the change |
| Voice against picture | 0.08 s (trial player, Task 1) |
| Export after one color change | that walk alone, 118 s, then up to date with its plan |
| `leg NN --live` with kept info boxes | walk itself 2 s; 30 s with the start and the walks before it |
| Playback | 60 screen updates a second, longest gap 17 ms |

## For the user to try

Real playback in the installed app on another PC, and a long project on a weak one.
