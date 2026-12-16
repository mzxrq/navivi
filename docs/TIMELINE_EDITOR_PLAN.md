# Timeline editor plan: work like a normal video editor

Written 2026-12-16, updated the same day from `timeline_editor_plan_review_advice.md`. Phases 0 to 4 are built (branch `feature/timeline-phase0`).

Goal: after Navivi generates a video, the user can finish it like in DaVinci Resolve or CapCut: cut clips, choose their own footage, and put banners, text and images anywhere on the picture.

## Already in place (do not rebuild)

- Drag to reorder clips; drag a clip's edges to trim it.
- Add a video file (appended), add music with ducking.
- Narration: shift, unlink and move freely, re-voice single sentences.
- Subtitles: add, import, retime, restyle.
- Text track: titles with position, style, animation; themed cards drawn as pictures.
- Crossfades, clip volume / mute, undo, export options, logo.
- Export already overlays a picture at x/y for a time range with an in/out animation (`vdoexporter._overlay_graph`, `banner_anim`).
- Page layout editor already has a 16:9 canvas with drag and resize (`features/page/PageLayoutEditor.tsx`, react-rnd).

## Missing

- Split a clip.
- Replace a clip's footage; insert footage in the middle; use a photo as a clip.
- Drag or resize anything on the preview.
- Free image / banner items on the video.
- A second video (B-roll, picture-in-picture).
- Edits surviving a re-render: today only looks, hand-added text, volume / mute and music are carried over (`model.carryOverLooks`). Trims, order and added clips are lost.

## Approach

**Picked: one main track that stays gapless, with tracks attached above it** (how CapCut and Final Cut work). Overlays and text belong to a clip, so moving the clip moves them, as subtitles do today. The current exporter (mux each clip, join, overlay) stays.

**Rejected: free multitrack** (how DaVinci's edit page works: any clip on any track, gaps allowed). More freedom, but it needs a new ffmpeg graph for the whole export and a new preview playback engine, and it would break how narration and subtitles follow their clip.

## Phase 0: edits survive a re-render

Everything below is wasted work without this.

**Rule: auto-arrange happens only the first time.** Once the user has changed the timeline, their timeline is the timeline. A re-render or "Make again" swaps in the new files and never reorders, re-trims or restores anything they changed or deleted. It is arranged again only if they press "Auto edit".

- [x] Save a `customized` flag with the timeline, set by the first edit in the timeline editor. False: a render builds the automatic timeline, as today. True: a render merges new files into the saved timeline.
- [x] "Auto edit" asks for confirmation when `customized` is true, since it replaces their order.
- [x] Give each generated clip a stable id: its file name without the stop number (`model.clipKey`). Both halves of a split share it. Known limit: renaming a stop makes its clips new ones.
- [x] Carry over trims, order, splits and added clips by that id. (Replaced footage and overlays come with Phases 2 and 3.)
- [x] A clip the user deleted stays deleted after a re-render.
- [x] "Make again" on a voice changes only the narration file and its length. It never touches trims, order, splits or `customized`.
- [x] Decide and test: a stop deleted on the map drops its clips; a new stop's clips go in at their automatic place. Subtitles, text and overlays whose clip is gone are removed, so the export never looks for a missing clip.
- [x] New fields load with defaults, or `EDITOR_VERSION` gets a tested migration. A bare version bump makes every saved edit unreadable.

Done when: reorder and trim clips, run a full render again, and the order and trim are still there.

## Phase 1: cutting

- [x] Split at the playhead (button + `S`). The narration stays on the left half, tied to its picture, and runs on over the right half (`Segment.cont`); it is not unlinked, which would pin it to a time and desync it on the next edit. If the halves get too short for it, the last one holds its frame.
- [x] A subtitle or text item goes to the half it falls in. One that crosses the cut goes whole to the half holding its midpoint, clamped to that half (the rule `anchorCue` already uses).
- [x] Ripple delete of one half. Narration is stored on its clip, so deleting the half that owns it must hand the voice to the other half, or the voice is deleted with the picture.
- [x] Snapping while trimming (to the playhead) and while dragging voice, subtitles and titles (to clip edges and the playhead). Alt turns it off.
- [x] Confirm the export handles the same file twice with different in/out points.

Done when: cut 5 seconds out of the middle of a walking leg and the export matches the preview.

## Phase 2: choose footage

- [ ] Media panel: the project's generated clips, the user's videos and photos, and an import button.
- [ ] Imported files are copied into the project, so they survive a reopen, a re-render and "Export for sharing".
- [ ] Drag onto the track to insert between clips.
- [ ] Drag onto a clip to replace its picture, keeping its narration, subtitles and text. The clip keeps its length: longer footage is trimmed, shorter footage holds its last frame (no looping).
- [ ] A photo becomes an mp4 when it is added (10 s, project fps and size, trimmable), so the exporter needs no new input type.

Done when: replace a generated 3D photo clip with a phone video of the same waterfall, voice unchanged.

## Phase 3: banner canvas

- [x] New `overlays` list: image, text or banner, with x / y / w / h on a 1080-high frame (same units as `TextPicture`), layer order, start / end relative to its clip, in / out animation.
- [x] An overlay that runs past its clip's end after a trim is hidden past the end. Its own end time is kept, so un-trimming brings it back.
- [x] Overlay track on the timeline, one bar per item.
- [x] Select, drag and resize on the preview; reuse the canvas from the page layout editor. The shared part is geometry and interaction only; live-data bindings stay in the layout editor. Snap to center and safe area, arrow keys to nudge.
- [x] Inspector: position, size, opacity, animation, layer order.
- [x] Banners use the existing hud Banner model and are drawn to PNG by `hudtheme`, so there is one banner designer.
- [x] Export through `_overlay_graph` in the existing final pass.

Done when: drop a "Caution: steep steps" banner top right, show it for 4 seconds, export, and it is where the preview showed it.

## Phase 4 (optional): second video

The most expensive phase. Start only if Phases 0 to 3 are in use and it is still wanted.

- [x] First decide whether B-roll stays inside one clip or can span several; that sets most of the cost. Decided: inside one clip, so it is a fourth kind of Phase 3 overlay.
- [x] B-roll / picture-in-picture track: a second video in the preview and a video input to the export's overlay filter.

## Rules for every phase

- Preview and export draw from the same numbers. A phase is not done until its hard case has been compared in both: split + ripple delete (1), photo clip + replaced footage (2), animated banner near an edge (3).
- A new timeline field reaches `emptyTimeline`, `toManifest`, `timelineFromEditorState`, `carryOverLooks` and Python's `render_timeline`. Write that field list down in Phase 0 and keep it current.
- Every action is undoable.
- UI follows `docs/agents/frontend-ui.md`; Lingui extract + compile, with ja strings.

## Who owns which banner

- **Layout studio** (`docs/LAYOUT_STUDIO_PLAN.md`): template banners that repeat and show live data (next stop, distance). Baked in at render; changing one needs a re-render.
- **Timeline overlays** (Phase 3): one-off items at a moment in this video. Added at export; no re-render.

Layout studio Phase 1 (layers, inspector, snap, nudge) is nearly the same UI as Phase 3 here. Build the canvas once and use it in both.

## Not in this plan

Color grading, keyframe curves, speed ramps, effect plugins, multicam, audio mixing beyond what exists.

## Order

0, 1, 2, 3, then decide on 4. One branch and PR per phase; no Phase 3 fields in the Phase 0 PR.
