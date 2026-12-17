# Step 2a: walking-leg cards as editable layers — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Themed walking legs render as the clean map plus a card file; every leg card arrives on the timeline as an editable layer; export lays the layers over the clean clip without rendering the map again.

**Architecture:** Extend the existing page-layout "sidecar" path (`ThemedLegHud.write_banners`, `_write_sidecar`) to every leg card and every frame; `timeline_step` emits one card item per card per leg; the editor treats them as a new `Overlay` kind `card` (selection, drag, side panel already exist); export turns each card into one transparent clip and reuses the video-overlay path (`overlay_pictures` / `_overlay_graph`).

**Tech Stack:** Python 3.14 pipeline (Playwright, FFmpeg, Pillow), React 19 + TS editor, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-12-17-leg-card-layers-design.md` (approved 2026-12-17).

## Global Constraints

- Themed projects only (`settings.hud` set); classic projects unchanged.
- No forced re-render: a leg on disk with baked cards stays as it is and gets no card items.
- Card coordinates: px of the finished 1920x1080 frame, over the clip as the timeline has it.
- Text size: `settings.hud.text_scale` in {1, 1.25, 1.5}; one source for editor and redraw.
- Python files: lean comments; long notes go in `.agents/pymap/<path>.md` if the comment-map branch is merged first, else
  follow the file's style. Frontend explanations go in `.agents/CODEMAP.md`.
- Golden frames: never regenerate without showing the user the diff first.
- No Claude attribution in commits.

## Review Focus

- A leg with stop-bys: `next` must change state at each stop-by passed, in sync with the voice (test with a 2-stop-by trace).
- Opening and arrival hold frames: cards must show there too (trace covers frame 0 and the last frame).
- A project re-rendered after the team moved cards: their positions survive (carry-over test).
- A themed project with legs rendered before this change: no card items, no re-render, the "Make cards editable" button shows.
- Export of a 5-minute leg with 100 progress steps: one input per card, not one per state (assert the ffmpeg input count).

---

### Task 1: Card file covers every leg card and every frame

**Files:** Modify `src-tauri/src-python/services/vdoprocessing/pydeckrecorder/themed_leg.py`, `.../pydeckrecorder/frame_sink.py` (or the leg walk loop that owns it); Test `src-tauri/src-python/tests/test_leg_cards.py` (new).

**Interfaces — Produces** the card file `<leg clip stem>.cards.json`, written atomically:
```
{"version": 1, "frame": [1920, 1080],
 "cards": [{"name": "next", "by": "window" | "share" | "heading" | "none",
            "states": {"<key>": "<png file name next to the clip>"},
            "x": int, "y": int, "width": int, "height": int, "anim": "none" | "fade" | "slide"}],
 "trace": {"seconds": [...], "share": [...], "heading": [...], "window": [[before, coming], ...]}}
```
Keys: `window` → `"before-coming"`, `share` → step index 0..`_REMAINING_STEPS`, `heading` → degrees step as today.

- [ ] Test: render-free unit test drives `ThemedLegHud` in sidecar mode with a fake `render.render_cards` (returns blank images) and a synthetic trace; assert `cards` names == the shown entries of `CARDS` + `custom`, `next` has `by: "window"` and one state per window seen, `remaining`/`leg_rail` have `by: "share"`, compass `by: "heading"`, and `trace.seconds[0] == 0` and the last equals the leg's last frame time.
- [ ] Run `python -m pytest -o addopts="" tests/test_leg_cards.py -q` → fails.
- [ ] Implement: sidecar mode no longer only hides built-in cards; `write_banners` writes every shown card (`_card(name, share, heading, window)` per state; window states from the windows the leg passes); positions converted from the leg frame to the page frame for built-in cards; `leg_rail` auto-shrink dropped in sidecar mode; window logged per frame next to share and heading; trace written for every frame the sink writes (carry the last state forward on hold frames); file name and schema as above (the old sidecar name keeps working for page_compose until Task 3).
- [ ] Tests pass; existing `tests/test_*leg*` and recorder trace tests pass.
- [ ] Commit `feat: the leg card file lists every card and covers every frame`.

### Task 2: Themed legs always render clean, old legs left alone

**Files:** Modify `src-tauri/src-python/services/vdoprocessing/route2vdo.py` (`sidecar=` at the `ThemedLegHud(...)` call, the finished-leg check); Test `tests/test_leg_cards.py`.

**Interfaces — Produces:** a leg is "clean" when `<stem>.cards.json` exists. Finished-leg check: a leg with an existing clip and no card file is kept (not re-rendered for this change) unless the run is a "make cards editable" run (`settings`-independent flag passed in, e.g. `force_clean_legs=True`).

- [ ] Test: plan a themed leg with a finished clip and no card file → not scheduled; same with `force_clean_legs` → scheduled; a new leg → rendered with sidecar.
- [ ] Implement; the fingerprint gains the clean flag only for legs that render.
- [ ] pytest passes; commit `feat: themed legs render as the clean map; finished legs are kept`.

### Task 3: page_compose stops drawing leg banners for clean legs

**Files:** Modify `.../videopipeline/page_compose.py`; Test the existing page_compose tests.

- [ ] Test: a clean leg (card file present) with sections → composed without banner inputs; with no section → not composed at all; a baked leg → unchanged behaviour.
- [ ] Implement; bump `COMPOSE_VERSION`.
- [ ] Commit `feat: page_compose leaves leg cards to the timeline`.

### Task 4: Timeline gets one card item per card per leg

**Files:** Modify `.../videopipeline/timeline_step.py`; Test `tests/test_timeline_step*.py`.

**Interfaces — Produces** on each leg track entry in `timeline.json`: `"cards": [{"name", "by", "states": {key: absolute or project-relative path}, "x", "y", "width", "height", "anim", "trace": "<card file path>"}]` (trace by path, not inline).

- [ ] Test: a leg clip with a card file → `cards` with every card, paths resolvable; a leg without → no `cards` key.
- [ ] Implement next to `_stop_banner_items`.
- [ ] Commit `feat: timeline.json carries each leg's cards`.

### Task 5: Editor model — card overlays

**Files:** Modify `src/features/editor/model.ts` (Overlay kind, timeline loader ~1300, `toManifest` ~1000, carry-over of looks); Create `src/features/editor/cards.ts`; Test `tests/features/editor/cards.test.ts`.

**Interfaces — Produces:**
- `Overlay.kind` gains `"card"`; card fields: `card: { name: string; by: "window" | "share" | "heading" | "none"; states: Record<string, string>; trace: string }`, `x/y/width/height/animIn` as overlays.
- `cardTrace(path): Promise<Trace>` (cached per path) and `cardStateAt(card, trace, seconds): string` (the picture path at that time; nearest earlier trace sample).
- Loading `timeline.json` turns each `cards` entry into an Overlay on a card layer (one layer for all cards, above V2), `segmentId` = the leg's segment, `start 0`, `end` = clip length.
- Re-load after a render keeps the team's x/y/width/height/hidden for a card with the same leg (source file) and name.
- `toManifest` exports card overlays with `kind: "card"`, the `card` data and the frame.

- [ ] Tests: state at 0, mid, end for each `by`; carry-over keeps a moved card; `toManifest` round-trip.
- [ ] Implement; `npx tsc --noEmit`, `npm test`.
- [ ] Commit `feat: leg cards are overlays in the editor model`.

### Task 6: Editor UI — preview, all-legs prompt, text size, make editable

**Files:** Modify `src/features/editor/overlays.tsx` (draw `card` with `cardStateAt` at the playhead; selection and drag as today), `src/features/editor/Inspector.tsx` (card section: hide, text size), `src/features/editor/EditorView.tsx` (commit hook for the prompt; banner + button); Create `src/features/editor/AllLegsDialog.tsx`; Test Vitest for the dialog and apply.

**Interfaces — Produces:** `applyToLegs(timeline, cardName, patch): TimelineData` (every card overlay with that name); dialog result `{ scope: "leg" | "all", asDefault: boolean }`; asDefault writes the card's position/size/show into `settings.hud.layout[name]` via `updateSettings` (converted back to layout anchor + offsets with `pageModel` helpers, as the Page layout editor does).

Words (ask the user before finalising; drafts): "Change this on all legs?", "This leg", "All legs", "Set as default for new videos", "Text size", "Normal", "Large", "Extra large", "Make cards editable", "Some legs still have their cards built in. Render those legs again to edit their cards." Japanese for each.

- [ ] Tests: `applyToLegs`; dialog returns the chosen scope; text size writes `settings.hud.text_scale` and scales card overlays.
- [ ] Implement; extract + compile catalogs with ja; harness screenshot of a selected card and the dialog (en, ja).
- [ ] Commit `feat: edit leg cards on the preview, on one leg or all`.

### Task 7: Export — one transparent clip per card

**Files:** Modify `src-tauri/src-python/services/vdoprocessing/vdoexporter.py` (`overlay_pictures` handles `kind: "card"`); Create `.../vdoprocessing/card_clip.py`; Test `tests/test_card_clip.py`.

**Interfaces — Produces:** `card_clip(card: dict, trace: dict, length: float, out_dir: Path) -> Path` — the state pictures in order with their durations (FFmpeg concat demuxer, `-c:v qtrle` or PNG-in-MOV, alpha kept), cached by a hash of states + trace + size; `overlay_pictures` turns a card into a `kind: "video"` item at the card's x/y/width/height.

- [ ] Test: a card with 100 share states over 30 s → one output file, duration 30 s ±1 frame, alpha present (ffprobe `pix_fmt` has alpha); export graph for a leg with 5 cards has 5 extra inputs.
- [ ] Implement; tests need ffmpeg (skip like the existing ffmpeg tests when missing).
- [ ] Commit `feat: export lays leg cards over the clean clip`.

### Task 8: Redraw cards and "make cards editable"

**Files:** Create `src-tauri/src-python/services/cli/card_commands.py` (`redraw_cards <job_config>`); modify `services/cli/__init__` / `main.py` dispatch and `src-tauri/src/commands/python.rs` `UTILITY_MODES` (needs a Rust rebuild); frontend call sites from Task 6.

**Interfaces — Produces:** `redraw_cards` re-renders every clean leg's state pictures from its card file + current `settings.hud` (incl. `text_scale`), keeps file names, prints the usual JSON result; "Make cards editable" starts a normal render with `force_clean_legs` (only baked legs re-render) after the time estimate.

- [ ] Tests: redraw keeps names and changes pixels when `text_scale` changes (fake renderer); JSON contract on failure.
- [ ] Commit `feat: redraw leg cards without the map, and make old legs editable`.

### Task 9: Check end to end, docs

- [ ] Render a copy of Shirahama (themed) end to end: legs clean, cards on the timeline, move `next` on all legs with "Set as default", export, watch the result. Screenshots to the canvas for the user.
- [ ] Show the user the golden-frame diffs; regenerate only with their yes.
- [ ] CODEMAP (editor), pymap notes or comments (Python), `.agents/CLAUDE.md` pipeline notes. Merge `origin/main`, run `npm run typecheck`, `npm test`, `python -m pytest -o addopts=""`, `cargo test`, ruff; push.
