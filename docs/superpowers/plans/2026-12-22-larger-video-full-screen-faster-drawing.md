# Larger Video, Full Screen, Faster Drawing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The video area can be enlarged and shown full screen without exporting, and walks and overviews are drawn faster with the same pictures.

**Architecture:** The editor gets a remembered timeline height and one full screen state; the same `Preview` element grows, so nothing reloads. In Python, info box pictures are kept on disk by content, and a photo card on the overview is painted again only when it or the map under it changed.

**Tech Stack:** React 19 + TS, Vitest, Lingui, Tauri v2; Python 3.14, Pillow, OpenCV, Playwright, pytest.

**Spec:** `docs/superpowers/specs/2026-12-22-live-timeline-design.md`, sections "Making it faster" and "Larger video and full screen". This is pull request 1 of 4, on branch `feature/live-timeline`.

## Global Constraints

- Pictures stay identical, byte for byte. No golden file is rewritten and no project renders anything again.
- A cache problem (full disk, broken file) never fails a render: the card is drawn as today.
- Resizing and full screen never reload or restart the video, voice or music.
- Approved words: Full screen 全画面表示 · Exit full screen 全画面表示を終了 · Larger video 動画を大きく表示 · Normal size 元の大きさに戻す · Drag to resize the video ドラッグして動画の大きさを変更
- The full screen button is always visible under the video, with its words. Larger is icon only, with a `Tip`. Icons come from `components/ui/icons.tsx`.
- Lean comments; notes go in `.agents/pymap/` and `.agents/CODEMAP.md`. No attribution lines in commits. `Cargo.toml` stays uncommitted.
- Test renders use the throwaway project copy, with `NAVIVI_TIMINGS_FILE` and `NAVIVI_CACHE_DIR` pointed elsewhere.

## Review Focus

1. Full screen is on and the user leaves the editor, or opens Export: the window must return to normal (Task 2).
2. Delete, S or an arrow key pressed in full screen must not change the video the user cannot see being edited (Task 2).
3. A remembered size from a big monitor opened on a 1000 x 600 window: video and timeline both stay usable (Task 1).
4. The map under a photo card moves or the route line passes behind it: the card is painted again (Task 4).
5. Two renders write the same info box picture at once, or a kept file is cut short: no crash, right picture (Task 3).

---

### Task 1: Resize the video area

**Files:** Create `src/features/editor/videoSize.ts` · Modify `EditorView.tsx` (layout at the end of the component), `Preview.tsx` (button row) · Test `tests/features/editor/videoSize.test.ts`

**Interfaces:** Produces
- `LARGE_TIMELINE = 200`, `MIN_TIMELINE = 140`, `MIN_VIDEO = 160` (px)
- `fitTimeline(wanted: number | null, natural: number, room: number): number`: `null` = automatic, which is `natural` as today; otherwise clamped to `MIN_TIMELINE … room - MIN_VIDEO`. `room` = the height shared by video and timeline.
- `loadTimelineSize(): number | null`, `saveTimelineSize(v: number | null): void` (localStorage key `navivi_timeline_height`; anything unreadable = `null`)
- `Preview` props `large: boolean`, `onToggleLarge: () => void`

- [ ] **Step 1: Failing tests.** `automatic keeps today's height`: `fitTimeline(null, 344, 900) === 344`. `a wanted height is kept`: `fitTimeline(260, 344, 900) === 260`. `the video keeps 160 px`: `fitTimeline(700, 344, 500) === 340`. `the timeline keeps 140 px`: `fitTimeline(20, 344, 900) === 140`, and `fitTimeline(300, 344, 200) === 140`. `a broken saved value is automatic`: store `"abc"`, then `loadTimelineSize() === null`; save 260, load 260; save null, load null.
- [ ] **Step 2:** `npx vitest run tests/features/editor/videoSize.test.ts`: fails, module missing.
- [ ] **Step 3:** Write `videoSize.ts`. In `EditorView`, the timeline's `style.height` becomes `fitTimeline(size, timelineHeight(view), room)`; `room` comes from a `ResizeObserver` on the element that holds both.
- [ ] **Step 4: The bar.** On the timeline's top border: 6 px high, `cursor-row-resize`, `role="separator"`, `aria-orientation="horizontal"`, label "Drag to resize the video". Pointer capture while dragging; the size is saved on release. Up and Down arrows move it 20 px when it has focus. Double-click = automatic.
- [ ] **Step 5: Larger.** Icon button in the row under the video (`Maximize2`, `Minimize2`). When the size is automatic it sets `LARGE_TIMELINE` and closes the media panel; otherwise it goes back to automatic and reopens the panel if this button closed it. Label: "Larger video" or "Normal size".
- [ ] **Step 6:** Same test, then `npx tsc --noEmit`: clean. Commit `feat: the video area in the editor can be resized`.

### Task 2: Full screen

**Files:** Create `src/features/editor/fullScreen.ts` · Modify `Preview.tsx`, `EditorView.tsx` (keys, `onSelect`), `src-tauri/capabilities/default.json` (`core:window:allow-set-fullscreen`) · Test `tests/features/editor/fullScreen.test.tsx`

**Interfaces:**
- Consumes: Task 1's `large`, `onToggleLarge`.
- Produces: `fullScreen.enter(): Promise<void>`, `fullScreen.exit(): Promise<void>`, `fullScreen.on: boolean`, `useFullScreen(): boolean`; `keyAllowedInFullScreen(key: string): boolean` (Space, ArrowLeft, ArrowRight, m, f, Escape).

- [ ] **Step 1: Failing tests** (mock `getCurrentWindow().setFullscreen`): `enter fills the screen and exit returns`: called with `true`, then `false`, and `useFullScreen()` follows. `still fills the window when the system refuses`: a rejected call leaves `on === true`. `the video element is the same one`: render `Preview`, keep the `<video>` node, enter, exit; `toBe` the same node. `Escape leaves`. `leaving the editor leaves full screen`: unmount calls `setFullscreen(false)`. `editing keys do nothing`: `keyAllowedInFullScreen("Delete")`, `("s")`, `("Backspace")` are false; the six above are true.
- [ ] **Step 2:** `npx vitest run tests/features/editor/fullScreen.test.tsx`: fails, module missing.
- [ ] **Step 3:** Write the store in the style of `player.ts`. In `Preview` only classes change: the root becomes `fixed inset-0 bg-black`, above the title bar and below the context menu. No element moves in the tree.
- [ ] **Step 4: Controls.** Under the video, at the right: a button with the words "Full screen". In full screen the button row lies over the bottom of the picture with "Exit full screen", and hides with the mouse pointer after 3 s without movement; movement or keyboard focus shows it again.
- [ ] **Step 5: Keys and menu.** `F` toggles, Esc leaves. In full screen the editor's key handler returns early for anything `keyAllowedInFullScreen` refuses. Entering clears a selected overlay, so arrows move the time; overlays cannot be picked or dragged there. Right-click on the video: "Full screen" (F) or "Exit full screen", and "Larger video" or "Normal size".
- [ ] **Step 6:** Tests and `tsc` clean. Commit `feat: watch the video full screen without exporting`.

### Task 3: Keep the info boxes' pictures

**Files:** Modify `services/hudtheme/render.py` (`render_cards`), `services/projectfiles.py` (`hud_cache_dir() -> Path` = shared cache + `hud`) · Notes `.agents/pymap/services/hudtheme/render.md` · Test `tests/test_hud_card_cache.py`

**Interfaces:** `render_cards(cards, scale)` keeps its signature and results. Produces `_card_key(card: Card, scale: float, page: str) -> str`: SHA-256 over the card's html and look class, the scale, everything else the page is made of (`_page_html()`, whether `LOOK_CSS` is on, `_FIT_JS`), the fonts the page really uses (path, size, modified time) and the installed Playwright version.

- [ ] **Step 1: Failing tests.** Count browser launches by monkeypatching the new `_draw(cards, scale) -> list[Image]` (today's body moved out of `render_cards`). `test_second_call_draws_nothing`: same cards twice, `_draw` called once, `tobytes()` equal. `test_only_new_cards_are_drawn_and_order_is_kept`: draw a, then `[b, a, c]`; `_draw` gets `[b, c]`, results in the order b, a, c. `test_scale_look_and_font_are_part_of_the_key`: each changed alone draws again. `test_a_broken_file_is_drawn_again`: truncate the kept PNG. `test_an_unwritable_cache_still_draws`: `write_atomic` raises `OSError`. `test_old_pictures_are_removed`: a file unused for 31 days goes, one used yesterday stays.
- [ ] **Step 2:** `python -m pytest -o addopts="" tests/test_hud_card_cache.py -q`: fails.
- [ ] **Step 3:** Implement. Reading a picture refreshes its modified time; removal of unused ones runs once per process, before the first draw. Fonts are chosen from the whole list of cards before any is left out, because the page uses the first font it finds.
- [ ] **Step 4:** Same tests plus `tests/test_hudtheme.py tests/test_hud_styles_layout.py tests/test_banner_decor.py tests/test_themed_leg.py tests/test_leg_cards.py tests/test_redraw_cards.py tests/test_card_clip.py`: pass. Commit `perf: the info boxes' pictures are kept between renders`.

### Task 4: Paint a photo card again only when something changed

**Files:** Modify `services/mapfetcher/graphicengine/popup_box.py` (`_draw_popup`, `_draw_photo_card`) · Notes `.agents/pymap/services/mapfetcher/graphicengine/popup_box.md` · Test `tests/test_popup_box_kept.py`

**Interfaces:** `render_popup_box` keeps its signature and results. A kept card = (what it was painted from, the patch of map under it, the finished patch), at most 64, oldest dropped, on the painter object. Painted from: photo path, box, beside or corner, scale, frame height, label, `show_label`, `image_display`, every `CardStyle` field, `LeaderStyle.border_color`.

- [ ] **Step 1: Failing tests** (synthetic frame and photo, as in `test_popup_box_pin.py`; count calls of `_card_body_canvas`). `test_the_same_card_on_the_same_map_is_painted_once`: 5 frames, 1 call, every frame equal to a fresh painter's. `test_a_changed_map_under_it_paints_again`: change one pixel inside the patch; 2 calls and equal to a fresh painter's. `test_a_change_elsewhere_does_not`: change a pixel outside; 1 call, and that pixel is still in the result. `test_every_input_paints_again` (parametrized over each field above): equal to a fresh painter's. `test_fading_stays_right`: alpha 0.3, 0.6, 1.0 equal a fresh painter's. `test_a_sliding_photo_is_never_kept`: data with `leg_card_bgr`. `test_keeps_at_most_64`.
- [ ] **Step 2:** `python -m pytest -o addopts="" tests/test_popup_box_kept.py -q`: the counting tests fail.
- [ ] **Step 3:** Implement in `_draw_popup`, around `_draw_photo_card`. Compare the map patch with `np.array_equal`. Pill badges stay as they are.
- [ ] **Step 4:** Same tests plus `tests/test_popup_box_edges.py tests/test_popup_box_pin.py tests/test_walk_card_pop.py tests/test_course_card_box_pin.py tests/test_wide_name_card.py tests/test_golden_frames.py`: only the failures already known on this PC (`test_pill_badge_geometry…`, three in `test_golden_frames`), with the same messages as before the change. Commit `perf: the overview paints a photo card again only when it changes`.

### Task 5: Measure, translate, check everything

**Files:** `src/locales/{en,ja}/messages.po`, `.agents/CODEMAP.md`, `services/render_estimate.py` (`REFERENCE_RATES["overview"]`, only if the measured time moved)

- [ ] **Step 1: The same picture.** On the throwaway copy, make the overview with the old and the new code and compare every decoded frame: no difference. If there is one, stop and find it; do not accept it.
- [ ] **Step 2: Speed**, about a minute per measurement, one at a time, nothing else running. Overview: frames painted per second, before and after; target at least a third less time. Below that, copy the frame once in `_composite_baked_popups` instead of once per card, and measure again. Walk: time of `prepare_themed` for the same walk twice; target under 3 s the second time (20 s today). Report the real numbers either way.
- [ ] **Step 3: Words.** `npm run extract`, the five Japanese words exactly as approved, `npm run compile`; no empty translations.
- [ ] **Step 4: Look at it.** Headless screenshots of the Shirahama sample at 1440 x 900 and 1000 x 600: normal, large, dragged, full screen with and without its buttons, light and dark, English and Japanese.
- [ ] **Step 5: Everything.** Python suite in five groups at once, `npm test`, `npx tsc --noEmit`, `cargo check`. Expected: only the five failures known on this PC.
- [ ] **Step 6:** CODEMAP and pymap notes. Commit `docs: notes for the resizable video and kept pictures`.
- [ ] **Step 7:** One final review (Sonnet), fixes, then ask the user before pushing and opening the pull request.

**For the user to try, because it cannot be checked without taking over the screen:** full screen from a normal and from a maximized window, on one and on two monitors, and Esc returning to the size before.
