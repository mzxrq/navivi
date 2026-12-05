# Refactoring Phase 2: composition instead of mixins

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** `SpatialRenderer` and `GraphicsEngine` hold collaborators and delegate; no `_...Mixin` class is left and no
module is over about 800 lines.

**Architecture:** one collaborator at a time, leaves first. A collaborator gets what it needs in `__init__` (the
graphics engine, colors, small callables) and never reaches back into the renderer's other methods unless the task
says so. Callers change to `self.<name>.<method>`; no forwarding aliases stay behind.

**Spec:** `docs/REFACTORING_PLAN.md`, Phase 2.

## Global Constraints

- Frames and videos do not change; no render version bump. A golden that needs updating: stop and ask.
- One task, one commit, no `Co-Authored-By` lines. Nothing pushed.
- `main.py` arguments and JSON output, `job_config.json` and `timeline.json` stay as they are.
- Edit files directly; UTF-8 without BOM. No GPU step without asking.

## Checks for every task

From `src-tauri/src-python`: `python -m ruff check .`, `python -m pytest -q tests`, and
`python ../../.agents/scratch/framediff.py . <out.json>` compared with the output made from the code before Phase 2
(every frame equal).

## Review Focus

- `finale_step` and tests build layout objects without a `SpatialRenderer`: they must still get the collaborators.
- Per-project pin colors must still reach every collaborator that draws pins.
- `_is_loop_route` reads `job_config.json` lazily; a collaborator must not read it at construction.
- Tests that stubbed a mixin method must stub the collaborator, or they silently test nothing.

## Tasks (in order; each is expanded here when it starts)

### Task 1: `PinPainter`

**Files:** `spatial_renderer/pins.py`, `base.py`, `__init__.py`, every caller of a pin method,
`videopipeline/finale_step.py`, the tests that use `_PinMixin`.

**Produces:** `pins.PinPainter(graphics, config=None, is_loop_route=lambda: False)` with `color`, `obstacle_points`,
`declutter`, `pop_scale` (static), `draw`, `draw_dot_color`, `draw_dot`, `label_and_color`, and the colors
`start_color`, `end_color`, `drawn_color`, `stopby_color`. The renderer holds it as `self.pins`.
`_build_freeze_frame` is not pin code: it moves to `overview_animation.py`.

- [x] Test first: `tests/test_pin_painter.py` (default colors, project colors, loop-route "E" split)
- [x] Move the code, change callers and tests, delete `_PinMixin`
- [x] Checks; commit `refactor: pins are their own object, not a renderer mixin`

Done 2026-12-05: 2,000 tests pass, ruff clean, all 4,464 comparison frames (28 scenarios) equal. The finale's recap
layout is now a plain `_PopupMixin()` with its own `pins`.

### Task 2: pacing becomes plain functions (`overview_pacing.py`)

- [x] Done 2026-12-05: `build_mode_breakpoints`, `mode_at_fraction`, `build_overview_path` (speed factors passed in);
      `_OverviewPacingMixin` is gone. 2,000 tests pass, ruff clean, all 4,464 comparison frames equal.

### Task 3: `CardPainter` and `HudPainter` out of `GraphicsEngine` (`popup_box.py`, `cards.py`)

- [x] Done 2026-12-05: `engine.cards` (`popup_box.CardPainter`, with `leader.py` and `pill_badge.py`) and `engine.hud`
      (`hud.HudPainter`). 2,000 tests pass, ruff clean, the 28 comparison scenarios are equal. The summary cards stay in
      `cards.py` until Task 9.

### Task 4: `CardLayout` (`popups.py`, `card_spots.py`); the pill lattice in its own file

- [x] Done 2026-12-05: `popups.py` is gone. `renderer.layout` (CardLayout, with `layout.pills`, `layout.slots`),
      `renderer.stage` (CardStage), `layout_geometry.py`, `layout_spaces.py`. The unreachable radial layout was removed
      first, in its own commit. 2,000 tests pass, ruff clean, the 28 comparison scenarios are equal. The finale's
      fingerprint lists the new files, so each finale renders once more.
### Task 5: `Ending` (`transitions.py`)

- [x] Done 2026-12-05: `renderer.ending`. It takes the renderer, only for state it shares with the overview (last frame,
      tail length, recap plate, summary card spot). 1,999 tests passed in the full run and the one stale test double passes
      after the fix; ruff clean; the 28 comparison scenarios are equal.

### Task 6: `CourseOverview` (`course.py`)

- [x] Done 2026-12-05: `renderer.course` (CourseOverview) and `renderer.zoom` (ClusterZoom, which the walk shares). The
      course keeps its own drawing state; only the title, closed places, last frame and last-render results stay on the
      renderer. 1,999 tests passed in the full run and the one stale test double passes after the fix; ruff clean; the 28
      comparison scenarios are equal (the comparison script needs `CourseOverview` in place of the old mixin name).
      `course.py` is still about 1,400 lines.

### Task 7: `WalkOverview` (`overview.py`, `overview_animation.py`)

- [x] Done 2026-12-05: `renderer.walk` (WalkOverview) and `renderer.walk_animation` (WalkAnimation). Only methods moved:
      the render's state stays on the renderer, since the two share most of it.

### Task 8: `LegMapRenderer` (`waypoints.py`)

- [x] Done 2026-12-05 (with Task 7): `renderer.legs`. No renderer mixin is left. 1,988 tests passed in the full run and the
      12 stale test doubles pass after the fix; ruff clean; the 28 comparison scenarios are equal; one 2D leg gives 664
      identical frames. Still open: `overview.py`, `overview_animation.py`, `course.py`, `waypoints.py` are over 800 lines.

### Task 9: the remaining `GraphicsEngine` mixins

- [x] Done 2026-12-05 (before Tasks 5-8, as it is a leaf): `engine.draw`, `engine.sprites`, `engine.icons`,
      `engine.fullscreen`, `engine.summary`. No graphics mixin is left. 1,989 tests passed in the full run and the 11 stale
      test doubles pass after the fix; ruff clean; the 28 comparison scenarios are equal. Still open: `cards.py` is about
      1,200 lines.

### Task 10: typed `OverviewSettings` instead of `self.config` reads

- [x] Done 2026-12-05: `vdoprocessing/overview_settings.py`, a typed view of the live config dict (the pipeline adds to it
      after the renderer is built, so it must not copy). Construction-time reads in `base.py` and `pins.py` stay: they already
      become attributes. 2,001 tests passed and the one stale test passes after the fix; ruff clean; the 28 comparison
      scenarios are equal; one 2D leg gives 664 identical frames.

