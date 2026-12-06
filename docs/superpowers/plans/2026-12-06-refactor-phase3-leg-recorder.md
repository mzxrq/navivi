# Refactoring Phase 3: the 3D leg recorder

**Goal:** no function in `services/vdoprocessing/pydeckrecorder/` is over about 150 lines, with no change to the videos.

**Spec:** `docs/REFACTORING_PLAN.md`, Phase 3.

## Global constraints

- Frames do not change; no leg render version bump.
- Move code verbatim; one task, one commit; no `Co-Authored-By` lines.
- Render only on copies in `Documents/Navivi/RenderTest`.

## 3.1 Map (measured 2026-12-06, line numbers in `pedestrian.py`)

`render_residential_leg_pydeck` (line 367, 525 lines, 55 parameters) prepares and calls
`_record_leg` (line 894, 1,766 lines, 55 parameters, 225 local names). `_play_stopby_photo_pause`
(`stopby_pause.py`, 377 lines, 20 parameters) is the third long function.

### Stages of `_record_leg`

| Lines | Stage |
|---|---|
| 894-1401 | Setup: frame sink, `_play_leg_photo_card` (449 lines), data for banner, followers, voice, windows |
| 1402-1434 | Browser and page |
| 1435-1547 | The overlay's HTML, installed by one script |
| 1555-1581 | Elevation profile card |
| 1583-1700 | HUD card, compass needle, themed panels |
| 1727-1940 | Opening: intro frames and opening photo cards |
| 1963-2275 | Per-frame helpers: camera ease, banner, followers, voice holds, `_draw_walker_frame` (103 lines) |
| 2297-2455 | The walk loop |
| 2474-2648 | Arrival and ending |

### What the helpers share

Only `_draw_walker_frame` rebinds an outer name (`crashed`). Names each helper reads from `_record_leg`:

| Helper | Lines | Shared names it reads |
|---|---|---|
| `_write_frame` | 3 | fps, frame_state, rings, sink |
| `_ring` | 5 | follow_pitch, frame_state, locked camera, output_size, rings |
| `_play_leg_photo_card` | 449 | _write_frame, end_card, fps, hold_end_card, html_dir, output_size, page, port, smooth_df |
| `_set_hud_card` | 31 | _set_elev, _show_themed, hud_card_cache, hud_card_png, hud_card_shown, page, remaining_km, themed, total_leg_km |
| `_show_themed` | 17 | elev, headings, output_size, page, remaining_km, themed, themed_now, windows |
| `_banner_to` | 12 | _show_themed, banner_items, banner_stop_items, banner_stretch, page, remaining_km, themed, themed_now |
| `_play_followers` | 32 | 23 names: camera, page, followers, landmarks, voice-hold and cut helpers |
| `_draw_walker_frame` | 103 | 29 names: HUD, banner, trail, walker, distances, `crashed` |

So the state falls into four groups: **the page and the clip** (page, port, html_dir, output_size, fps, sink,
frame_state, rings), **the camera** (locked lon/lat/zoom, pitch, bottom reserve), **the HUD** (themed, banner,
elevation, HUD card cache) and **the route** (smooth_df, distances, landmarks, followers).

## Tasks, in order

- [x] **3a. Safety net without a graphics card.** (`tests/leg_trace.py`, `tests/test_leg_recorder_trace.py`; four
      made-up legs run 79% of `_record_leg`, 89% of the photo card and 93% of the stop-by pause; the follow-up cards
      after an arrival are only 25% covered.) Original wording: A fake `page` that records every script and argument and returns
      fixed screenshots; run `_record_leg` on a small made-up leg and keep the call trace as a golden file. Every
      later task must leave the trace unchanged. Without this, only slow real renders can check the recorder.
- Progress 2026-12-06: the photo card is in `leg_photo_card.py` (part of 3.4) and its timing and placement are plain
  functions in `leg_card_plan.py` with tests (part of 3.2). `pedestrian.py` is about 2,200 lines.
- Progress 2026-12-06 (second pass): out of the recorder now: `leg_overlay.py`, `leg_opening.py` (with `leg_view.py`),
  `leg_arrival.py`, `leg_triggers.py` (tested), `leg_voice.py` (`VoiceClock`), `leg_walk_hud.py` (`LegHud`); the photo
  card's and stop-by pause's phases are separate functions. The trace has seven scenarios, made from the code before
  these moves, themed cards included. `_record_leg` went from 1,766 to about 590 lines.
  **Still long:** `_record_leg` (walk loop, `_draw_walker_frame` with its `nonlocal crashed`, follow-up cards),
  `play_opening` 181, `play_arrival` 157, `render_residential_leg_pydeck` 154 plus its docstring, `_grow_to_fullscreen` 152.
  Done since (commit 84f01945): `WalkState` (`leg_walk_state.py`) holds what the walk loop and `_draw_walker_frame`
  share (`banner_pass`, `ring_at`, `passed`, `crashed`, `last_png`); no `nonlocal` left in the walk.
  The follow-up cards are `Followers` (`leg_followers.py`); the trace has an eighth scenario for them,
  `cards_after_a_stopby`, recorded from the code before the move.
  The walk itself is `Walker` (`leg_walk.py`: frame drawing, loop, stop-by hop); the camera lives on `WalkState`.
  `_record_leg` is 145 lines (opening arithmetic in `leg_view.py`, the voice lead-in in `VoiceClock.begin_walk`),
  `pedestrian.py` about 970.
  `play_opening` (the carried card's beats) and `play_arrival` (arrived frame, destination photo) are split.
  `render_residential_leg_pydeck` and `_grow_to_fullscreen` are split too: **the goal is met**, no function in the
  package is over 150 lines outside its docstring.
  Still open from the list below: 3.5 (one browser session class) and 3.6 (real render comparison). 3.2: card
  timing, triggers, pace and the voice clock (`tests/test_leg_voice.py`) have tests. 3.5 is done
  (`pydeckrecorder/browser.py`, used by the recorder and both captures in `mapfetcher/pydeck_overview.py`). 3.6 passed
  (2026-12-06, all 14 legs of `tomoga`, two old renders against one new): 23 clips, same frame counts, same timing,
  piece and end-view files; picture differences are the size of old-against-old (late map tiles and labels). 3.3 was done as objects that own their
  state (`LegClip`, `LegHud`, `Walker`, `Followers`) rather than the four planned dataclasses.
- [ ] **3.2 Pure planning with tests:** photo-card timing and placement, the pace and voice-hold schedule, the
      pop-up schedule. No browser.
- [ ] **3.3 `LegState`:** the four groups above as dataclasses; helpers take them instead of closing over locals.
- [ ] **3.4 Playback out of the recorder:** the photo card (its own module, one function per beat) and the stop-by
      pause.
- [ ] **3.5 One browser session class** for Playwright and frame capture, shared with `overview_pydeck.py`.
- [ ] **3.6 Real render** of the same legs before and after, compared frame by frame. Real legs are not
      bit-identical from run to run (similarity 0.966-1.000 on one project), so compare against two old renders.
