# Generate button and faster parts: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One visible button makes everything the video lacks, the work starts by itself after the first save, and a whole project takes about half the time.

**Architecture:** The background worker (`useBackgroundWork`) gets two lanes: voices and photo clips in one, map pictures in the other. Rust gives each lane its own process slot and starts the next Python early. The map's picture loop stops waiting a fixed time and saves JPEGs.

**Tech Stack:** as it is. No new dependency.

**Spec:** the user's words of 2026-12-25: "bring back the button to generate asset, make it work 100 times faster. and see if anything could be automated too"; then "yes write the plan, keep graphics chip off also no need to let me approve, just go with it". Told and accepted: 100 times is not possible; 7 to 9 minutes instead of 15.5 is the estimate.

## Measured on the Shirahama copy (4 walks, 6-core processor, no graphics card)

| | Now | With the change |
|---|---|---|
| One map picture of the ending | 2.66 s | 1.25 s (JPEG 95, no fixed wait; mean difference 0.6 of 255) |
| Three voices and two walks | 117 s one after the other | 78 s at the same time |
| Starting Python, per part | 2.2 s | hidden behind the part before it |
| Looking for ComfyUI when it is not there, per clip | 2.0 s | under 0.5 s |

The ending spends 174 of its 196 s in that picture loop, the overview 54 of its 107 s.

## Global Constraints

- The graphics chip stays off: no `--use-angle`, `--enable-gpu` or similar anywhere.
- Words: only existing ones and "Generate assets" / 「アセットを生成」 (the old button's).
- Only missing parts, and parts edited from now on, are made by themselves. Parts that were out of date when the project was opened wait for the button, Export or Regenerate.
- Pause is remembered per project; nothing starts by itself while paused.
- Page-layout projects are made in one go by Export and have no button.
- Photos (ComfyUI), clips and voices never run at the same time as each other: they share the graphics card's memory where there is one.
- A PC with less than 12 GB of memory makes one part at a time.
- Lean comments; notes in `.agents/CODEMAP.md` and `.agents/pymap/`.

## Review Focus

- A walk made before its voice exists has the wrong length: it must wait for the voice.
- Two answers arriving in the other order: an older list must not turn a finished part back to missing.
- The user regenerates a voice while both lanes work: it must not share or stop the lane's voice server.
- Typing a narration on the map: half a sentence must not be voiced on every key.
- Closing the project, cancelling and quitting end both processes and the one waiting.

### Task 1: Faster map pictures (Python)

**Files:** `services/mapfetcher/pydeck_overview.py`, `services/vdoprocessing/comfyui_i2v_client.py`; tests `tests/test_zoom_capture.py`, `tests/test_comfyui_server_check.py`; pymap note.

- [ ] Test: with a fake page, `_capture_zoom_frames` asks for `type="jpeg"`, `quality=95`, and between moving the camera and the picture waits for the map to be loaded, at most `_TILES_MS` (350), not always.
- [ ] Test: `_is_server_up` on a closed port answers False within 1 s.
- [ ] Implement: `_LOADED_JS` resolves when deck's base map says `loaded()`/`areTilesLoaded()`, or after 350 ms. Without a reachable map object it waits the whole time as today.
- [ ] Render the ending and the overview on the copy: time, length, and pictures compared with the old ones.
- [ ] Commit.

### Task 2: Two parts may be made at once (Python)

**Files:** `services/projectfiles.py` (`locked(path)`), `services/render_timings.py` `_record`, `videopipeline/clip_cache.py` `remember`, `services/draft_timeline.py` `draft`; tests.

**Produces:** `locked(path, timeout=5.0)`: context manager, a lock file beside `path` made with `O_EXCL`, taken over when older than 10 s; past the timeout it goes on without. `draft()` answers `at: float`, the time it began to look.

- [ ] Test: 2 processes adding 20 timings each leave none out; the same for `remember` with 2 × 20 names.
- [ ] Test: `draft()["at"]` is before its end and grows.
- [ ] Implement, commit.

### Task 3: Two lanes (Rust and the worker)

**Files:** `src-tauri/src/commands/python.rs`, `mod.rs`, `updater.rs`, `lib.rs`; `src/services/background.ts`, `src/services/progress.ts`, `src/hooks/useBackgroundWork.ts`, `src/hooks/useStopRegen.ts`; tests beside.

**Produces:**
- `laneOf(kind): "voice" | "picture"`: `photos`, `voice`, `clip`, `sub_course` → voice; the rest → picture.
- `nextInLane(lane, left, parts, busy): Job | undefined`. In the voice lane photos go first. A picture waits while photos, or a voice of a part it belongs to, are left; `intro` also waits for clips, `ending`, `outro` and `record` for walks; `sub_course` for everything.
- `state.current: string[]`; `doingOf` takes the list.
- `newRun()`: `start(step)`, `end(finished, id?)`; time left is the longer lane's.
- `useStopRegen`: `someoneWaits()`; a round of background work starts no new part while the user's own job waits.
- Rust: `make voice:|clip:|photos|sub_course|idle` in `background_process`, the others in `picture_process`; cancel ends both.

- [ ] Tests for `nextInLane` (each waiting rule), the worker (voice and walk at once; the walk waits for its own voice; an older `at` is ignored; the user's job waits for both and then goes first; Pause; under 12 GB one at a time), progress with two running.
- [ ] Rust test: `lane_of` for every kind.
- [ ] Implement, commit.

### Task 4: The next Python is already started

**Files:** `src-tauri/src/commands/python.rs`, `src-tauri/src-python/main.py`; tests.

`main.py --wait` loads everything, then reads its arguments as one JSON line from stdin. Every process still makes one part only, so nothing is left over from the part before. The worker adds `--more` when parts are left; Rust then starts one spare, used by either lane, thrown away when its keys are no longer the current ones, on cancel, on quit, and when no part follows.

- [ ] Tests: `--wait` answers like the same call with arguments; an empty stdin ends quietly.
- [ ] Rust test: a spare with another environment is not used.
- [ ] Implement, commit.

### Task 5: The button, and starting by itself

**Files:** `src/components/ui/TopBar.tsx`, `src/hooks/useBackgroundWork.ts`; tests `TopBar.test.tsx`, `backgroundWork.test.tsx`; e2e.

- "Generate assets" left of Export video, on Map and Video. Working: percent, press for Pause. Paused: Resume. Nothing to make: disabled, tip "Everything is ready". At 1180 px and less only its icon.
- `generateAll()`: also what waited as out of date and what failed; saves first; in a new project the same way as Export.
- `state.started` beside `state.opened`: set by a save, the button, or opening Video. Over the map parts are listed only after a save, as today, and work begins 10 s after the last save, so that typing is over.

- [ ] Tests: starts after a save and not before, not when paused; the button's four states; old parts only by the button.
- [ ] Implement; `ja` words; look at it at 1440, 1000 × 600, dark and Japanese.
- [ ] Commit.

### Task 6: Check everything

- [ ] Whole project on the copy from nothing, before and after, in minutes.
- [ ] Vitest, pytest (only the 6 known failures), cargo test, tsc, build, ruff, e2e.
- [ ] CODEMAP and pymap notes, one final review, one fix pass.

## Not in this plan

Overview and ending playing live (own plan), the graphics chip, keeping one Python for several parts (settings of one part would leak into the next).
