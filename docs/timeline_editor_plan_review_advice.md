# Timeline Editor Plan: Review & Advice

This is a **strong, pragmatic plan**. The instincts behind it are right for a video editing feature inside an existing generation pipeline: keeping a single gapless main track, attaching overlays/subtitles/text to clips rather than inventing a free multitrack FFmpeg graph from scratch, reusing existing rendering/canvas primitives (`_overlay_graph`, `hudtheme`, `PageLayoutEditor`), and sequencing the phases cleanly.

That said, there are a few subtle edge cases and architectural traps in Phases 0–3 that will save you rework if addressed before writing code.

---

## Overall Assessment

* **What works really well:**
  * **Phase 0 first:** Making edits survive re-renders before adding new editing features is the single highest-leverage decision in the document.
  * **CapCut/Final Cut-style single main track:** Preserves your existing clip-mux-and-join export model and keeps clip-anchored assets (narration, subtitles, text, overlays) intuitive to move.
  * **One banner designer + shared canvas:** Routing timeline banners through `hud Banner` + `hudtheme` and sharing the interactive canvas with Layout Studio avoids duplicating UI and styling logic.
  * **Scope discipline:** Explicitly excluding color grading, speed ramps, and multicam—and treating Phase 4 (second video / B-roll) as conditional—keeps the MVP realistic.

* **Biggest risk to watch:**
  * **Clip-relative timing vs. splitting, trimming, and replacing footage:** Because narration, subtitles, text, and (in Phase 3) overlays are anchored to clips or shifted independently, split/trim/replace operations have several subtle timing edge cases.

---

## Phase-by-Phase Review & Edge Cases

### Phase 0: Edits Survive a Re-Render
Your core rule (*auto-arrange only happens on the first time unless the user explicitly clicks "Auto edit"*) is crystal clear. Look closely at these details:
* **Stable IDs (`scene + stop + piece`):** Make sure the ID encodes *structural origin*, not array index or file path, and define what happens when a piece is split in Phase 1 (for example, deterministic child IDs or split lineage) so re-renders can still match both halves cleanly without colliding.
* **"Make again" voice vs. full re-render:** Your "Done when" checks trimming a clip and clicking "Make again" on its voice. Verify that re-voicing only updates narration assets/timing and never resets clip trims, order, splits, or `customized: true`.
* **Deleted stops vs. new stops:** Your plan calls out deciding and testing both cases. Make sure orphaned overlays/subtitles/text attached to a deleted stop's clip are cleaned up cleanly so export doesn't fail looking for a missing parent clip.
* **Migration strategy:** Additive optional fields with sensible defaults are usually safer than bumping `EDITOR_VERSION` alone, or pair a version bump with an explicit, tested migration function from day one.

### Phase 1: Cutting
* **Splitting narration:** You note that narration is unlinked at the split so the voice keeps its timing. Double-check what happens if narration *was* still linked to that clip before the split: converting it to explicit/unlinked timeline timing on split prevents audio jumps when the user later trims or deletes one of the two resulting video halves.
* **Subtitles and text on split:** "Subtitles and text go to the half they fall in" works cleanly for items wholly inside one half, but decide what happens to a subtitle or text item that **straddles the split point** (e.g., clamp to the half containing its start/midpoint, or split it too).
* **Duplicate source file in export:** Confirming that FFmpeg/your exporter handles the same input file twice with distinct in/out points or trim filters without stream/timestamp issues is a great verification item.

### Phase 2: Choose Footage
* **Replacing footage vs. changing duration:** When a user drops a phone video onto an existing clip to replace its picture, clarify whether the **clip's timeline duration** stays fixed (trimming, looping, or holding the last frame to fit) or adapts to the new media—and ensure subtitles/text/overlays stay aligned with the clip's timeline range.
* **Photos as short MP4s:** Converting a photo to an MP4 on import avoids a new exporter input type, which is clean. Pick a generous default duration and frame rate/resolution matching your pipeline so trimming or holding is straightforward.
* **Media panel state:** Make sure imported user media is persisted/referenced cleanly across reloads and re-renders so reopening a project does not lose local or uploaded assets.

### Phase 3: Banner Canvas
* **Coordinate & timing consistency:** Using a 1080-high reference frame matching `TextPicture` and `vdoexporter._overlay_graph` is a big win. Verify early that canvas coordinates (including aspect scaling in the preview player) map 1:1 to export pixel coordinates across preview sizes.
* **Clip-relative start/end:** Since overlays have `start` / `end` relative to their clip, define behavior when a user trims the parent clip shorter than an overlay's end time (for example, clamp to clip end or hide past clip end).
* **Shared canvas with Layout Studio:** Since Layout Studio Phase 1 needs layers, inspector, snap, and nudge too, separate the **canvas interaction/geometry layer** from **data binding** (template live-data bindings vs. one-off timeline overlay items) so neither feature bloats the other.

### Phase 4: Second Video (B-Roll / PiP)
* Keeping this optional until Phases 0–3 are shipped and used is the right call. When you revisit it, check whether PiP/B-roll should attach to a main clip or span across clip boundaries, since that will dictate how much extra timeline and export plumbing you need.

---

## Practical Advice Before You Start

1. **Write down the exact data-flow contract first:** Your rule *"A new timeline field reaches `emptyTimeline`, `toManifest`, `timelineFromEditorState`, `carryOverLooks` and Python's `render_timeline`"* is crucial. Having a single checklist/schema reference for where every clip, overlay, and track field lives across TypeScript and Python will prevent silent drift.
2. **Treat "preview vs. export parity" as a repeatable check per phase:** Before merging each PR, verify one tricky case in both preview and export (for example, split + ripple delete in Phase 1; photo clip + replaced footage in Phase 2; animated banner near edge/safe area in Phase 3).
3. **Keep PRs tightly scoped to each phase:** Resist sneaking Phase 3 overlay fields into Phase 0 unless needed for forward compatibility—clean defaults/migrations in Phase 0 will let Phase 3 land cleanly later.