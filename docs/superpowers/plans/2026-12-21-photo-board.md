# Photo board (2c-1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The scrapbook outro becomes the Photo board: a clip whose pieces are layers with editable animations, rendered by seeking a GSAP timeline and previewed live in the editor.

**Architecture:** Python keeps drawing every piece as a picture with today's scrapbook code; a spec (pictures + positions + layer settings) feeds one shared script, `board.js`, that builds a GSAP timeline. Python's renderer seeks it per frame in headless Chromium (CPU); the editor runs the same script over the same spec.

**Tech Stack:** Python 3.14, Playwright (Chromium, CPU), PIL, FFmpeg; React 19 + TS, Vitest; GSAP (new, pinned).

**Spec:** `docs/superpowers/specs/2026-12-21-photo-board-design.md` (canvas board 19, note q20)

## Global Constraints

- Look unchanged: pictures come from `outrocard` (`_scrapbook_base`, `_polaroid`, `_stamp`, `_footsteps`, `_logo_plate`); no new drawing.
- With no `settings.photo_board`, timing equals today's (`_SCRAPBOOK_START_SECONDS` 0.3, `_SCRAPBOOK_POP_SECONDS` 0.35, `OUTRO_SCRAPBOOK_WALK_SECONDS` 0.55, `_SCRAPBOOK_STAMP_SECONDS` 0.25, `OUTRO_SCRAPBOOK_HOLD_SECONDS` 2.0) and Powered by is `center`.
- Presets exactly: `fade`, `slide_up`, `pop`, `drop`, `draw_on`, `stamp`. Layer ids exactly: `photos`, `trails`, `stamp`, `powered_by`.
- Seconds clamps: start 0–60, duration 0.1–10, gap 0–10.
- Chromium on the CPU only (`--disable-gpu`; the GPU crashes this machine), as `services/hudtheme/render.py`.
- GSAP needs the user's yes before Task 2; one version, pinned in `package.json` and in the vendored file's name.
- UI words wait for the user's OK on the Japanese (Task 5 gate). Icons via `components/ui/icons.tsx`. Lean comments; notes in `.agents/CODEMAP.md` / `.agents/pymap/`.
- Golden files: never rewrite without showing the user the diff.

## Review Focus

1. A stop with no photo: no polaroid and no trail into it; the board still plays (test in Task 3).
2. One photo only: no trails, the stamp still lands (Task 3).
3. More stops than `tuning.OUTRO_MAX_CARDS`: capped exactly as today (Task 3).
4. Settings with a bad preset or out-of-range seconds: fall back or clamp, never crash a render (Task 1).
5. The board placed mid-video (scene list puts the outro after the overview): Footer shows no closing doors; Center keeps today's end card (Task 4).

---

### Task 1: Board settings

**Files:**
- Create: `src-tauri/src-python/services/photoboard/__init__.py`, `src-tauri/src-python/services/photoboard/model.py`
- Create: `src/features/editor/photoBoard.ts`
- Create: `tests/fixtures/photo_board.json` (cases: `{"settings": {...}, "expected": {...}}`, read by both suites)
- Test: `src-tauri/src-python/tests/test_photoboard_model.py`, `tests/features/editor/photoBoard.test.ts`

**Interfaces:**
- Produces (Python): `PRESETS`, `LAYER_IDS`, `class Layer(NamedTuple): animation_in: str; animation_out: str; start: float | None; duration: float; gap: float | None; hidden: bool; place: str | None`, `read_board(settings: dict) -> dict[str, Layer]`, `board_key(settings: dict) -> str` (stable hash of `read_board`).
- Produces (TS): `type BoardLayer`, `readBoard(settings: ProjectSettings): Record<LayerId, BoardLayer>`, `FACTORY_BOARD` (powered_by `footer`), `LEGACY_BOARD` (powered_by `center`).
- Stored as `settings.photo_board = { layers: { <id>: { in, out, start, duration, gap?, hidden?, place? } } }`; `start: null` means "right after the layer before". Add `photo_board?` to `ProjectSettings` in `src/types/index.ts`.

Defaults (`LEGACY` / no settings): photos `pop`/`fade`, start 0.3, duration 0.35, gap 0.9; trails `draw_on`/`fade`, start 0.65, duration 0.55, gap 0.9; stamp `stamp`/`fade`, start null, duration 0.25; powered_by `fade`/`fade`, start 0.3, duration 0.6, place `center`.

- [ ] **Step 1: Write the fixture and both failing tests**: cases for no settings (= legacy), a partial layer merged over defaults, bad preset → default, start 99 → 60, duration 0 → 0.1, place `"left"` → default. Python and TS assert the same `expected`.
- [ ] **Step 2: Run** `python -m pytest tests/test_photoboard_model.py -q` and `npx vitest run tests/features/editor/photoBoard.test.ts`: FAIL (missing modules).
- [ ] **Step 3: Implement** `model.py` and `photoBoard.ts` to the interfaces above.
- [ ] **Step 4: Run both again**: PASS.
- [ ] **Step 5: Commit** `feat: photo board layer settings`

### Task 2: GSAP and the shared timeline (`board.js`)

Gate: the user said yes to `gsap`.

**Files:**
- Modify: `package.json` (`gsap`, exact version), `package-lock.json`
- Create: `src-tauri/src-python/assets/photoboard/board.js` (plain script, no imports; sets `globalThis.NaviviBoard`)
- Create: `src-tauri/src-python/assets/photoboard/gsap-<version>.min.js` (copied from `node_modules/gsap/dist/gsap.min.js`) and `GSAP-LICENSE.txt`
- Test: `tests/features/editor/board.test.ts` (jsdom; loads `board.js?raw` and evaluates it with `gsap`)

**Interfaces:**
- Consumes: Task 1's layer shape (`readBoard` output).
- Produces: `NaviviBoard.build(root: HTMLElement, spec: BoardSpec, gsap): { timeline, duration: number, busy(t: number): boolean }`.
- `BoardSpec = { size: [w, h], background: string /* data URI */, pieces: { photos: Sprite[], trails: Sprite[][] /* one list per walk */, stamp: Sprite[], powered_by: { footer: Sprite[], center: Sprite[] } }, layers: <readBoard output> }`, `Sprite = { src, x, y, w, h, angle }` (px of `size`, centre x/y).
- Preset meaning (in; out is the reverse): fade = opacity 0→1; slide_up = y +40 px→0 with fade; pop = scale 0→1 (back ease); drop = y −40 px, rotate −8°→piece angle, scale 1.08→1; draw_on = a walk's sprites appear one by one across `duration`; stamp = scale 1.7→1, opacity 0→1.
- `photos[i]` starts at `start + i * gap`; `trails[i]` at trails `start + i * gap`; `start: null` = the end of the previous layer's last item; the clip lasts until the last item in + 2.0 s hold; Animation out runs over the last 0.4 s for every layer. `busy(t)` is true while any tween is running at `t`.

- [ ] **Step 1: Write the failing test**: a spec of 3 photos and 2 walks with legacy layers: `duration` equals today's formula; at t=0.29 photo 0 is hidden, at 0.66 shown; `busy(0.5)` true, `busy(duration - 1.0)` false; with photos hidden, no photo element is visible at any t; `place: "footer"` shows only footer sprites.
- [ ] **Step 2: Run** `npx vitest run tests/features/editor/board.test.ts`: FAIL.
- [ ] **Step 3: Implement `board.js`** to the interface (absolutely positioned `<img>`s inside `root`, sized to `size`).
- [ ] **Step 4: Run**: PASS. Add a Vitest check that the vendored file name's version equals `package.json`'s `gsap` version.
- [ ] **Step 5: Commit** `feat: photo board timeline shared by the render and the editor`

### Task 3: The spec from today's scrapbook pieces

**Files:**
- Modify: `src-tauri/src-python/services/vdoprocessing/outrocard.py`: split `_write_scrapbook_clip` so the pieces come from one function, behaviour unchanged.
- Create: `src-tauri/src-python/services/photoboard/spec.py`
- Modify: `src-tauri/src-python/services/cli/` (new mode `photo-board-spec`, registered like the other modes; prints the spec JSON)
- Test: `src-tauri/src-python/tests/test_photoboard_spec.py`

**Interfaces:**
- Produces: `outrocard.scrapbook_pieces(title, waypoints, brief, size, colors, heading) -> ScrapbookPieces(base: Image, cards: list[(Image, cx, cy, angle)], walks: list[list[(Image, x, y)]], stamp: (Image, cx, cy), logo_plate: Image | None)`; `_write_scrapbook_clip` uses it.
- Produces: `spec.board_spec(config_path: Path, size=(1920, 1080)) -> dict` (the `BoardSpec` of Task 2; PNG data URIs; footer sprite = `_logo_plate` scaled to 48 px high, bottom-centre 24 px up, with "Powered by" drawn by the existing logo text code if any, else the plate alone).

- [ ] **Step 1: Write failing tests**: on a tmp project with 3 photo stops (fixtures as in `tests/test_outro*.py`): 3 photos, 2 walks, 1 stamp; a stop without a photo → 2 photos, 1 walk; 1 photo → 0 walks and a stamp; `OUTRO_MAX_CARDS + 2` stops → `OUTRO_MAX_CARDS` photos; `layers` equals `read_board(settings)`.
- [ ] **Step 2: Run** `python -m pytest tests/test_photoboard_spec.py -q`: FAIL.
- [ ] **Step 3: Implement** the split and `board_spec`; run the existing outro tests to confirm the split changed nothing: `python -m pytest tests -q -k outro`.
- [ ] **Step 4: Run** the new tests: PASS.
- [ ] **Step 5: Commit** `feat: photo board spec from the scrapbook pieces`

### Task 4: Render the board and use it for the scrapbook outro

**Files:**
- Create: `src-tauri/src-python/services/photoboard/render.py`
- Modify: `src-tauri/src-python/services/vdoprocessing/videopipeline/outro_step.py` (the `scrapbook` branch renders the board; its checkpoint key includes `board_key(settings)`)
- Test: `src-tauri/src-python/tests/test_photoboard_render.py` (marked like the other Chromium/ffmpeg tests)

**Interfaces:**
- Consumes: `board_spec` (Task 3), `board.js` + vendored GSAP (Task 2), `read_board`/`board_key` (Task 1).
- Produces: `render.write_photo_board(spec: dict, output_path: Path, fps: int) -> bool`. One page; per frame `t = i / fps`: seek and screenshot when `busy(t)` or the first frame, else repeat the last picture; frames go to the same ffmpeg writer `_write_scrapbook_clip` uses. `place == "center"`: append today's logo end card (`outrocard._logo_tail`) as now; `footer`: no tail.

- [ ] **Step 1: Write failing tests**: frame count == round(duration × fps) (+ tail frames for center); the same spec rendered twice gives identical hashes for frames 0, middle, last; with legacy settings the clip length equals today's scrapbook clip within 1 frame; changing `photos.duration` changes `board_key`.
- [ ] **Step 2: Run** `python -m pytest tests/test_photoboard_render.py -q`: FAIL.
- [ ] **Step 3: Implement** `write_photo_board` and the `outro_step` switch.
- [ ] **Step 4: Run** the new tests, then `python -m pytest -q`: PASS apart from the 5 known failures. If `tests/golden/timeline_outro_first.json` changes, stop and show the user the diff.
- [ ] **Step 5: Real check**: render the Shirahama test copy's outro; compare 4 frames with the 2026-12-21 frames in the job tmp `end/` folder (same look, same timing).
- [ ] **Step 6: Commit** `feat: the scrapbook outro renders as a photo board`

### Task 5: Photo board panel and live preview

Gate: the user approved the Japanese for Layers, Photo board, Photos, Footprint trails, Totals stamp, Powered by, Animation in, Animation out, Starts, Duration, One after another, Place, Footer, Center, Hide, Reset, After the previous layer, Fade, Slide up, Pop, Drop, Draw on, Stamp.

**Files:**
- Create: `src/features/editor/PhotoBoardPanel.tsx`, `src/features/editor/PhotoBoardPreview.tsx`
- Modify: the editor's side panel that shows the selected segment (open the panel for `kind: "outro"` when the outro style is scrapbook); `src/components/ui/newProjectSettings.ts` (new projects get `photo_board` with `powered_by.place: "footer"`); `src/locales/*`
- Test: `tests/features/editor/PhotoBoardPanel.test.tsx`

**Interfaces:**
- Consumes: `readBoard`, `FACTORY_BOARD` (Task 1); `board.js?raw` + `gsap` (Task 2); sidecar mode `photo-board-spec` (Task 3) via `callSidecar`.
- Panel: layer list (Title opens the text item); for the selected layer Animation in / out (presets), Starts (seconds or "After the previous layer"), Duration, One after another (photos and trails only), Place (powered_by only), Hide, Reset; writes `settings.photo_board` with `updateSettings` + `setIsDirty(true)`.
- Preview: builds the board once per spec and seeks `timeline` to the editor's playhead time inside the clip; it rebuilds when the layers change (no sidecar call for a setting change).

- [ ] **Step 1: Write failing tests**: picking Drop for Photos saves `{photos: {in: "drop"}}` merged; Starts 99 saves 60; Reset removes the layer's entry; Place shows only for Powered by; a new project's settings have `place: "footer"`.
- [ ] **Step 2: Run** `npx vitest run tests/features/editor/PhotoBoardPanel.test.tsx`: FAIL.
- [ ] **Step 3: Implement** both components; `npm run extract`, fill the approved Japanese, `npm run compile`.
- [ ] **Step 4: Run** `npx tsc --noEmit`, `npx vitest run`, `npm run e2e`: PASS.
- [ ] **Step 5: Commit** `feat: photo board panel with a live preview`

### Task 6: Docs and the canvas

- [ ] Update `.agents/CODEMAP.md` (photoBoard.ts, PhotoBoardPanel/Preview, board.js) and `.agents/pymap/services/photoboard/*.md`; note `board.js` is shared by both sides.
- [ ] Headless screenshot of the panel with Shirahama; put it on canvas board 19 beside the mockup.
- [ ] Commit `docs: photo board`

## After the last task

Whole-branch review, push `feature/photo-board`; the user opens the PR.
