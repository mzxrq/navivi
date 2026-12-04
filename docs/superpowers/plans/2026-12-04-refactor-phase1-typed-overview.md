# Refactoring Phase 1 (typed overview data) Implementation Plan

> **Decision (2026-12-05):** Tasks 0–9 done. Task 10 (delete the dict path) is replaced by keeping the popup dict as
> the carrier and boundary; every card key goes through the typed model (see `docs/REFACTORING_PLAN.md` Phase 1).
> Full suite: 1,996 passed; ruff clean; frames identical to the pre-refactor code.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Overview renderer modules read no popup dictionary keys; one place computes a card's box.

**Architecture:** `spatial_renderer/model.py` holds five dataclasses. Each has `from_popup(dict)` and a writer back (`to_popup()` / `apply(popup)`), so unconverted code keeps reading the dict while converted code reads the types. Consumers move one at a time (layout, walk, course, transitions); the dict keys and `to_popup()` are deleted last.

**Tech Stack:** Python dataclasses, pytest, the Phase 0 goldens.

**Spec:** `docs/REFACTORING_PLAN.md` (Phase 1), `docs/OVERVIEW_RULES.md` (8.18 cards), `.agents/CLAUDE.md` (overview cards, pill badges)

## Global Constraints

- Behavior does not change. Pixel output does not change: `tests/test_golden_frames.py` and `tests/test_golden_planners.py` pass **unchanged** after every task. A golden that needs updating is a stop condition: stop and ask.
- No render version bump: `LEG_RENDER_VERSION` and every other cache key stay as they are. No edit to `tuning.py` values.
- Public contracts fixed: `main.py` arguments and JSON output, `job_config.json`, `timeline.json`.
- One task, one commit; each builds and passes alone. A bug found on the way gets its own `fix:` commit, never mixed in.
- Checks, from `src-tauri/src-python`: `python -m pytest -q <targets>` per task, `python -m pytest -q tests` and `python -m ruff check .` at each phase boundary (Tasks 7 and 11). Local Python 3.14 has known failures (18 on `main`); compare against that list.
- No GPU render. Ask before any GPU step (roadmap rule 6).
- Do not edit a file another open branch changes (see Task 0).

## Review Focus

- **Shared mutable dicts.** One popup dict is held by several lists (`active_popups`, the walk's `flowing_visible`, `bp["popup"]`) and stamped in place (`popups.py` 1636-1637, 2595-2596). A typed copy made by `from_popup` goes stale if later code stamps the dict. Each conversion task pins "stamp after read is seen by the next reader" (Task 3 step 1).
- **`stay_box` present-or-absent.** `ap.get("stay_box")` is a truthiness test (absent, `None`, and `big` all mean different things at `popups.py` 2887, 3044, 3086). `CardSpot.fixed` must keep that exact test; pinned in Task 2.
- **Missing keys with defaults.** `card_scale` defaults to 1.0 (`popups.py` 2892), `pin_x` falls back to `x` (`course.py` 1053), `hud_corner` is usually `None`. Pin each default in Task 1.
- **Round trip.** `to_popup(from_popup(d)) == d` for every key a consumer may later read, including keys the types do not own (extra keys must survive). Pinned in Task 1.
- **Pill badges set `beside_box` and `card_scale` with `leaders=False`** (`_recap_cards_stamp`), and the ending clip builds its own dicts (`finale_step.py` 108, 182). Task 9 covers `tests/test_finale.py` and `tests/test_recap_pill_layout.py`.

## Verified facts (checked with Grep before planning)

- `card_box(ap)` is defined twice with an identical body at `course.py` 1055 (`_course_permit`) and 1078 (`_course_notice_callouts`).
- `stay_box` occurs 38 times: `popups.py` 13, `overview.py` 9, `course.py` 8, `overview_animation.py` 7, `cluster_zoom.py` 1. The stay-or-beside rule is at `popups.py` 2887-2892 (`_active_card_boxes`), 2917-2918 (`walk_card_hud`), 3026/3044/3086, and `overview.py` ~1086 (from the digest, line numbers shift; re-grep before editing).
- Tests touching the keys: `test_card_layout.py` (62 refs), `test_recap_pill_layout.py` (49), `test_overview_map_style.py` (13), `test_popup_box_edges.py` (11), `test_cards_above_pins.py` (11), `test_course_dense_zoom.py` (10), `test_walk_cluster_zoom.py` (9), `test_finale.py` (7), `test_walk_card_pop.py` (6), `test_repeated_cue.py` (5), `test_course_extras_timing.py` (5). `test_card_spots.py` and `test_stop_numbering.py` use no popup keys.
- Two of the digest's line counts are from regex and miss kwarg writes (`update(stay_box=...)`). Re-grep per key at the start of each conversion task; do not trust a count of 0 for writers.

## Out of scope

Phases 2-6 (composition instead of mixins, leg recorder split, settings, frontend, Rust). No frontend change. No render output change. `card_spots.py` geometry algorithms, `_BesideSpace` / `_RecapPopupsSpace` overlap code and `popup_box.py` drawing stay as they are (Phase 2 `CardLayout` / `CardPainter`). Roadmap 1.6 (`Waypoint` dataclass from `job_config.json`) is a separate plan once 1.1-1.5 land.

---

### Task 0: Gate (resolve before any code)

**This blocks starting.** `chore/pipeline-recap` (tip `9a323d58`) is not merged to `main` (`git merge-base --is-ancestor` false), and the roadmap says to merge it before Phase 0/1. It edits the same renderer files (`course.py`, `overview.py`, `popups.py`, `overview_animation.py`). The roadmap also asks whether `docs/OVERVIEW_RULES.md` Phases 2 and 3 go first (recommended: yes), because they edit the same files.

- [ ] Run `git branch --merged main` and `git merge-base --is-ancestor chore/pipeline-recap main`; run `git diff --stat main...chore/pipeline-recap -- src-tauri/src-python/services/vdoprocessing/spatial_renderer`. Paste the file list here.
- [ ] Ask the user, and record the answers in this file (replace the lines below), with date:
  - Merge `chore/pipeline-recap` first? Decision: no, do not merge (2026-12-04)
  - Do OVERVIEW_RULES Phases 2 and 3 land before Phase 1? Decision: yes, they land first (2026-12-04)
  - Is Phase 0 (`chore/refactor-phase0`) merged, or is Phase 1 stacked on it? Decision: Phase 1 is stacked on `chore/refactor-phase0` (2026-12-04)
- [ ] After the decision, rebase or merge so `git status` is clean, then redo the "Verified facts" Greps; fix any line numbers that moved. Run `python -m pytest -q tests/test_golden_frames.py tests/test_golden_planners.py tests/test_card_layout.py tests/test_recap_pill_layout.py` and record the baseline (expected: all pass).
- [ ] Commit the recorded decisions: `docs: record Phase 1 start gate decisions`

**Rollback:** doc-only.

### Task 1: The types, with round trip (`model.py`)

**Files:**
- Create: `src-tauri/src-python/services/vdoprocessing/spatial_renderer/model.py`, `tests/test_overview_model.py`

**Interfaces (produces):** all dataclasses are `@dataclass(frozen=False)`, each with `from_popup(cls, popup: Mapping) -> Self` and `apply(self, popup: MutableMapping) -> None` (writes only the keys the type owns, and writes a key only if it was present in the source or is non-default, so absent stays absent). `to_popup(self) -> dict` returns `apply` onto an empty dict. Keys and defaults:
- `Place`: `data: dict`, `index`, `order`, `label`, `x`, `y`, `pin_x`, `pin_y` (`pin_x`/`pin_y` fall back to `x`/`y` via the property `pin -> tuple[float, float]`).
- `CardSpot`: `stay_box`, `stay_scale`, `beside_box`, `card_scale` (default 1.0), `no_card` (False). Geometry arrives in Task 2.
- `PlaceTiming`: `expected_frame`, `cue_frame`, `cue_wait_frames`, `depart_frame`, `pop_frame`, `course_at`, `course_dist`, `leg_display_seconds`, `no_pause`.
- `LeaderStyle`: `leader_via`, `leader_from`, `leader_straight`, `leader_line_color`, `leader_line_width`, `leader_dashed`, `border_color`, `draw_leader_line`.
- `CardState`: `big`, `standing`, `leg_card`, `hud_corner`, `stopby_group`, `stopby_host`.

- [ ] **Step 1: Write the failing tests** (`tests/test_overview_model.py`):
  - `test_round_trip_keeps_every_key`: a popup dict with all keys above plus an unrelated `{"popup_image": "x"}`; for each type, `apply` onto a copy leaves the dict equal to the original.
  - `test_absent_stays_absent`: `{}` -> `from_popup` -> `apply` onto `{}` writes no key.
  - `test_defaults`: `CardSpot.from_popup({}).card_scale == 1.0`; `Place.from_popup({"x": 3, "y": 4}).pin == (3.0, 4.0)`; `{"pin_x": 1, "pin_y": 2, "x": 3, "y": 4}` gives `(1.0, 2.0)`.
  - `test_data_is_shared_not_copied`: `Place.from_popup(d).data is d["data"]` (the permit note and others are mutated through it).
- [ ] **Step 2:** `python -m pytest -q tests/test_overview_model.py` -> FAIL (module missing).
- [ ] **Step 3:** Implement `model.py`. Use a missing-sentinel so absent keys round trip; keep tuples for boxes.
- [ ] **Step 4:** Run the test -> PASS; run `python -m pytest -q tests/test_golden_frames.py` -> unchanged pass (nothing imports the module yet).
- [ ] **Step 5:** Commit `feat: typed overview card data (model.py), not used yet`

**Rollback:** delete `model.py` and its test; nothing imports them.

### Task 2: `CardSpot` owns the box geometry

**Files:** Modify `model.py`; Modify `tests/test_overview_model.py`.

**Interfaces (produces):**
- `CardSpot.fixed(self, big: bool = False) -> bool`: `bool(self.stay_box) and not big` (the exact truthiness at `popups.py` 2887, 3044, 3086).
- `CardSpot.layout_box(self, big: bool = False) -> tuple | None`: `stay_box` if fixed else `beside_box`.
- `CardSpot.scale(self, big: bool = False) -> float`: `stay_scale` if fixed else `card_scale`.
- `CardSpot.footprint_box(self, footprint: Callable[[float], tuple[float, float]], big=False) -> tuple[float, float, float, float] | None`: `(x, y, x + w, y + h)` from `layout_box` and `footprint(scale())` (`footprint` is `graphics.beside_card_footprint`, passed in so `model.py` imports no renderer).
- `CardSpot.as_beside(self) -> CardSpot`: a copy with `beside_box = stay_box`, `card_scale = stay_scale` (what `walk_card_hud` 2917-2918 and 3026/3045 do by hand).

- [ ] **Step 1: Write the failing tests** that pin today's rule against the code it replaces, using a stub `footprint = lambda s: (100*s, 60*s)`: fixed card gives `stay_*`; `big=True` with `stay_box` gives `beside_*`; no `stay_box` gives `beside_*` with default scale 1.0; empty `stay_box` (`None`, `()`) is not fixed; `footprint_box` for `stay_box=(10, 20), stay_scale=0.5` equals `(10, 20, 60, 50)` (the `course.py` 1058-1059 arithmetic); `as_beside` copies the stay values.
- [ ] **Step 2:** Run -> FAIL. **Step 3:** Implement. **Step 4:** Run -> PASS, goldens unchanged.
- [ ] **Step 5:** Commit `feat: CardSpot owns the stay/beside box rule`

**Rollback:** `git revert`; no consumer yet.

### Task 3: Convert layout (popups.py placement + overview.py stay layout)

**Files:** Modify `popups.py` (`_layout_ring_cards` ~1607, `_layout_radial_cards` ~2520, `_layout_recap_cards`/`_recap_cards_stamp` ~2387-2596, `_active_card_boxes` ~2863, `walk_card_hud` ~2900), `overview.py` (`_ov_layout_stay_cards` ~1036). Do **not** touch `_BesideSpace`, `_RecapPopupsSpace`, `card_spots.py` (Phase 2).

- [ ] **Step 1: Pin first.** Add to `tests/test_card_layout.py` (or a new `tests/test_card_layout_pin.py`) a test that runs the ring layout and the stay layout on a fixed 6-popup set (reuse the fixture style of `test_card_layout.py`) and asserts the exact `beside_box`, `card_scale`, `stay_box`, `stay_scale`, `no_card` per popup as literals captured from today's code. Add the staleness case: stamp `beside_box` on the dict after a `CardSpot.from_popup`, and assert `_active_card_boxes` still reports the stamped value. Run on unmodified code -> PASS. Commit with step 4 (the pin is the red-to-green witness for the move).
- [ ] **Step 2:** In `_active_card_boxes`, `walk_card_hud`, and `_ov_layout_stay_cards`, replace the hand-written stay/beside rule with `CardSpot.from_popup(p)` + `fixed` / `layout_box` / `scale` / `as_beside`, writing results back with `spot.apply(p)`. Stamps in the layout functions (1636-1637, 2595-2596) become `spot.beside_box, spot.card_scale = ...; spot.apply(p)`. Keep dict keys as the interchange; callers outside this task still read them.
- [ ] **Step 3:** `python -m pytest -q tests/test_card_layout.py tests/test_card_spots.py tests/test_cards_above_pins.py tests/test_recap_pill_layout.py tests/test_overview_map_style.py tests/test_popup_box_edges.py tests/test_golden_frames.py` -> all pass, goldens untouched.
- [ ] **Step 4:** Commit `refactor: layout reads and writes card boxes through CardSpot`

**Rollback:** `git revert` the commit; dict keys were never removed.

### Task 4: Convert walk (overview.py, overview_animation.py, cluster_zoom.py)

**Files:** Modify `overview.py` (`_set_cue_waits`, `_match_expected_frames`, `_set_leg_display_seconds`, `_set_cue_frames`), `overview_animation.py` (`_queue_if_reached`, `_pop_trigger`, `_walk_arrive`, `_plan_cue_wait`, `_arrive_*`, `_settle_card`, `_hold_final_cards`, `_walk_zoom_spot`, `_walk_zoom_big_spot`), `cluster_zoom.py` (`stay_box` read ~1).

- [ ] **Step 1: Pin first.** In `tests/test_walk_card_pop.py` / `tests/test_walk_cluster_zoom.py` (extend, same fixtures) assert today's per-popup `expected_frame`, `cue_frame`, `cue_wait_frames`, `depart_frame`, `leg_display_seconds`, `no_pause`, `pop_frame` for a small walk plan, as literals. Run on unmodified code -> PASS.
- [ ] **Step 2:** Read through `PlaceTiming`, `CardSpot`, `CardState` (`big`, `standing`, `hud_corner`) in those functions. The writers `_set_*` fill `PlaceTiming` and `apply` it. Because these functions mutate dicts that live in several lists, apply after each mutation (never hold a typed object across a stamp).
- [ ] **Step 3:** Run `tests/test_walk_card_pop.py tests/test_walk_cluster_zoom.py tests/test_repeated_cue.py tests/test_overview_stopby_passby.py tests/test_card_layout.py tests/test_golden_frames.py` -> pass, goldens untouched.
- [ ] **Step 4:** Commit `refactor: the walk overview reads timing and card state through the model`

**Rollback:** `git revert`. Check `git diff --stat` shows no golden file.

### Task 5: Convert course (course.py)

**Files:** Modify `course.py` (`_course_timing`, `_set_reveal_times`, `_course_cards`, `_course_permit`, `_course_notice_callouts`, `_zoom_card_place`).

- [ ] **Step 1: Pin first.** In `tests/test_course_extras_timing.py` and `tests/test_course_dense_zoom.py`, assert today's `course_at`, `course_dist`, `pop_frame` and the `card_box` values the two callouts use (call `_course_permit` / `_course_notice_callouts` on the existing fixture and assert the `cards` boxes passed to `PermitCallout` / `NoticeCallouts` as literals). Run -> PASS on unmodified code.
- [ ] **Step 2:** Delete both inline `card_box` (lines ~1055 and ~1078) and the duplicated `pin()` helper; use `Place.pin` and `CardSpot.footprint_box(self.graphics.beside_card_footprint)` guarded by `ap["index"] in scene.cards` (the guard stays at the call site, it is not geometry).
- [ ] **Step 3:** `python -m pytest -q tests/test_course_extras_timing.py tests/test_course_dense_zoom.py tests/test_course_dead_air.py tests/test_card_layout.py tests/test_golden_frames.py` -> pass.
- [ ] **Step 4:** Commit `refactor: course draws card boxes from one CardSpot, drop the duplicate card_box`

**Rollback:** `git revert`.

### Task 6: Convert transitions, waypoints and the leg/HUD users

**Files:** Modify `transitions.py` (`beside_box`, `card_scale`, `leader_via`, `leader_from` reads; `wp = {"index", "data"}` ~519; `hud_corner` ~440), `waypoints.py` (`_leg_popups`, `_play_arrival` `border_color`, `hud_corner`), `spotlight.py` (`big_size`, `beside_box` writer), `map_style.py` (`attach_leg_cards`, `card_scale`), `pins.py` (`pin_x`/`pin_y`, `pop_frame` reads).

- [ ] **Step 1: Pin first.** Add `tests/test_overview_transitions_pin.py`: build the transition and arrival inputs from `test_golden_frames.py`'s popup shape, run `_play_arrival`'s popup preparation and the transition highlight popup, and assert the resulting dict keys and values as literals. Run on unmodified code -> PASS.
- [ ] **Step 2:** Convert each file's reads to the types (`Place`, `LeaderStyle`, `CardState`). `waypoints.py` builds `Place` once in `_leg_popups` and applies.
- [ ] **Step 3:** `python -m pytest -q tests/test_stop_numbering.py tests/test_leg_join.py tests/test_overview_map_style.py tests/test_golden_frames.py tests/test_golden_planners.py` -> pass.
- [ ] **Step 4:** Commit `refactor: transitions, arrivals and spotlight read popups through the model`

**Rollback:** `git revert`.

### Task 7: Phase boundary check (no commit unless a doc changes)

- [ ] `grep` per key: for each key in the five tables, list remaining string-literal uses outside `model.py` and `popup_box.py`: `Grep pattern '"(stay_box|stay_scale|beside_box|card_scale|no_card|expected_frame|cue_frame|cue_wait_frames|depart_frame|pop_frame|course_at|course_dist|leg_display_seconds|no_pause|big|standing|leg_card|hud_corner|stopby_group|stopby_host)"'` over `spatial_renderer/`. Expected: only the two remaining boundaries named in Tasks 8 and 9 (`popup_box.py` drawing, ending clip).
- [ ] Run the full suite and ruff: `python -m pytest -q tests`, `python -m ruff check .`. Expected: only the known local failures; ruff clean.
- [ ] If unexpected uses remain, add them to Task 8 instead of widening this one.

### Task 8: Convert the painter boundary (`popup_box.py`)

`popup_box.py` is in `mapfetcher/graphicengine`, the painter. Its signature takes a popup dict (`_render_popup_box(popup_info, ...)`) and public use is wide, so keep the dict boundary and read it once.

**Files:** Modify `mapfetcher/graphicengine/popup_box.py` (reads of `beside_box`, `card_scale`, `border_color`, `hud_corner`, `leader_*`, `draw_leader_line`, `leader_straight`, `big`, `leg_card`), `tests/test_popup_box_edges.py`.

- [ ] **Step 1: Pin first.** Extend `tests/test_popup_box_edges.py`: `popup_card_geometry` and `beside_card_footprint` for a fixed popup set (box, scale, leader via/from/straight) as literals, plus one drawn-pixel hash of a small card via `render_popup_box` (CPU) so a leader or border change fails. Run -> PASS on unmodified code.
- [ ] **Step 2:** At the top of `_render_popup_box` and `popup_card_geometry`, read once: `spot = CardSpot.from_popup(p)`, `leader = LeaderStyle.from_popup(p)`, `state = CardState.from_popup(p)`; replace scattered `.get(...)` with fields. `_beside_position` uses `CardSpot.beside_box`.
- [ ] **Step 3:** `python -m pytest -q tests/test_popup_box_edges.py tests/test_card_layout.py tests/test_golden_frames.py` -> pass.
- [ ] **Step 4:** Commit `refactor: the card painter reads one typed spot, leader style and state`

**Rollback:** `git revert`.

### Task 9: Pill badges and the ending clip (roadmap 1.4)

**Files:** Modify `popups.py` (`_layout_recap_cards`, `_recap_cards_stamp`, `_recap_cards_pin_of`, `_recap_popups_pin`, `_draw_recap_dot`), `videopipeline/finale_step.py` (`_recap_badges` ~108, 182, 230-238, `leader_straight`, `leader_line_color`, `draw_leader_line`, `_card_box` ~627).

- [ ] **Step 1: Pin first.** `tests/test_recap_pill_layout.py` (31 tests, 49 key refs) and `tests/test_finale.py` already pin this; add one test to `test_finale.py` that asserts the exact dicts `_recap_badges` hands to the layout and the stamped `beside_box`, `card_scale`, `badge_far`, `recap_line_color` after it, as literals. Run -> PASS on unmodified code.
- [ ] **Step 2:** Decide per key, by grep of its readers: `badge_far` and `recap_line_color` are pill-only. Give them a small `BadgeStyle(badge_far: bool = False, recap_line_color=None)` dataclass in `model.py` (the roadmap's second option) when `_draw_recap_dot` and `_recap_cards_stamp` are their only users; otherwise delete the key with its last reader. `finale_step._card_box` stays (its own pull-back geometry, scene based) unless it matches `CardSpot.footprint_box` exactly, in which case use it.
- [ ] **Step 3:** `python -m pytest -q tests/test_recap_pill_layout.py tests/test_finale.py tests/test_golden_frames.py tests/test_golden_planners.py` -> pass.
- [ ] **Step 4:** Commit `refactor: pill badges and the ending clip use the typed model`

**Rollback:** `git revert`.

### Task 10: Delete the dict path (roadmap 1.5)

**Files:** Modify `model.py` and every file Task 7's grep still lists.

- [ ] **Step 1:** Re-run Task 7's grep. For each remaining reader, convert it; for each writer, hold the typed object in the popup list instead of a dict. The list element type becomes `OverviewPlace` (a small class holding `place`, `spot`, `timing`, `leader`, `state`), replacing `Dict` in the signatures. `to_popup()` / `apply()` / `from_popup()` are deleted only when `Grep "from_popup|to_popup|\.apply\("` shows no caller outside `model.py` and `tests/test_overview_model.py`.
- [ ] **Step 2:** Update the tests that build dicts (`test_card_layout.py`, `test_recap_pill_layout.py`, and the key-reference test files listed under Verified facts) to build the typed objects. Update expected values only through the new constructors; **no golden changes**.
- [ ] **Step 3:** `python -m pytest -q tests` and `python -m ruff check .`; run `Grep` over `spatial_renderer/` for the key literals: expected 0 outside `model.py` (the "Done when" of the roadmap).
- [ ] **Step 4:** Update `.agents/CODEMAP.md` / `.agents/CLAUDE.md` (the "Overview cards" bullet names `stay_box`, `beside_box`, `popup["big"]`) to the typed names, tick roadmap boxes 1.1-1.5 and set the Phase 1 status in `docs/REFACTORING_PLAN.md`.
- [ ] **Step 5:** Commit `refactor: remove the overview popup dictionary`, then `docs: close refactoring Phase 1`

**Rollback:** Task 10 is the one commit that cannot be partly reverted by hand; `git revert` it as a whole, then Tasks 3-9 still stand with the coexistence layer back.

### Task 11: Phase boundary

- [ ] Full suite plus ruff once more, compare to the known-failure list, record test count and local time next to Phase 0's numbers in `docs/REFACTORING_PLAN.md`, and confirm `git diff main --stat -- src-tauri/src-python/tests/golden` is empty.
- [ ] Ask the user whether to run the CI Python job (push) and, separately, whether to do an optional GPU overview render on a copy in `Documents/Navivi/RenderTest` (never without asking).

## Top risks and detection

| Risk | Detection |
|---|---|
| Stale typed copy after a stamp on the shared dict | Task 3 staleness test; golden frames differ by pixels |
| `stay_box` truthiness or `big` handling changed | Task 2 truth-table test; `test_walk_card_pop.py`, `test_walk_cluster_zoom.py` |
| Default lost (`card_scale` 1.0, `pin_x` to `x`) | Task 1 `test_defaults`; Task 5 box literals |
| Extra keys dropped in round trip | Task 1 `test_round_trip_keeps_every_key` |
| Cards move by one pixel (rounding, tuple vs list) | `test_golden_frames.py` (3 styles); never update a golden: stop and ask |
| Unplanned merge conflict with `chore/pipeline-recap` or OVERVIEW_RULES Phases 2-3 | Task 0 gate and its `git diff --stat main...` check; re-run before each of Tasks 3-6 |
| Pill badge keys deleted while the ending clip still reads them | Task 9 pinning test; `test_finale.py`, `test_recap_pill_layout.py` |
| Timeline or script drift | `test_golden_planners.py` after every task |
