# The timeline from the start (live timeline, pull request 3 of 4)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Opening Video shows the whole timeline within seconds, and the missing voices, walks and clips are made in the background while the user edits.

**Architecture:** A new Python mode, `draft`, lists every part of the video in play order with its length (real or estimated), its file name and whether it exists. The app puts that list on the timeline and makes the missing parts one at a time through the queue it already has (`useStopRegen.ts`). Each finished part is merged in with `mergeRender`, so the user's edits stay.

**Tech Stack:** Python pipeline, React 19 + TypeScript, Tauri v2, Vitest, pytest. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-22-live-timeline-design.md`

## Decisions (1, 2 and 4 confirmed by the user 2026-12-23; 3 waits for its words)

1. **The app's queue drives the work, not one long pipeline run.** The spec says "the existing pipeline with a `live` switch". The queue runs the same pipeline steps with the same reuse checks, one part per call. Why: Pause after the current part, picking up an edit, Try again for one part, and sharing with "Regenerate" already work there. Cost: Python starts once per part.
2. **Projects that already have clips:** only missing parts are made by themselves, plus parts the user edits from now on. Clips that are merely out of date wait for Export or Regenerate. Otherwise opening an old project would remake nearly all of it: `shirahama` lists every one of its parts as "to make" today.
3. **The last walk is also recorded as a video in the background** when the ending opens on that walk's last frame (`finale_step._leg_end`). The ending cannot be made without it. This happens only when the last stop has no narration of its own; otherwise the ending opens on that stop's photo. Task 7 lets the user choose.
4. **Still pictures on the clips are part of this pull request** (the user: they help when swapping an image inside the video). A swapped picture shows on its clip at once, also on a clip that is not made yet.

## Global Constraints

- One background job at a time. Export waits for the current part, then takes over.
- A user-changed or deleted item is never overwritten or brought back.
- Background updates never appear as a step in Undo.
- Work starts by itself the first time Video is opened. The Pause choice is remembered per project.
- After an edit, wait 3 s with no typing before remaking.
- Overview and ending are background videos; their last version stays visible while remade.
- Only the approved words: Generating 生成中; Waiting 待機中; Generating voices: {done} of {total} 音声を生成中（{done}/{total}）; Generating walks 歩く区間を生成中; Generating photo clips 写真クリップを生成中; Generating the overview 全体マップを生成中; Generating the ending エンディングを生成中; Everything is ready すべて準備できました; Pause / Resume 一時停止 / 再開; Paused 一時停止中; The length is an estimate until the voice is ready. 音声ができるまでは、おおよその長さです。; Could not generate this 生成できませんでした; Try again もう一度試す.
- "Try again" exists as 再試行. Use a message context for the new one, so the other screens keep theirs.
- Icons via `icons.tsx`. Notes go to `.agents/CODEMAP.md` and `.agents/pymap/`. No golden file changes.

## Not in this pull request

Lane names, the Export video button, export time and removing the old "generate first" screens (pull request 4). Page-layout projects, sub course walks and flights stay videos and are recorded in the background.

## Review Focus

1. The user trims, moves or deletes a clip while its voice is being made: the edit survives, and a deleted clip stays deleted (Task 4).
2. Undo after a background update: it undoes the user's last edit, not the update (Task 4).
3. Another project is opened, or the app closed, while a part is being made: nothing lands in the wrong project, and the rest goes on next time (Task 5).
4. No voice engine, or no internet: the part says "Could not generate this", others go on, no endless retry (Task 5).
5. A script edited while its own voice is being made: the old voice is not kept as current (Task 5).

## What was measured before writing this

- `pieces(config)`, which `draft` builds on, takes 1.9 to 6.5 s on four real projects. The 5 s goal is therefore not certain; Task 1 measures it.
- The single voice modes (`tts i`, `attraction-tts i`, `overview-tts`) stop the voice server after every call, so each voice would load the model again. The server already stops itself after 10 minutes without work.
- Map to Video: 0.6 to 1.2 s frozen, about 0.2 s without the small video previews.

---

### Task 1: Proofs (stop and report if one fails)

Throwaway scripts in the job's temp folder, on copies of a project.

- [ ] **Step 1: Speed of the list.** Time `pieces()` on a 5-stop project copy with its media removed. Expected: under 4 s. If not, profile it and report what is slow.
- [ ] **Step 2: A walk with no video.** Run `leg NN --live` on that copy with no voice and no recording. Expected: a plan is written whose length is the estimate, and the info cards' details can be read from what the run leaves. Today the live-only run throws the card sidecar away (`route2vdo._plan_live`); note which file must be kept.
- [ ] **Step 3: Voices in a row.** Make three voices with the server left running. Expected: the second and third start without loading the model. Note RAM with the live map open.

---

### Task 2: Still pictures instead of video previews

**Files:** Modify `src/features/editor/TimelinePane.tsx` (clip `<video>`), `src/features/editor/MediaPanel.tsx`; Create `src/features/editor/clipStill.ts`; Test `tests/features/editor/clipStill.test.ts`

**Interfaces:** Produces `clipStill(url: string, at: number): Promise<string | null>`: one frame as a small picture, one video open at a time, kept in memory by url and time.

- [ ] Failing test: two requests for the same clip open one video; a failed video gives `null` and the next request still runs; a clip whose picture was replaced shows the new one, and the old one never comes back late.
- [ ] Implement, use it in both places, run the tests, measure Map to Video again. Expected: under 0.4 s frozen.
- [ ] Commit: `feat: still pictures on the timeline's clips`

---

### Task 3: `draft`, the whole video as a list

**Files:** Create `src-tauri/src-python/services/draft_timeline.py`; Modify `main.py`, `services/render_pieces.py` (only to share its lengths), `services/live_walks.py`, `route2vdo.py` (keep the cards file found in Task 1), `src-tauri/src/commands/python.rs` (`UTILITY_MODES`), `src/services/sidecar.ts` (`READ_ONLY_MODES`); Test `tests/test_draft_timeline.py`, `tests/test_live_walks.py`

**Interfaces:** Produces `draft(config_path) -> {"success": True, "parts": [...]}`. A part has the fields of a `timeline.json` track plus `state` (`"ready"` or `"estimated"`), `duration`, and `job`: `{kind: "voice"|"walk"|"photo"|"intro"|"overview"|"ending"|"outro", modes: [str]}`. It writes nothing; the app saves the timeline.

- [ ] Failing tests:
  - 5 stops, no media: parts come in the order of `scene_clips`, all `estimated`, lengths equal to `render_pieces`.
  - Each `file_path` equals the name the real render gives (compare with a rendered fixture's `timeline.json`).
  - An existing voice gives its real length; an existing clip is `ready`.
  - Subtitles are the script's sentences, in order, inside the part's length.
  - Switched-off intro, ending or photo clip is not listed.
  - A walk without a video is listed by `live_walks`; a changed voice makes its plan out of date.
- [ ] Implement, run the tests, add the mode to both read-only lists. Time it on the Task 1 copy. Expected: under 5 s.
- [ ] Commit: `feat: a draft of the whole timeline without making media`

---

### Task 4: Drafted clips on the timeline, edits kept

**Files:** Modify `src/features/editor/model.ts`, `src/services/projectfs/timeline.ts`, `src/hooks/useHistory.ts`, `src/hooks/useWorkspace.tsx`; Test `tests/features/editor/model.test.ts`, `loadTimeline.test.ts`, `tests/hooks/useHistory.test.tsx`

**Interfaces:**
- `Segment.state?: "estimated"`; absent means ready. Saved with the project.
- `timelineFromPipeline` uses a part's `duration` when it is `estimated`, without probing the file.
- `useHistory` gains `amend(fn: (value: T) => T)`: applies `fn` to past, present and future and adds no step.
- `useWorkspace` gains `mergeBackground(parts)`: `amend` with `mergeRender`, and marks the project for saving.

- [ ] Failing tests:
  - Estimated to ready: the clip takes the real length and later clips move along.
  - A trimmed, moved, split, muted or recolored clip keeps that after the merge; a deleted one stays deleted.
  - Added titles, music and pictures stay on their clip.
  - `replaceFootage` on an estimated clip: the new picture stays when the voice arrives, and the clip takes the voice's length (`heldLength` follows it).
  - Subtitles the user changed stay; untouched ones take the real times.
  - Edit, `amend`, Undo: the edit is undone and the new length stays.
  - Save and reopen a half-made timeline: the same states.
- [ ] Implement, run the tests.
- [ ] Commit: `feat: drafted clips keep the user's edits when the real ones arrive`

---

### Task 5: The background work

**Files:** Create `src/hooks/useBackgroundWork.ts`; Modify `src/hooks/useStopRegen.ts`, `src/services/stopRegen.ts`, `src/features/editor/EditorView.tsx`, `ExportDialog.tsx`, `services/cli/tts_commands.py`, `main.py` (`--keep-server`); Test `tests/hooks/backgroundWork.test.tsx`, `tests/test_cli_tts_keep_server.py`

**Interfaces:**
- `nextPart(parts, failed): Part | null`, pure. Order: first walk live, voices, subtitles with their voice, walks with real lengths, photo clips, intro, overview, last walk's recording when needed, ending, outro.
- `useBackgroundWork()` returns `{ stage, done, total, paused, pause, resume, failedParts, retry }`.
- `--keep-server` leaves the voice server running after a voice mode. The work stops it once, before photo clips and when it ends or is paused.

Rules: a job the user asks for goes before background jobs. Save before each part. After each part call `draft` again and merge. Compare the script before and after a voice; if it changed, make it again.

- [ ] Failing tests:
  - The order above; nothing runs while paused; Pause lets the current part finish.
  - An edit waits 3 s after the last key, then only that part is remade.
  - A failed part is skipped until `retry` or an edit to it; the others go on.
  - Switching project mid-part: the result is not merged into the new project.
  - A script changed mid-voice is queued again.
  - Out-of-date clips of an old project are not queued (decision 2).
  - A clip whose picture the user replaced gets its voice but not its own video; "Use the generated clip again" queues that video if it was never made.
  - Export waits for the current part, records walks without a video, then exports; background work resumes after.
  - The old Generate screen and the background work never run together.
- [ ] Implement, run the tests.
- [ ] Commit: `feat: voices, walks and clips are made in the background`

---

### Task 6: What the user sees

**Files:** Create `src/features/editor/BackgroundStatus.tsx`; Modify `Preview.tsx`, `TimelinePane.tsx`, `MediaPanel.tsx`, `live/LiveWalks.tsx`, `EditorView.tsx`, `src/locales/{en,ja}`; Test `tests/features/editor/backgroundStatus.test.tsx`, `Preview.test.tsx`

- Timeline bar: stage text, thin progress bar, Pause or Resume (as on board 20).
- Preview of a part not ready: the stop's photo, the walk's map, or the overview's last version, with a small "Generating" label. Nothing more.
- Clip: dashed edge and the approved tooltip until its length is real; "Waiting" or "Generating" on its voice.
- A failed part: "Could not generate this" with Try again.
- No `<video>` or `<audio>` is given a file that does not exist yet.

- [ ] Failing tests for each line above, then implement.
- [ ] Extract and compile the texts; check every Japanese text against the approved list.
- [ ] Commit: `feat: the editor shows what is being generated`

---

### Task 7: How the ending starts

Python already reads `settings.finale_shrink_without_voice` (`storyboard.finale`); only the switch in the app is missing.

**Files:** Modify `src/components/ui/settings/VideoLookSettings.tsx`, `src/types/index.ts`, `src/locales/{en,ja}`; Test `tests/components/endingStart.test.tsx`, `tests/test_draft_timeline.py`

Words (proposed, not approved): "Ending starts from" エンディングの始まり方; "Last walk's map" 最後の区間の地図; "Last stop's photo" 最後の地点の写真; "Only when the last stop has no narration. With narration it always starts from the photo." 最後の地点にナレーションがない場合だけ選べます。ナレーションがある場合は、いつも写真から始まります。

- [ ] Failing tests: the choice is saved as `finale_shrink_without_voice`; never chosen means the key is absent and the ending is as today; with "photo" the last walk's recording is not in the list of jobs.
- [ ] Implement under "Whole route before the outro", run the tests.
- [ ] Commit: `feat: choose how the ending starts`

---

### Task 8: The whole thing, for real

- [ ] App tests, `tsc`, Playwright and the Python suite (in parts, side by side). Expected: no new failures.
- [ ] New 5-stop project made from the Shirahama sample, in the real app, driven without mouse or keyboard. Expected: whole timeline within 5 s of opening Video; first walk plays within 60 s; a walk with a changed voice ready within 6 s after the voice (about 25 s the first time).
- [ ] During that run: trim, delete, swap a picture before and after its clip is made, retype a script, Pause, Resume, close and reopen. Export, and compare the video's length and order with the timeline.
- [ ] Update `CODEMAP.md`, `pymap/` and `.agents/CLAUDE.md`. One final reviewer on the whole branch. Commit: `docs: the timeline from the start`
