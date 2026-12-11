# Intro Page Layout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An Intro tab in the page layout editor: slides with photo boxes, background and text banners, rendered as the slideshow intro.

**Architecture:** `job_config.layout.intro.slides` is read by a new validator and a new renderer; without it the current slideshow code runs untouched. The box graph (fit, shadow, outline, mask, overlay) is pulled out of `page_compose` and shared.

**Tech Stack:** React + TypeScript (react-rnd), Python (OpenCV, Pillow, Playwright), FFmpeg.

**Spec:** `docs/superpowers/specs/2026-12-11-intro-page-layout-design.md`

**Needs first:** `docs/superpowers/plans/2026-12-11-slideshow-intro-moves.md` (`intro_move`, `settings.intro_photo_moves`).

## Global Constraints

- No `layout.intro`: the intro is the same as today. It is written only after a change on the tab.
- `layout.intro = {slides: [{id, background?, title, darken, boxes, banners}]}`; box = `{id, x, y, w, h, z, shape?, paint?, photos: [{stop, n, move?}]}`; `n` counts from 1; `title` and `darken` default true.
- Move: the photo's `move`, else `intro_photo_moves[stop]`, else Dolly In. "Move the photos" off: all still.
- Banners: text items only; project theme, else `light`. No crop on boxes. Slideshow style only.
- A bad `layout.intro` skips the intro with a warning; it never fails the render, and is not checked in `validate_layout`.
- Crossfade `tuning.INTRO_CROSSFADE_SECONDS`; no narration: 3.5 s per photo, at most 26 s in total.
- `COMPOSE_VERSION` stays 3. A golden that would change: stop and ask.
- Worktree from `origin/main`. The spec is git-ignored: copy it in, or `git add -f` it.
- Edit with Edit/Write only. Commits carry no Co-Authored-By line. English strings plus ja translations.

## Review Focus

- A stop or photo number that no longer exists: skipped with a warning; an empty box is not drawn.
- A slide with no boxes: background and banners only, still renders.
- Narration very short for many slides: every slide still lasts at least two crossfades, or later slides are dropped with a warning.
- Saving a leg banner: `layout.intro` survives, and a project that never touched the tab gains none.
- A project with only `layout.intro` and no leg or stop sections: it is saved.

---

## Phase 1 (build step 2): one slide, one box

### Task 1: Pin and share the box graph

**Files:**
- Create: `src-tauri/src-python/services/vdoprocessing/section_graph.py`
- Modify: `src-tauri/src-python/services/vdoprocessing/videopipeline/page_compose.py` (`_compose_one` ~L140-190, `_fit` ~L80)
- Test: `src-tauri/src-python/tests/test_section_graph.py`

**Interfaces:**
- Produces: `add_section(graph: list, inputs: list, n: int, source: str, last: str, step: int, section: dict, frame: Tuple[int, int], fps: float, stills: Path) -> Tuple[str, int]` returning the new last label and next input index.

- [ ] **Step 1:** Write a test that captures the ffmpeg arguments of `_compose_one` (replace `_ffmpeg`) for a leg with one section holding shape, outline, shadow and tint, one held section and one banner; assert the full `inputs` and `-filter_complex` string as they are today.
- [ ] **Step 2:** Run it. Expected: PASS on the current code.
- [ ] **Step 3:** Move the per-section body into `add_section` and call it from `_compose_one`.
- [ ] **Step 4:** Run `python -m pytest tests/test_section_graph.py tests/test_paint.py -q` and the page tests (`-k "page or layout"`). Expected: PASS, strings unchanged.
- [ ] **Step 5:** Commit `refactor: share the page section graph`

### Task 2: Read and validate `layout.intro`

**Files:**
- Create: `src-tauri/src-python/services/intro_layout.py`
- Test: `src-tauri/src-python/tests/test_intro_layout.py`

**Interfaces:**
- Produces:
  - `intro_slides(config: dict) -> Optional[list]`: validated slides, or None when absent. Raises `ValueError` when present and bad.
  - `slide_photos(slide: dict, waypoints: list, used: set, auto_count: int = 3) -> Dict[str, List[Tuple[str, Optional[str]]]]`: box id to `(image path, move)`.

- [ ] **Step 1:** Tests: absent returns None; box outside the frame, bad shape, bad paint, non-list `photos`, unknown move each raise; `n=2` picks the second image; a missing stop or `n` is skipped; automatic boxes share the next `auto_count` unused first photos round-robin, at least one each; move order own, then stop setting, then None.
- [ ] **Step 2:** Run `python -m pytest tests/test_intro_layout.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement with `shapes.problem`, `paint.problem`, `paint.fill_problem` and the box limits of `page_layout._validate_sections`.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat: read the intro slides of a page layout`

### Task 3: Render a slide

**Files:**
- Create: `src-tauri/src-python/services/vdoprocessing/introslides.py`
- Modify: `services/vdoprocessing/introclip.py` (`_render_zoom_in` ~L115), `videopipeline/intro_step.py` (`render_intro_clip`, `intro_text_items`, `plan_intro_seconds`)
- Test: `src-tauri/src-python/tests/test_introslides.py`

**Interfaces:**
- Consumes: Tasks 1 and 2, `intro_move`.
- Produces:
  - `_render_zoom_in(..., size: Tuple[int, int] = (tuning.INTRO_WIDTH, tuning.INTRO_HEIGHT))`
  - `banner_pictures(banners: list, config: dict, folder: Path) -> list` of `{"path", "x", "y", "width", "height", "anim"}` in 1920x1080 px
  - `generate_slides_intro(video_dir: str, slides: list, config: dict, duration_sec: Optional[float], cuts: Optional[List[float]]) -> Optional[str]`

- [ ] **Step 1:** Tests: one automatic full-frame box with `auto_count` 3 and no voice lasts `3*3.5 - 2*0.8 = 8.9` s; a half-frame box leaves the other half the background color (probe a pixel); `darken` false keeps a white photo white; a text banner appears inside its box; a box with no usable photo is not drawn; a bad `layout.intro` makes `render_intro_clip` return None and warn.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. Render each box's photos at the box's pixel size with `_render_zoom_in`, join them with `_crossfade_chain`, lay boxes over the background with `add_section`, overlay banners with `banner_anim`, finish with `_finish_intro` (fades and badge). Banners: turn fractions into HUD entries (`custom1`..., anchor top-left, on the 600-high artboard), then `layout.merge` + `cards.custom_card` + `render.render_cards`, as `layout_preview._banners` does. Theme: `model.resolve_theme(hud.theme) or "light"`. `intro_step` takes this path only for slideshow style with slides; `intro_text_items` returns no heading when the slide's `title` is false.
- [ ] **Step 4:** Run the new test and `tests/test_introclip.py tests/test_overview_voice_over_intro.py`. Expected: PASS.
- [ ] **Step 5:** Commit `feat: render the intro from page layout slides`

### Task 4: Model and saving

**Files:**
- Create: `src/features/page/introModel.ts`
- Modify: `src/features/page/pageModel.ts` (`PageId`, `PAGES`, `Page`, `SHOWS_ON`, `ON_OF_PAGE`, `layoutFromPages`, `pageSections`), `src/services/fileSystem.ts:330`
- Test: `tests/features/page/introModel.test.ts`

**Interfaces:**
- Produces: `IntroPhoto {stop; n; move?}`, `IntroBox extends Box {id; z; shape?; paint?; photos}`, `IntroSlide {id; background?: Fill; title; darken; boxes; banners: Banner[]}`; `DEFAULT_SLIDE` (one full-frame box, `photos: []`); `slidesFromLayout(layout): IntroSlide[] | undefined`; `Page.intro?: IntroSlide[]`; `layoutFromPages(sections, background, intro?)`.

- [ ] **Step 1:** Tests: no `layout.intro` gives `undefined`; slides round-trip through `slidesFromLayout` and `layoutFromPages`; intro alone gives a layout with `intro` and no `pages`; a bad shape is dropped as `pageSections` does; `layoutFromPages` without `intro` has no `intro` key; the saved job config keeps `layout` when only `intro` exists.
- [ ] **Step 2:** Run `npm test -- introModel`. Expected: FAIL.
- [ ] **Step 3:** Implement. Intro banners live in the slide, never in `hud`; `SHOWS_ON.intro` is `[]`, so "Every clip" banners stay off the intro.
- [ ] **Step 4:** Run `npm test && npx tsc --noEmit`. Expected: pass.
- [ ] **Step 5:** Commit `feat: save intro slides with the page layout`

### Task 5: Intro tab and preview

**Files:**
- Create: `src/features/page/IntroInspector.tsx`
- Modify: `src/features/page/PageLayoutEditor.tsx`, `PagePreview.tsx`, `src/features/map/components/OverviewPanel.tsx`, `src-tauri/src-python/services/layout_preview.py`, `.agents/CODEMAP.md`
- Test: `tests/components/pageLayoutIntro.test.tsx`, `src-tauri/src-python/tests/test_intro_layout.py`

**Interfaces:**
- Consumes: Task 4's types; `layout_preview` payload `{"page": "intro", "slide": int}`.

- [ ] **Step 1:** Tests: opening the tab and saving writes no `layout.intro`; adding a banner there writes it, and one Undo removes it; `preview({"page": "intro", "slide": 0, ...})` returns an image for a project with no photos.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. The tab shows `state.intro ?? [DEFAULT_SLIDE]` and writes `intro` on the first change, in the same `useHistory<Page>`. Reuse `box()`, `LayersList`, `PositionFields`, `ShapeControls`, `PaintControls`, `FillControls`, `BannerItemsEditor` (text items only). `IntroInspector`: the box's photo rows (add from stops, remove, reorder, move), "Show title", "Darken photos", "Reset intro". A note "Applies to the Slideshow style" otherwise. While slides exist the Intro panel's move list is replaced by a link to Page layout. Preview shows one frame via the new renderer, at 960x540.
- [ ] **Step 4:** Run `npm test && npx tsc --noEmit && npm run extract && npm run compile` and `python -m pytest -q`. Expected: pass.
- [ ] **Step 5:** Check by hand: design one slide, render, compare with the preview.
- [ ] **Step 6:** Commit `feat: Intro tab in the page layout editor`

---

## Phase 2 (build step 3): several boxes

### Task 6: Add and arrange photo boxes

**Files:** Modify `PageLayoutEditor.tsx`, `introModel.ts`, `introslides.py`; tests as above.

- [ ] **Step 1:** Tests: a second box gets a new id and `z`; Bring forward / Send back reorder boxes; two automatic boxes get different photos; two boxes with 1 and 3 photos last the longest one's time (`3*3.5 - 2*0.8`) and the single photo holds it.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement: "Photo box" Add row; slide length from the longest box; each box divides the slide's time among its own photos.
- [ ] **Step 4:** Run all tests. Expected: pass.
- [ ] **Step 5:** Commit `feat: several photo boxes on an intro slide`

---

## Phase 3 (build step 4): several slides

### Task 7: Slide strip and timing

**Files:** Create `src/features/page/SlideStrip.tsx`; modify `PageLayoutEditor.tsx`, `introModel.ts`, `intro_layout.py`, `introslides.py`, `intro_step.py`.

**Interfaces:**
- Produces: `slide_seconds(counts: List[int], duration_sec: Optional[float], cuts: Optional[List[float]]) -> List[float]` (`counts` = photos in each slide's longest box).

- [ ] **Step 1:** Tests: with `duration_sec=12` and 3 slides, equal lengths whose crossfaded total is 12; `cuts=[3.0, 9.0]` changes slides at 3 and 9 s; fewer cuts share the rest (same rule as `introclip.styled_scenes`); no voice and `counts=[3, 1]` gives `[8.9, 3.5]`; a total over 26 is scaled down; too many slides for a short voice drops the last ones with a warning. Add, copy, remove and reorder slides keep ids unique; removing the last slide returns to automatic. `intro_text_items` gives one heading per slide with `title` true, still timed by `{open}`/`{close}`. `{photo:X}` cues with slides log that they are ignored.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. Take `{scene2}` times from `intro_step.scene_cuts`; join slides with `_crossfade_chain`.
- [ ] **Step 4:** Run `npm test`, `npx tsc --noEmit`, `npm run extract && npm run compile`, `python -m pytest -q`. Expected: pass.
- [ ] **Step 5:** Check by hand: three slides with `{scene2}` in the opening narration.
- [ ] **Step 6:** Update `.agents/CODEMAP.md`; commit `feat: several slides in the intro layout`
