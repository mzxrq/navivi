# Timeline editor Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox syntax for tracking.

**Goal:** Raw footage keeps its sound, clips can be split, dragging snaps, and hand edits survive a pipeline rebuild.

**Architecture:** Stay in the existing one-sequence model. Imported footage uses the existing `Segment.extraAudio` path. A split is two segments on the same `video` with adjoining trims, so the exporter needs nothing new for it.

**Spec:** `plan.md` (Phase 1), approved 2026-12-16. Executed inline; commits only when the user asks.

## Global Constraints

- Old projects open unchanged; new fields are optional.
- Split key `S`; `Alt` turns snapping off.
- UI text is American English through Lingui; new strings get a ja translation.
- No new dependencies. No GPU steps. Never render into a real project.

## Review Focus

- Imported video with **no audio stream** must export, not fail.
- Imported **HEVC** video must join with the H.264 clips.
- Re-running the pipeline after reordering stops **on the map** (no hand reorder) must use the new order.
- Splitting a **narrated** clip must not move the voice or change the total length.
- Splitting within 0.5 s of a clip edge does nothing.

### Task 1: Footage sound
- [ ] Test (pytest, real ffmpeg): `_mux_track_for_concat` with `extra_audio` = a file with a tone -> output is not silent; `extra_audio` = a file with no audio stream -> succeeds; HEVC input -> output is h264.
- [ ] `vdoexporter.py`: skip `extra` when the file has no audio stream; re-encode a non-H.264 picture.
- [ ] `EditorView.addVideos`: `extraAudio: f.rel, extraVolume: 1`.
- [ ] `Inspector`: Mute switch in "Original sound".

### Task 2: Split
- [ ] Tests (vitest) for `splitAt(timeline: TimelineData, time: number): { timeline: TimelineData; id: string } | null`: trims adjoin; total unchanged; narrated clip keeps its voice time; cues after the cut move to the new piece; null within `MIN_SEGMENT` of an edge.
- [ ] Implement in `model.ts`; wire `S`, a toolbar button with `Tip`, and a clip menu item in `EditorView`.

### Task 3: Snapping
- [ ] Tests (vitest) for `snapDelta(edges: number[], dt: number, points: number[], tolerance: number): number`.
- [ ] Implement in `model.ts`; use in `TimelinePane` for trims, unlinked voice, cue and title drags; tolerance `8 / pps`; off with `altKey`.

### Task 4: Rebuild keeps edits
- [ ] Tests (vitest) on `carryOverLooks`: added footage stays after the clip it followed; split + trims kept; narration of a split clip stays unlinked, cues go to the right piece; hand order kept when `manualOrder`, pipeline order otherwise; a newly generated clip appears.
- [ ] `TimelineData.manualOrder?: boolean`, set by drag reorder, cleared by Auto edit, read back in `timelineFromEditorState`.
- [ ] Restructure `next` from `prev` before the existing looks merge.

### Task 5: Verify
- [ ] `npm test`, `npm run typecheck`, `pytest`, `npm run extract && npm run compile`.
- [ ] Real CPU export of a scratch timeline: generated clip + split footage with sound + silent clip; check with ffprobe.
- [ ] Update `.agents/CODEMAP.md`; `graphify update .`
