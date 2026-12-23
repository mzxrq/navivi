# Choose Where an Export Is Saved: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Before exporting, the user can choose the folder and the file name of the video.

**Architecture:** The Python exporter already takes an output path (`render_timeline <timeline.json> [output_video]`); the app never passes one. Add a "Save as" row to the Export dialog that opens the native Save dialog, and pass the chosen path through the Rust `export_video` command.

**Tech Stack:** React 19 + TS, `@tauri-apps/plugin-dialog`, Tauri v2 (Rust), Python 3, Vitest, pytest.

## What the user sees

```
Export video
┌─────────────────────────────────┐
│ Length / Clips / Narration ...  │
└─────────────────────────────────┘
Save as        D:\Videos\犬鳴山.mp4   [Change…]
Size           720p  1080p  1440p  4K
Frame rate     24  30  60
                        [Cancel] [Export]
```

- **Change…** opens the Windows Save dialog: pick the folder and type the name. It asks before replacing a file.
- Default name: the project name. Default folder: the last one chosen, or `<project>/export` the first time.
- The `.srt` file (if switched on) is saved next to the video with the same name (already works this way).

## Global Constraints

- UI text is American English, with Japanese translations (`npm run extract && npm run compile`).
- One-line comments only; file notes go in `.agents/CODEMAP.md`.
- Never export into the user's real projects while testing; use a copy.
- No commit unless the user asks; no Claude attribution lines.
- Editing Rust restarts the app if `tauri dev` is running.
- Out of scope: the "quick export" after a first render (`useRenderSession.ts`) keeps the default location.

## Review Focus

- The chosen file is one of the video's own clips → refused, clip untouched (Task 1).
- Name typed without `.mp4` → `.mp4` is added (Task 2).
- Save dialog cancelled → the previous choice stays (Task 2).
- Folder with an apostrophe or Japanese characters, subtitles burned → works (Task 3, manual).
- Chosen file is open in a video player → the export shows an error and the old file stays (Task 3, manual).

---

### Task 1: Pass the path to Python

**Files:**
- Modify: `src-tauri/src/commands/render.rs` (`export_video`, `export_blocking`)
- Modify: `src/services/backend.ts` (`export_video` type)
- Modify: `src-tauri/src-python/services/vdoprocessing/videopipeline/pipeline.py` (`render_from_timeline`)
- Test: `src-tauri/src-python/tests/test_export_output.py` (new)

**Interfaces:**
- Produces: `call("export_video", { projectDir: string, outputPath?: string }): Promise<string>`

- [ ] **Step 1: Write the failing test**

```python
import json
import pytest
from services.vdoprocessing.videopipeline import render_from_timeline

def test_output_over_a_source_clip_is_refused(tmp_path):
    clip = tmp_path / "video" / "a.mp4"
    clip.parent.mkdir()
    clip.write_bytes(b"x" * 10)
    timeline = tmp_path / "timeline.json"
    timeline.write_text(json.dumps({"video_tracks": [{"file_path": "video/a.mp4"}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="one of the video's own clips"):
        render_from_timeline(str(timeline), str(clip))
    assert clip.read_bytes() == b"x" * 10
```

- [ ] **Step 2:** Run `python -m pytest tests/test_export_output.py -q` from `src-tauri/src-python`. Expected: FAIL (no such error).
- [ ] **Step 3:** In `render_from_timeline`, before `concat_from_timeline`, raise `ValueError("The video can't be saved over one of the video's own clips. Choose another name.")` when the output path equals any `video_tracks[].file_path` or `overlays[].path` (compare with `os.path.normcase(os.path.abspath(...))`).
- [ ] **Step 4:** Run the test again. Expected: PASS.
- [ ] **Step 5:** Rust: add `output_path: Option<String>` to `export_video` and `export_blocking`; when `Some`, add it as one more `cmd.arg` after the timeline path. Add `outputPath?: string` to the type in `backend.ts`.
- [ ] **Step 6:** Run `cargo check` in `src-tauri` and `npx tsc --noEmit`. Expected: no errors.

### Task 2: "Save as" row in the Export dialog

**Files:**
- Create: `src/features/editor/exportPath.ts`
- Modify: `src/features/editor/ExportDialog.tsx`
- Modify: `src/services/placePhotos.ts` (export the existing `forbiddenInName`)
- Modify: `src/locales/{en,ja}/messages.po`, `.agents/CODEMAP.md`
- Test: `src/features/editor/exportPath.test.ts`

**Interfaces:**
- Consumes: `export_video`'s `outputPath` from Task 1.
- Produces: `exportFileName(projectName: string): string`, `withMp4(path: string): string`

- [ ] **Step 1: Write the failing tests**

```ts
it("names the file after the project", () => {
  expect(exportFileName("犬鳴山")).toBe("犬鳴山.mp4");
  expect(exportFileName('a/b: "c"')).toBe("a b c.mp4");
  expect(exportFileName("  ")).toBe("video.mp4");
});
it("adds .mp4 only when missing", () => {
  expect(withMp4("D:\\v\\trip")).toBe("D:\\v\\trip.mp4");
  expect(withMp4("D:\\v\\trip.MP4")).toBe("D:\\v\\trip.MP4");
});
```

- [ ] **Step 2:** Run `npx vitest run src/features/editor/exportPath.test.ts` from `C:\...` (capital drive letter). Expected: FAIL.
- [ ] **Step 3:** Write the two functions. `exportFileName` replaces `forbiddenInName` with a space, collapses spaces and trims.
- [ ] **Step 4:** Run the test again. Expected: PASS.
- [ ] **Step 5:** In `ExportDialog`:
  - State `target`: `join(localStorage.getItem("navivi.exportDir") || join(projectDir, "export"), exportFileName(projectName))`.
  - Row `t\`Save as\``: the path (truncated from the start, full path in `title`) and a `t\`Change…\`` button calling `save({ defaultPath: target, filters: [{ name: "MP4", extensions: ["mp4"] }] })`. On a result: `setTarget(withMp4(result))` and store `dirname(result)` in `navivi.exportDir`. On `null`: change nothing.
  - `run` passes `outputPath: target`.
  - Hide the row while exporting, like the other options.
- [ ] **Step 6:** `npm run extract`, add the Japanese strings (`保存先`, `変更…`), `npm run compile`.
- [ ] **Step 7:** `npx tsc --noEmit` and `npm test`. Expected: all pass. Add one CODEMAP line.

### Task 3: Check in the real app (user or with permission)

- [ ] On a **copy** of a project, export to a folder named like `D:\Test's 動画` with subtitles burned and `.srt` on. Expected: the video has subtitles, `.srt` is beside it, "Show video" selects the file.
- [ ] Export again to the same file while it is open in a player. Expected: a readable error; the old file still plays.
- [ ] Run `graphify update .`
