# Refactoring Phase 0 (safety net) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A one-pixel overview layout change or a changed timeline field fails a test.

**Architecture:** Golden files under `tests/golden/`, compared by a small shared helper. Tests only; no production code changes.

**Tech Stack:** pytest, OpenCV, the existing `SpatialRenderer`, `build_timeline`, `build_tour_script`.

**Spec:** `docs/REFACTORING_PLAN.md` (Phase 0)

## Global Constraints

- Behavior does not change. No production code is edited. No render version bump.
- CPU only, no network, no GPU.
- No test may skip (CI fails on a skip) and none may write outside `tmp_path` (CI runs `-n auto`), except when updating goldens.
- A missing golden fails the test. Goldens are written only with `NAVIVI_UPDATE_GOLDENS=1`.
- Checks, from `src-tauri/src-python`: `python -m pytest -q tests` and `python -m ruff check .`.
- Local Python (3.14) lacks some modules: 18 tests fail on `main` for that reason. Compare against that list; CI is the full check.

## Review Focus

- Fonts differ between Windows 11 and CI's Windows Server: the image golden must pass on CI, not only locally (Task 1, step 6).
- A golden that pins an empty frame (cards never drawn) catches nothing: look at each PNG before committing it (Task 1, step 4).
- Absolute `tmp_path` strings or `\` separators leaking into the timeline golden make it fail on every run (Task 2).
- A skipped or auto-created golden passes silently: missing file must fail (Task 1, step 2).

## Already covered (no task)

- **CI step:** `.github/workflows/ci.yml` already runs ruff, pytest, typecheck, `npm test` and `cargo test`.
- **Narration cue plan:** `tests/test_narration_cues.py` already asserts exact `leg_walk_plan`, `cue_times` and `add_default_cues` results.

---

### Task 0: Branch

**Precondition:** PR #63 is merged.

- [ ] `git switch main && git pull && git switch -c chore/refactor-phase0`
- [ ] `.gitignore`: `*.md` also hides this plan. Add `!docs/superpowers/plans/*.md` after `!docs/*.md`.
- [ ] Tick the GPU check box in `docs/OVERVIEW_RULES.md` (the user confirmed it was done) and the Phase 0 CI box in `docs/REFACTORING_PLAN.md`.
- [ ] Commit (with this plan file): `docs: add the Phase 0 plan; tick the overview GPU check`

### Task 1: Golden last frames (walk, map, course)

**Files:**
- Create: `src-tauri/src-python/tests/golden.py`, `tests/test_golden_frames.py`, `tests/golden/overview_{walk,map,course}.png`
- Modify: `.gitignore` (after the `src-python/**/*.png` line: `!src-tauri/src-python/tests/golden/*.png`)

**Interfaces:**
- Produces, in `tests/golden.py` (`tests` is a package: `from tests.golden import check_image, check_text`):
  - `GOLDEN = Path(__file__).parent / "golden"`
  - `check_text(name: str, text: str) -> None`: UTF-8, `\n` newlines, exact equality.
  - `check_image(name: str, image: np.ndarray) -> None`: same shape and `np.array_equal`; the failure message gives the count of differing pixels and their bounding box.
  - Both write the golden instead when `NAVIVI_UPDATE_GOLDENS=1`.

- [ ] **Step 1: Write the test**

Based on `tests/test_overview_styles_render.py`, with a 1280x720 plain grey background, six places with ASCII names (one stop-by, one without a photo), and plain-colour photos:

```python
@pytest.mark.parametrize("style", tuning.OVERVIEW_STYLES)
def test_the_last_overview_frame_is_unchanged(style, tmp_path):
    ...
    png = renderer.render_overview(str(background), points, names, popups, 10, preview_recap_only=True)
    check_image(f"overview_{style}.png", cv2.imdecode(np.fromfile(png, np.uint8), cv2.IMREAD_COLOR))
```

`preview_recap_only` already returns a lossless PNG of the last frame, so no video decoding. Course needs `overview_cue_seconds` and `overview_audio_seconds` in config (`start`, `1`, `2`, `end`, `extras`) so the stop-by is drawn. Pass `summary` and `point_modes` so the totals card and rail are in the frame.

Card and HUD text uses the bundled `assets/fonts/LINESeedJP-*` first, so with CI's same Pillow and OpenCV the image should match. Stub `renderer._get_job_config = lambda: {}` so no `job_config.json` above the output folder is read.

- [ ] **Step 2: Run it; expect 3 FAIL, "golden missing".**

Run: `python -m pytest -q tests/test_golden_frames.py`

- [ ] **Step 3: Write the goldens** with `NAVIVI_UPDATE_GOLDENS=1`, then run twice without it. Expected: 3 passed both times.
- [ ] **Step 4: Open all three PNGs.** Each must show the route, pins, cards with leaders and the summary. If themed (Chromium-drawn) panels appear, turn the theme off in the test config.
- [ ] **Step 5: Prove it catches a change.** Temporarily add 1 to the x returned by `popup_card_geometry` (`popup_box.py`), run, expect FAIL for all three, then revert. If a style still passes, it places cards elsewhere (walk/map: `_ov_layout_stay_cards`; course: `_course_cards`): nudge there for that style. Revert (`git diff --stat services` is empty).
- [ ] **Step 6: Commit** `test: golden last frames for the three overview styles`. Ask the user to push (or to allow it), then check the CI Python job.
  If it fails on CI only (font rendering), replace the image comparison with `check_text` of the card boxes, scales and pin coordinates as JSON, rounded to whole pixels, and ledger that as a ruling.

### Task 2: Golden timeline and overview script

**Files:**
- Create: `tests/test_golden_planners.py`, `tests/golden/timeline.json`, `tests/golden/script_{walk,course}.txt`

**Interfaces:**
- Consumes: `check_text` from `tests/golden.py`; `from tests.test_course_script import _island_course`.

- [ ] **Step 1: Write the tests**
  - `test_the_timeline_is_unchanged`: like `test_finale.py`'s timeline test (monkeypatch `timeline_step._duration` to 10.0, empty files). Project of three waypoints with intro, overview, two legs, one attraction and the outro, plus one leg audio and SRT, `attraction_fade_seconds=0.5`. Replace `str(tmp_path)` with `<project>` and normalize separators in every string of the parsed JSON, then dump with `indent=1, sort_keys=True, ensure_ascii=False`. Assert the text has no `:\` and no `Temp` (font and look fields can carry machine paths).
  - `test_the_tour_script_is_unchanged[walk|course]`: `build_tour_script(project, cache)` from `_island_course()` (walk: drop `overview_style`). Golden text is the script, a newline, then the report as the same JSON.
- [ ] **Step 2: Run; expect FAIL "golden missing".**
- [ ] **Step 3: Write goldens, run twice without the variable (expect 3 passed), and read the files.** The timeline must contain every clip in order, a subtitle and a fade; no temp path.
- [ ] **Step 4: Prove it catches a change:** edit one field in the golden timeline, expect FAIL, restore it.
- [ ] **Step 5: Commit** `test: golden timeline and overview scripts`

### Task 3: Record run time and close the phase

- [ ] Add under Phase 0 in `docs/REFACTORING_PLAN.md`: test count, local serial time (2026-12-04 before Phase 0: 1,947 tests, 11m40s) and the CI Python job time (10m25s with setup), re-measured after Tasks 1 and 2.
- [ ] Tick the remaining Phase 0 boxes, set the status line, add one line to `.agents/CLAUDE.md`: how to update goldens, and that updating one during a refactor is a stop condition.
- [ ] Run pytest and ruff. Expected: only the known local failures; ruff clean.
- [ ] Commit: `docs: close refactoring Phase 0`
