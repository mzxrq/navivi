# Time Estimate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The app tells how long the video takes to make, within 20 % on a PC that has rendered before and as an honest range on one that has not.

**Architecture:** The pipeline times each piece it really makes (`render_timings.py`). A predictor lists the pieces a render would make now, using the pipeline's own reuse rules (`render_pieces.py`). `render_estimate.py` multiplies the two; a one-time speed test scales reference rates for pieces this PC has never made.

**Tech Stack:** Python 3.14, pytest, Playwright (Chromium), FFmpeg; React 19 + TS, Vitest, Lingui.

**Spec:** `docs/superpowers/specs/2026-12-22-map-editor-design.md`, section 1

## Global Constraints

- Within 20 % on this PC for: a full render, a full render of a longer project, a render after editing one stop.
- Reused pieces are never recorded. The old `render_timings.json` is neither read, changed nor deleted.
- Rate = total seconds / total size over the last samples, never a median.
- Samples are kept apart per voice engine and quality, photo clip engine, and frame size.
- No project renders anything again because of this work, except the ending once (its reuse key changes in Task 1; today it is remade every time anyway).
- Timing must never fail a render: errors are logged and ignored.
- The time includes exporting the final file.
- Approved words: "About {x} to make" 作成時間 約{x} · "About 10 to 20 min to make" 作成時間 約10〜20分 · "Nothing new to make" 新しく作るものはありません · "Measuring this PC's speed…" このPCの速度を測定中…
- Lean comments; notes go in `.agents/pymap/` and `.agents/CODEMAP.md`. No attribution lines in commits. `Cargo.toml` stays uncommitted.
- Test renders run on throwaway copies of a project, with the timings file pointed elsewhere (`NAVIVI_TIMINGS_FILE`).

## Review Focus

1. A render cancelled or crashed half-way: finished pieces keep their times, the unfinished one records nothing (Task 2).
2. A line served from the shared voice cache: almost no time, so it must not count as speed (Task 2).
3. "Make cards editable" and "Make everything again" remake unchanged pieces: they must show the full time, not zero (Task 6).
4. A project never rendered, or whose clips were deleted: every piece counts (Task 3).
5. The speed test fails or has no browser: the estimate still answers, as a wider range (Task 5).

---

### Task 1: The ending is reused when nothing changed

Its reuse key includes the modified time of `.navivi/gpsdata/gpsdata.csv`, which `GPSParser.clean_data` rewrites on every render. So the ending is made again each time: about 115 s in every recorded run.

**Files:** Modify `services/vdoprocessing/videopipeline/finale_step.py` · Test `tests/test_finale.py`

**Interfaces:** Produces `finale_is_current(project_config_path: str) -> bool` (no rendering, never raises, False when unsure), using the same key as `render_finale_clip`.

- [ ] **Step 1: Failing tests.** `test_a_rewritten_gps_file_with_the_same_track_keeps_the_finale`: as `test_an_unchanged_finale_is_reused…`, but between the two renders rewrite the csv with the same text and `os.utime` it 60 s later; `len(captures) == 1`. `test_a_changed_track_remakes_the_finale`: move one point; `len(captures) == 2`. `test_finale_is_current_agrees`: False before the first render, True after, False after editing a stop's name.
- [ ] **Step 2:** `python -m pytest -o addopts="" tests/test_finale.py -q`: the first and third fail.
- [ ] **Step 3:** `_clip_key` takes the `route` points (rounded to 7 decimals) in its inputs instead of the csv in its files. Move everything `render_finale_clip` does up to the key into one helper that both functions call.
- [ ] **Step 4:** Same command: all pass. Commit `fix: the ending is no longer made again when nothing changed`.

### Task 2: Time each piece really made

**Files:** Create `services/render_timings.py` · Modify `audio_step.py` (`_speak`), `services/tts/clients.py` (`_post_speech`, server start), `upscale_step.py` (`_upscale_photo`), `services/vdoprocessing/img2vdo.py` (`process_attraction_video`, after its reuse check), `intro_step.py`, `route2vdo.py` (`_run_leg`, overview when not reused), `finale_step.py`, `outro_step.py`, `pipeline.py` (stages; `render_from_timeline`) · Test `tests/test_render_timings.py`

**Interfaces:** Produces
- `KINDS = ("voice", "voice_start", "photo", "clip", "intro", "overview", "leg", "ending", "outro", "export", "stage")`
- `piece(kind: str, variant: str = "", name: str = "")`: context manager yielding an object with `.units: float`; the caller sets units (characters, photos, seconds of video; 1 for `voice_start` and `stage`). Units of 0 or an exception record nothing.
- `load() -> dict` and `rate(kind, variant) -> tuple[float, int]` (seconds per unit, sample count); `made() -> set[tuple[str, str]]` (kind, name) in this run; `timings_path() -> Path` = `Documents/Navivi/render_timings_v2.json`, or `NAVIVI_TIMINGS_FILE`.
- File: `{"pieces": {"leg|1920x1080": [{"units": 12.75, "seconds": 57.2}, …]}, "pc": {}}`, last 20 per key, written atomically.

- [ ] **Step 1: Failing tests** (monkeypatched clock): `test_a_nested_piece_is_taken_off_its_parent` (a 10 s `stage` holding a 7 s `leg` records 3 and 7); `test_units_zero_records_nothing`; `test_an_exception_records_nothing_and_passes_on`; `test_rate_is_total_over_total` (10 s/1 and 10 s/9 units give 2.0, not 5.6); `test_a_broken_file_is_treated_as_empty`; `test_keeps_the_last_twenty`; `test_cached_lines_record_no_voice` (client stub that sends nothing).
- [ ] **Step 2:** Run them: fail with the module missing.
- [ ] **Step 3:** Implement `render_timings.py` with a stack for nesting.
- [ ] **Step 4:** Place the timers. Voice: units = characters of the distinct texts `_post_speech` sent (`client.sent_texts`, cleared by `_speak`), so retakes add time but not size; a voice add-on without `sent_texts` uses the text's length. Variant: engine and quality for voice, `ai`/`cpu` for clips, `WxH` for overview, leg, ending, intro, outro and export. `StageRecorder` becomes one `stage` piece per stage, its variant `<stage>:made` or `<stage>:idle` by whether a piece was made in it.
- [ ] **Step 5:** Run the new tests and `tests/test_pipeline_stages.py`: pass. Commit `feat: the pipeline times each piece it really makes`.

### Task 3: Which pieces a render would make

**Files:** Create `services/render_pieces.py` · Modify `route2vdo.py` (`_run_leg` adds `"span": [start waypoint id, end waypoint id]` beside `parts` in the leg's `inputs.json`; not part of any key), `outrocard.py` (`board_is_current`, from the check at the `.board.key` read) · Test `tests/test_render_pieces.py`

**Interfaces:**
- Consumes `finale_is_current`; existing `_spoken_text_matches`, `_voice_matches`, `cached_path`, `_checkpoint_parts`, `_route_changes`, `route_inputs_hash`, `write_sub_config`.
- Produces `@dataclass Piece: kind: str; variant: str; name: str; units: float; make: bool` and `pieces(project_config_path: str) -> list[Piece]`. `name` equals the one Task 2 records.

Rules:
- **voice:** the pipeline's own check per text (missing file, other words, other voice; locked is kept). `voice_start` = 1 + (texts to make - 1) // 4 when any is made, because the server restarts every fourth text.
- **photo:** no valid `cached_path`. **clip:** its photos, moves or voice changed, or no file.
- **overview, legs:** `_route_changes` against the render manifest, leaving out `route.leg_voice`, `route.leg_lengths` and `route.geometry`. A leg is made when its file is missing, its voice is made, its `legSeconds` differ, its `route_inputs` differ, or `route.leg_version`, `route.hud`, `route.leg_page` or `route.leg_storyboard` changed. A leg rendered before `span` existed follows the manifest alone.
- **ending:** not `finale_is_current`, or the last leg is made. **outro:** always, except a current photo board. **intro, export:** always.
- **Lengths:** the finished file's length when that piece's voice is unchanged; else `legSeconds`; else the voice file; else characters / `plan_budget(...)["cps"]`; a leg with no voice is 5 s. Export = the sum of all clips.
- Settings that switch a part off (`skip_rich_media`, `enable_attraction_videos`, `enable_intro`, `enable_outro`, `enable_finale`, the scene list, `skipAssetGeneration`) give no piece. A sub course adds its own pieces, names starting `sub:`.

- [ ] **Step 1: Failing tests** on a small project with stub files, comparing the names with `make=True`: never rendered = everything; untouched after a render = only `intro`, `outro`, `export`; one stop's narration edited = that voice, its leg or clip; `legSeconds` changed = that leg; line color changed = overview; a deleted leg file = that leg; `skip_rich_media` = no voice or clip; a locked voice = not made.
- [ ] **Step 2:** Run: fail. **Step 3:** Implement. **Step 4:** Run: pass, and `tests/test_route*.py` still pass.
- [ ] **Step 5:** At the end of `run_full_pipeline`, log `Estimate check: …` with estimated and real seconds, and any piece predicted wrongly (`pieces()` taken before the run against `made()`). Commit `feat: predict which pieces a render makes`.

### Task 4: The estimate

**Files:** Rewrite `estimate` and `workload` in `services/render_estimate.py` · Test `tests/test_render_estimate.py`, `tests/test_render_estimate_tts.py`, `tests/test_upscale_step.py` (uses `workload`)

**Interfaces:**
- Consumes `pieces`, `rate`. Produces `estimate(project_config_path: str) -> dict`: `success`, `low_seconds`, `high_seconds`, `total_seconds`, `stages`, `full_seconds`, `full_stages` (all pieces, for forced renders), `nothing_new: bool`, `needs_speed_test: bool`, `hardware`. Stage keys stay `gps, tts, subtitles, upscale, attraction, route, intro` plus `export`. `main.py` passes the path.
- `REFERENCE_RATES: dict[str, float]`: seconds per unit of this PC, filled in Task 7. Voice keeps the existing engine functions (`cpu_narration_seconds`, `kokoro_…`, `qwen3_…`).

- [ ] **Step 1: Failing tests:** a measured piece uses its rate and gives `low == high`; an unmeasured one gives 0.7x to 1.5x; `make=False` adds nothing to `total_seconds` but counts in `full_seconds`; `nothing_new` when only intro, outro and export remain; stages sum to the total; a leg set to 60 s costs more than one of 10 s.
- [ ] **Step 2:** Run: fail. **Step 3:** Implement; remove the unused old history code. Move old tests to the new shape only where they checked the old formula. **Step 4:** Run all three files: pass. Commit `feat: the estimate counts only what will be made`.

### Task 5: Speed test for a new PC

**Files:** Create `services/speed_test.py` · Modify `main.py` (mode `speed_test`), `src-tauri/src/commands/python.rs` (`UTILITY_MODES`), `src/services/sidecar.ts` (`READ_ONLY_MODES`) · Test `tests/test_speed_test.py`

**Interfaces:** Produces `pc_id() -> str` (processor, cores, graphics card), `run() -> dict` (`draw`, `encode`, `cpu` in seconds; a part that fails is None), saved under `pc` with its id; `scale(kind: str) -> float`, 1.0 without a result. `needs_speed_test` is true when no result matches `pc_id()`.

- [ ] **Step 1: Failing tests:** `scale("leg")` is 2.0 when `draw` took twice the reference; a new `pc_id` asks again; a failed browser leaves `draw` None and `scale` 1.0.
- [ ] **Step 2:** Run: fail. **Step 3:** Implement. `draw`: 60 full-size captures of a local WebGL page through `browser.open_page`, no network. `encode`: 5 s of test pattern with the pipeline's own encoder settings. `cpu`: a fixed NumPy job. `draw` scales overview, leg and ending; `encode` scales clip, intro, outro and export; `cpu` scales voice and photo.
- [ ] **Step 4:** Run: pass. `python main.py speed_test {}` answers in 15 s or less here. `cargo check` passes. Commit `feat: a short speed test for a new PC`.

### Task 6: Show it in the app

**Files:** Modify `src/services/renderEstimate.ts`, `src/hooks/useRenderEstimate.ts`, `StatusBar.tsx`, `GenerateDialog.tsx`, `CardsBanner.tsx`, `src/locales/*` · Test `tests/services/renderEstimate.test.ts`

**Interfaces:** Produces `estimateLabel(e: RenderEstimate): string`. One time when `high <= low * 1.25`, else a range rounded to 5 min from 10 min up.

- [ ] **Step 1: Failing tests:** 840/840 s gives "About 14 min to make"; 600/1200 s gives "About 10 to 20 min to make"; 3000/4800 s gives "About 50 min to 1 h 20 min to make"; `nothing_new` gives "Nothing new to make".
- [ ] **Step 2:** Run: fail. **Step 3:** Implement the label and the three screens:
  - Status bar: `estimateLabel`. When `needs_speed_test` and nothing is rendering, show "Measuring this PC's speed…", run `speed_test` once per app start, then ask again. Also ask again when a render finishes.
  - Dialog: `full_*` when "Make everything again" is on, and for every group ticked for deletion. The last row uses the existing words "Title and ending cards"; a new row "Export video" (existing words) shows `export`. The note under the list needs new words, **to be approved with this plan**: "Based on your earlier renders on this PC. Other programs running at the same time make it slower." このPCでの過去の作成時間をもとにしています。ほかのソフトを同時に使うと遅くなります。
  - `CardsBanner`: `full_stages.route`.
- [ ] **Step 4:** Lingui extract, Japanese, compile. `npx tsc --noEmit`, `npm test`, `npm run e2e`: pass. Look at the status bar and dialog in light and dark, English and Japanese. Commit `feat: show the time to make as one number or a range`.

### Task 7: Prove it with real renders

**Files:** Modify `REFERENCE_RATES` and the speed test's reference values; update `.agents/pymap/services/render_estimate.md` and the other touched notes.

- [ ] **Step 1:** Copy `shirahama_cards_test`, force a full render with an empty timings file. Fill the reference values from its recording.
- [ ] **Step 2:** With an empty file again, check that the first-render range contains that real time.
- [ ] **Step 3:** With the recording kept, measure estimate against real time for: the same project forced again; a longer project, forced; one stop's narration edited; nothing edited (the ending must be reused). Every one within 20 %, and the log's `Estimate check` names no wrongly predicted piece. Fix and repeat what misses.
- [ ] **Step 4:** Full Python suite (known font and pixel failures on this PC aside), then push and open the pull request with the before and after table.
