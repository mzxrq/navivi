# Navivi refactoring plan

Date: 2026-11-26. Status: **Phase 0 written (2026-12-04); golden frames not yet confirmed on CI.** Phase 1 done as
the dictionary-boundary version (2026-12-05, see its section); Phase 2 done 2026-12-06. Phase 3 partly done (checked
2026-12-11): the stage code moved out into `pydeckrecorder/leg_*.py` and `_record_leg` is 126 lines, but
`render_residential_leg_pydeck` is still 288, so the "done when" below is not met.

This is the roadmap. Each phase gets its own detailed task plan (`docs/superpowers/plans/`) just before it starts,
because the code will have moved by then.

## Goal

Make the code safer and cheaper to change, without changing what the app or the videos do.

**Not goals:** a rewrite, a new framework, OOP for its own sake, new features, visual changes.

## Where it stands (measured 2026-11-26)

| Area | Finding |
|---|---|
| Python `services/` | About 57,000 lines in 174 files; about 600 functions take a raw `dict` |
| Overview card | A dict with 45+ keys, mutated in place across renderer modules |
| Long functions | 10 over 100 lines. `_record_leg` 1,663, `render_residential_leg_pydeck` 483, `_play_leg_photo_card` 448, `_play_stopby_photo_pause` 395 |
| Renderers | `SpatialRenderer` is 9 mixins and `GraphicsEngine` 7, all sharing `self` |
| Largest Python files | `popups.py` 3,000, `pedestrian.py` 2,500, `outrocard.py` 2,000, `cards.py` 1,600, `vdoexporter.py` 1,600 |
| Config | `JobConfigManager` singleton, constructed in 31 places |
| Frontend | About 34,600 lines. `AppSettings.tsx` 1,411, `RenderOverlay.tsx` 1,401, `MapArea.tsx` 1,289, `WaypointEditor.tsx` 1,092, `fileSystem.ts` 902, `useWorkspace.tsx` 801 |
| Rust | About 3,700 lines. `lib.rs` 1,007 |
| Tests | About 1,600 Python tests; 79 frontend test files |

## Rules for every task

1. **Behavior does not change.** A bug found on the way gets its own fix commit, never mixed into a refactor.
2. One task, one commit; it builds and passes on its own.
3. Checks, as they apply: `python -m pytest -q tests` and `python -m ruff check .` (from `src-tauri/src-python`);
   `npx tsc --noEmit` and `npm test`; `cargo test` (from `src-tauri`).
4. Test first where behavior is not already covered: write a test that pins today's output, then move the code.
5. No render version bump: if a frame would change, the task is wrong.
6. Ask before any GPU step. Render only on copies in `Documents/Navivi/RenderTest`.
7. Public contracts stay fixed: `main.py` arguments and JSON output, Tauri command names, `job_config.json`,
   `timeline.json`, the database schema.
8. Don't refactor files another open branch is changing.

## Order

| Phase | What | Risk | Rough size |
|---|---|---|---|
| 0 | Safety net | Low | 1 session |
| 1 | Typed overview data | Medium | 2–3 sessions |
| 2 | Renderers: composition instead of mixins | Medium to high | 3–4 sessions |
| 3 | Leg recorder split | High (needs GPU to verify) | 3–4 sessions |
| 4 | Pipeline settings and config | Low to medium | 2 sessions |
| 5 | Frontend splits | Low to medium | 3–4 sessions |
| 6 | Rust split | Low | 1 session |

Sizes are guesses. Phases 5 and 6 are independent and can run at any time.

**Before Phase 0:** merge `chore/pipeline-recap`. Decide whether `docs/OVERVIEW_RULES.md` Phases 2 and 3 come
first: they edit the same renderer files as Phases 1 and 2 here. Recommended: finish them first.

## Phase 0: safety net

- [x] Golden frames: `tests/test_golden_frames.py` renders the last overview frame for walk, map and course from a
      small made-up project on a plain background (CPU only, no network), and compares it to a saved image.
- [x] Golden outputs for the pure planners: timeline JSON, overview script, narration cue plan.
- [x] Record the test run time, so a slowdown shows.
      2026-12-04, local serial: 1,962 tests, 23 min (one run; an earlier run without the 6 golden tests took 12 min,
      so machine load varies). CI Python job: 12.5 min before the golden tests. The golden tests add about 1 min (1,963 tests with the one added after review).
- [x] Add a CI step that runs ruff, pytest, tsc and `npm test` if one of them is missing from `ci.yml`.

Done when: a one-pixel layout change or a changed timeline field fails a test.

## Phase 1: typed overview data

New module `spatial_renderer/model.py`, dataclasses grouped by what the keys are for:

| Type | Replaces keys |
|---|---|
| `Place` | `data`, `index`, `order`, `label`, `x`, `y`, `pin_x`, `pin_y` |
| `CardSpot` | `stay_box`, `stay_scale`, `beside_box`, `card_scale`, `no_card`; owns the drawn and layout boxes |
| `PlaceTiming` | `expected_frame`, `cue_frame`, `cue_wait_frames`, `depart_frame`, `pop_frame`, `course_at`, `course_dist`, `leg_display_seconds`, `no_pause` |
| `LeaderStyle` | `leader_*`, `border_color`, `draw_leader_line` |
| `CardState` | `big`, `standing`, `leg_card`, `hud_corner`, `stopby_group`, `stopby_host` |

- [x] 1.1 Add the types with `from_popup(dict)` / `to_popup()` so old and new code can coexist. Module:
      `services/vdoprocessing/overview_model.py` (not `spatial_renderer/`: importing from the painter through the
      renderer package made a real import cycle). Also `CardStyle` (caption and pill fields) and `known()` /
      `scale_if_set()` for the dict's absent-key rules.
- [x] 1.2 Move card geometry into `CardSpot` (one place computes a card's box). `CardSpot.footprint_box` replaced
      the two `card_box` copies in `course.py`.
- [x] 1.3 Convert one consumer at a time: layout, then walk, then course, then transitions. All overview card keys
      are read and written through the types. The popup dict is still the carrier between functions and the
      painter's API.
- [x] 1.4 Pill badges: `CardStyle` (caption and pill fields) and `BadgeStyle` (`recap_line_color`, `pin_color`,
      `badge_far`).
- [ ] 1.5 Delete `to_popup()` when no caller is left. Not done: 217 converter call sites, 38 painter calls and
      13 test files still build popup dicts. Deleting the dict carrier is a separate, multi-session change.
- [ ] 1.6 Same method for waypoints: `Waypoint` dataclass read once from `job_config.json`.

Done when: renderer modules read no popup dictionary keys. **Met for the card keys, not for the base ones**: `data`,
`index`, `order`, `label`, `x`, `y` are still read directly (`Place` owns them; converting them is optional).
(`waypoints.py` landmark-label items have their own `pin_x`/`pin_y`; they are not card dicts.)
Checked 2026-12-05: 1,996 tests pass, ruff is clean, and every frame of 27 overview scenarios plus the finale matches
the code before the refactor (`.agents/scratch/framediff.py <src-python dir> <out.json>`).

Found and fixed 2026-12-05 (was there before): `course._SPOT_SCHEDULES` is keyed by `id(scene)` at module level, so
a second course render in one process could reuse the first one's spotlight schedule. It is now cleared when a course
render starts, with the renderer's two spot caches (`tests/test_course_spot_cache.py`).

## Phase 2: composition instead of mixins

Target shape: `SpatialRenderer` holds collaborators and delegates.

| New object | Takes over |
|---|---|
| `CardLayout` | `popups.py` placement, `card_spots.py`, the ring fallback, the pill lattice |
| `CardPainter` | `popup_box.py` drawing and leader lines |
| `PinPainter` | `pins.py` |
| `HudPainter` | top bar, notices, progress rail from `cards.py` |
| `WalkOverview` | `overview.py`, `overview_animation.py`, `overview_pacing.py` |
| `CourseOverview` | `course.py` |
| `Ending` | `transitions.py` |
| `LegMapRenderer` | `waypoints.py` |

- [x] 2.1 Extract the leaf objects first (pins, painters): they need little shared state.
- [x] 2.2 Extract `CardLayout`; split the pill lattice into its own file.
- [x] 2.3 Extract `Ending`, then `CourseOverview`, then `WalkOverview`.
- [x] 2.4 Do the same for `GraphicsEngine`, one mixin per commit.
- [x] 2.5 Replace `self.config` reads with a typed `OverviewSettings` passed in.

Done when: no `_...Mixin` class is left and no module is over about 800 lines.

Both met 2026-12-06: the six long files were split without moving any state (new objects reach it through their owner).
The longest renderer or graphics file is 777 lines.

## Phase 3: leg recorder

`_record_leg` (1,663 lines) mixes planning, browser control and frame writing.

- [ ] 3.1 Map its stages and shared variables; write the map into the detailed plan before moving code.
- [ ] 3.2 Extract pure planning (timing, pace, pop-up schedule) with tests; no browser needed.
- [ ] 3.3 A `LegState` dataclass replaces the closures' shared locals.
- [ ] 3.4 Extract photo-card and stop-by pause playback (also `stopby_pause.py`).
- [ ] 3.5 One browser session class owns Playwright and frame capture, shared with `overview_pydeck.py`.
- [ ] 3.6 With approval: render the same legs before and after and compare frames.

Done when: no function in `pydeckrecorder/` is over about 150 lines.

## Phase 4: pipeline and config

- [ ] 4.1 A typed `JobConfig` loaded once; `run_full_pipeline` passes it in `_Run`.
- [ ] 4.2 Remove `JobConfigManager()` calls from steps and CLI commands, one package at a time; then the singleton.
- [ ] 4.3 One result type per stage instead of loose dictionaries.
- [ ] 4.4 Split `overview_script.py`, `outrocard.py` and `vdoexporter.py` by responsibility.
- [ ] 4.5 Keep pipeline steps as functions.

## Phase 5: frontend

- [x] 5.1 `AppSettings.tsx`: one file per tab. (2026-12-05: `components/ui/settings/`; the HTML of all 17 tab views is unchanged.)
- [x] 5.2 `RenderOverlay.tsx`: render state into a hook; views into components. (2026-12-05: `hooks/useRenderSession.ts` (about 780 lines) and `components/ui/render/`; 15 captured states match apart from an empty `style` attribute.)
- [x] 5.3 `MapArea.tsx`: draw mode, camera and window events into hooks; keep the map camera uncontrolled. (2026-12-05: `hooks/useMapModes.ts`, `useMapCamera.ts`, `useMapThumbnail.ts`; MapArea is still about 1,040 lines, mostly click handlers and markup.)
- [x] 5.4 `WaypointEditor.tsx`: one component per section. (2026-12-05: `stopEditor/`; the editor's HTML is unchanged in 32 states.)
- [x] 5.5 `fileSystem.ts`: save/load, GPX, timeline manifest, route cache. (2026-12-05: `services/projectfs/`; save and load stay in `fileSystem.ts`, 637 lines.)
- [x] 5.6 `useWorkspace.tsx` stays the single state owner; move its logic into pure functions. (2026-12-05:
  `utils/workspaceModel.ts` with tests; the hook went from about 800 to 650 lines.)
- [x] 5.7 Typed wrappers for every `invoke` command and window event. (2026-12-05: `services/backend.ts`,
  `utils/appEvents.ts`; 566 unit and 2 end-to-end tests pass, type-check and build are clean.)

Verify visually with the `.agents/scratch/overlay-check` harness. Run `npm run extract && npm run compile` when
strings move.

## Phase 6: Rust

- [x] 6.1 Split `lib.rs` into `commands/` modules: python process, render, archive, files.
- [x] 6.2 `lib.rs` keeps only setup and command registration.

Done 2026-12-05 on `chore/refactor-phase2`: `commands/` holds `python`, `render`, `files`, `archive`, `system`; `lib.rs` is
143 lines (it also keeps the splash screen). `cargo test` 51 passed, clippy clean. The app was not started by hand.

## Stop conditions

Stop a task and ask if: a golden test needs its image updated; a public contract (rule 7) would change; or a task
grows past about 500 changed lines of logic.

## Decisions for you

1. Finish the overview rules Phases 2 and 3 first? (Recommended: yes.)
2. Include Phase 3? It has the biggest payoff in risk reduction for legs, and the highest cost to verify.
3. Which first after Phase 0: Python (1) or frontend (5)? (Recommended: Python, where this week's bugs were.)
