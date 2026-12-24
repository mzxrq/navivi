# Export video, truthful progress and named lanes (live timeline, pull request 4 of 4)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One **Export video** button makes the video from any screen and shows an honest time and percentage; every lane has an icon and can be hidden or muted; the old "generate first" screens are gone.

**Architecture:** Python adds to each background job how long it takes on this PC. One small module in the app turns those seconds into percent and time left, and the export window and the editor's bar both use it. The export window takes over what the old render screen still did for page-layout projects, and then the old screen is deleted.

**Tech Stack:** Python pipeline, React 19 + TypeScript, Tauri v2, Vitest, pytest, Playwright. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-22-live-timeline-design.md` (Export, build order 4); lanes as on board 22.

## Decisions (approved by the user, 2026-12-24)

1. **Create video on the map becomes Export video.** It opens Video with the export window on top. There is one export window, not two.
2. **The old render screen goes completely**, with its review step, log panel, "Redo in the background", "Resume Generation" and the Quick export setting. What only it could do moves:
   - tick what to make again -> new **Regenerate parts** window in Video
   - Lock all narration audio -> the same window
   - "Misread a word?" -> the window that lists a voice's sentences
   - stops without narration -> a note in the export window
   - Fast render and Sharpen photos are already in Settings
3. **Regenerate parts keeps the current version until the new one is ready.** Today the files are deleted first, so a failure leaves a hole.
4. **Page-layout projects are still made in one go**, now inside the export window. Playing them live is not part of this.
5. **A hidden Video lane exports a black picture** with the sound kept, so nothing after it moves.

## Global Constraints

- Percent and time left come from this PC's measured times (`services/render_timings.py`); the shown percent never goes down and never reaches 100 before the file exists.
- One background job at a time. Export waits for the current part, then takes over.
- Hidden and muted lanes stay in the list, faded, and are left out of the export. Deleting a lane works as today.
- UI words only from the table below, or ones that exist. Changing a msgid carries its Japanese over.
- Icons via `icons.tsx`. Every icon-only button has a `Tip` and an `aria-label`. Corner radius and spacing as board 22.
- Notes go to `.agents/CODEMAP.md` and `.agents/pymap/`. No golden file changes. `src-tauri/Cargo.toml` stays out of commits.

## New words

| English | Japanese |
|---|---|
| Exporting this video takes about {time} (approved) | この動画の書き出しには約{time}かかります |
| Lanes: Subtitles, Titles, Custom, Cards, Video, Voice, Added audio, Music (approved) | 字幕、タイトル、カスタム、カード、動画、音声、追加した音声、音楽 |
| Hide {name} / Show {name} | {name}を非表示 / {name}を表示 |
| Mute {name} / Unmute {name} | {name}をミュート / {name}のミュートを解除 |
| Hidden and muted lanes are left out of the video. | 非表示・ミュートのレーンは動画に含まれません。 |
| Regenerate parts | パーツを再生成 |
| Choose what to make again. The current version stays until the new one is ready. | 作り直すものを選んでください。新しいものができるまで、今のものが残ります。 |
| This project is made in one go when you export it. | このプロジェクトは、書き出すときにまとめて作成されます。 |

## Review Focus

1. Export pressed on the map before Video was ever opened: the parts are listed, made and exported; the button is not dead (Tasks 4, 6).
2. A walk's voice comes in longer than guessed, so its walk is made twice: the percent stands still rather than going back, and the time left grows (Task 2).
3. A PC that has never made anything: the time is a rough guess, says so, and never shows 0 or NaN (Tasks 1, 2).
4. An older project with lanes deleted, or saved by a newer version with lanes hidden: it opens and exports as before (Task 7).
5. Stop pressed at any moment, also during a page-layout run: nothing goes on in the background, and Export works again (Tasks 4, 5).

---

### Task 1: How long each part takes

**Files:** Modify `services/draft_timeline.py`, `services/render_estimate.py`, `services/render_timings.py`, `services/cli/draft_commands.py`, `main.py`, `services/vdoprocessing/route2vdo.py` (`_plan_live`); Test `tests/test_draft_timeline.py`, `tests/test_render_estimate.py`

**Interfaces:** Produces, in the reply of `draft_timeline` and `make`:
- each job: `seconds: float` (for a ready job, what making it again takes)
- `record_seconds: {"<walk number>": float}` for every walk
- `export_rates: {"720p"|"1080p"|"1440p"|"4k": float}`, seconds per second of video
- `measured: bool`, whether this PC has timed every kind that is not ready
- `make <job> --force`: ignores every kept take, clip and recording of that job

- [ ] Failing tests: a job's seconds are its pieces' measured rate × units plus the measured time around them; an unmeasured kind uses the reference rate scaled by the speed test, is above 0 and sets `measured` false; an unmeasured export size is the measured one scaled by pixels; the overview's script and the sub course have a time too.
- [ ] Failing tests for `--force`: a voice bypasses the kept sentences and the take cache but keeps locked sentences and locked stops; a photo clip that is current is made again; a walk's old recording no longer counts as current.
- [ ] Implement. Live walks are timed as their own kind `live` (they are not timed today). `make` times what it does around its pieces as `stage|job:<kind>`, the way `StageRecorder` does.
- [ ] `python -m pytest tests/test_draft_timeline.py tests/test_render_estimate.py tests/test_render_timings.py -q` and `python -m ruff check .` Expected: pass.
- [ ] The listing must not get slower: time it on the Shirahama copy before and after. Expected: under 0.3 s more.
- [ ] Commit: `feat: every part of the timeline knows how long it takes on this PC`

### Task 2: One truthful progress

**Files:** Create `src/services/progress.ts`; Modify `src/services/background.ts` (`Job.seconds`), `src/hooks/useBackgroundWork.ts`, `src/features/editor/BackgroundStatus.tsx`; Test `tests/services/progress.test.ts`, `tests/hooks/backgroundWork.test.tsx`

**Interfaces:** Produces
```ts
export type Step = { id: string; seconds: number };
export type Running = { id: string; elapsed: number; share?: number }; // share: 0-1 when the step counts for itself
/** `done`: what the finished steps were expected to take and took. */
export function progressOf(done: { expected: number; took: number }, running: Running | null, left: Step[]): { percent: number; left: number };
```
`useBackground()` gains `progress: { percent: number; left: number } | null`.

- [ ] Failing tests: steps of 10, 30 and 60 s with the first done give 10 %; a running step without a share counts by elapsed time and stops at 95 % of its part; with a share it uses that; time left follows the pace of the finished steps, kept between 0.5 and 3 times; no steps, or 0 seconds, give no NaN; never over 99.
- [ ] Failing test in the hook: when a finished voice puts a new walk on the list, the shown percent does not go down and the time left goes up.
- [ ] Implement. The bar in the editor shows `progress.percent`; its text stays "Generating walks: 2 of 5".
- [ ] Run both test files. Expected: pass. Commit: `feat: progress counts measured seconds instead of steps`

### Task 3: Regenerate parts

**Files:** Create `src/features/editor/RegenerateDialog.tsx`; Modify `src/services/background.ts`, `src/hooks/useBackgroundWork.ts`, `src/features/editor/EditorView.tsx` (icon button beside Auto edit); Test `tests/features/editor/RegenerateDialog.test.tsx`, `tests/services/background.test.ts`, `tests/hooks/backgroundWork.test.tsx`

**Interfaces:** Produces `regenerateParts(kinds: PartGroup[]): void` with `type PartGroup = "voice" | "walk" | "clip" | "cards"`. Voice = every `voice:*`; walk = `walk`, `record`, `overview`; clip = `clip`; cards = `intro`, `ending`, `outro`.

- [ ] Failing tests: the chosen jobs come back on the list although they are ready, run with `--force`, and leave it once made; one that fails keeps its old file and shows Try again; closing the project and opening it again goes on with the rest; the count is not off by the parts asked for again ("1 of 5", not "6 of 10").
- [ ] The window: the four rows with Select all, how long the chosen ones take, and Lock all narration audio. Voices picked: the subtitles come with them. Not offered for a page-layout project except as one row, "Make everything again", which uses `start_render` with `force` (Task 5).
- [ ] Run the tests. Expected: pass. Commit: `feat: regenerate chosen parts without losing the current ones`

### Task 4: The export window

**Files:** Modify `src/features/editor/ExportDialog.tsx`, `src/hooks/useBackgroundWork.ts` (`finishWork`); Create `src/features/editor/exportPlan.ts`; Test `tests/features/editor/exportPlan.test.ts`, `tests/features/editor/exportWalks.test.tsx` (extend)

**Interfaces:** Consumes Tasks 1 and 2. Produces `exportSteps(left: Job[], walks: { leg: number; recorded: boolean }[], reply: { record_seconds; export_rates }, size: string, length: number): Step[]`, with ids `job id`, `record:<leg>`, `export`.

- [ ] Failing tests for `exportSteps`: only parts still to make, walks without a current recording, then the export; nothing to make leaves the export alone; a bigger size takes longer.
- [ ] Failing tests for the window: before starting it says "Exporting this video takes about {time}", and "Estimating…" while the list is not there yet; it adds the existing "Rough estimate…" line while `measured` is false. While working it shows what is being made with its count, and one percentage from the first part to the finished file (today: 0 % until ffmpeg starts). ffmpeg's own progress is the last step's `share`.
- [ ] Failing tests for its guards: routes still being calculated refuse the export with the existing message, legs without a route give the existing warning, stops without narration are named, hidden or muted lanes are mentioned.
- [ ] Failing test: `finishWork` on a project whose Video was never opened lists and makes the parts.
- [ ] Implement and run. Expected: pass. Commit: `feat: the export shows its time before and one honest percentage while it works`

### Task 5: Page-layout projects in the export window

**Files:** Create `src/services/fullRender.ts` (what is still needed from `useRenderSession.ts`); Modify `src/utils/pipelineLog.ts`, `ExportDialog.tsx`, `Preview.tsx` (empty state); Test `tests/services/fullRender.test.ts`, `tests/utils/pipelineLog.test.ts` (new)

**Interfaces:** Produces `fullRender(dir: string, opts: { force?: boolean; onProgress: (p: { stage: string; share: number; warnings: RenderWarning[] }) => void }): { done: Promise<void>; cancel: () => void }`. `pipelineLog` loses `progress`; it gains `stageShare(state): number` from the current stage's "3/5".

- [ ] Failing tests: the run starts only after the listeners are there; Success, Failed and Cancelled resolve or reject once; the listeners are removed; a missing setup and a missing VC runtime are announced as today; the last error line is the message.
- [ ] Failing test: a page-layout project's steps are the pipeline's stages with the seconds of the `estimate` reply (`gps, narration -> tts, subtitles, photos -> upscale, attractions -> attraction, route, finish -> intro`), then the export.
- [ ] Implement: run, load the new `timeline.json` with the user's edits kept (`loadAfterRender` moves along), then export. Video with nothing in it shows the new sentence for these projects.
- [ ] Try it on a throwaway copy of a page-layout project. Expected: a finished video. Commit: `feat: page-layout projects are made from the export window`

### Task 6: One Export video button

**Files:** Modify `src/hooks/useUI.tsx` (`exportOpen`, `setExportOpen`), `src/features/map/components/Sidebar.tsx`, `EditorView.tsx`; Test `tests/e2e/workflow.spec.ts`, `tests/features/map/components/Sidebar.test.tsx`

- [ ] Failing tests: Export video on the map switches to Video with the window open; without stops it is disabled; closing the window leaves the user in Video; Video's button reads Export video.
- [ ] Implement, run. Expected: pass. Commit: `feat: Export video from the map and from Video`

### Task 7: Lanes with icon, name, hide and mute

**Files:** Modify `src/features/editor/model.ts`, `TimelinePane.tsx`, `Preview.tsx`, `EditorView.tsx` (Restore menu names), `services/vdoprocessing/vdoexporter.py` (`_segment_video_filters`); Test `tests/features/editor/lanes.test.ts`, `src-tauri/src-python/tests/test_export_output.py`

**Interfaces:** Produces `TimelineData.off?: string[]` (lane keys as in `orderedRows`, and `clips:sound` for the footage's own sound), `toggleLane(t, key): TimelineData`, `laneOff(t, key): boolean`. `hidden` keeps its meaning: a deleted lane. Exported tracks gain `blank: true`.

- [ ] Failing tests: for each lane, off leaves its content out of the export and the preview, and its row stays; on again gives the timeline back unchanged; `clips` off exports black pictures of the same length with sound; `clips:sound` off silences only the footage; a merge with newly made parts and Undo keep the choice; an added lane that is deleted takes its `off` entry along and the ones after it move up; old files without `off` export byte for byte as before.
- [ ] Failing Python test: a `blank` clip is black, as long as before, and keeps its sound.
- [ ] Implement the lane heads as on board 22: icon with the name as its tip, eye or speaker (Video has both), trash on hover. `video:1` is Cards, `video:0` and other added ones Custom; a second lane of a kind gets a number. Dragging a head to reorder still works.
- [ ] Take screenshots of the Shirahama copy in light and dark, wide and narrow, and compare them with board 22. Commit: `feat: lanes have icons and can be hidden or muted`

### Task 8: Remove the old screens

**Files:** Delete `src/components/ui/render/` except `RenderWarnings.tsx`, `src/hooks/useRenderSession.ts`, `src/services/renderOptions.ts`, `src/services/assetCleanup.ts`, `GenerateDialog.tsx`, `src/utils/hardwareDetection.ts`, `src/utils/reviewClips.ts`, `src/utils/setAside.ts` and their tests; Modify `App.tsx`, `useUI.tsx`, `TitleBar.tsx`, `UpdateDialog.tsx`, `useWorkspace.tsx`, `StopSidebar.tsx`, `VideoTab.tsx`, `VoicePiecesDialog.tsx`, `.agents/CODEMAP.md`, `.agents/CLAUDE.md`, `docs/agents/frontend-ui.md`

- [ ] First check each file on the list for other users with a search; keep what is still used.
- [ ] Move "Misread a word?" to the sentences window with its words. Failing test first: a fix is saved to the project's or the shared dictionary, and the voices that say the word are made again.
- [ ] Delete. `useUI` loses `isRenderCollapsed`, `isBackgroundRender`, `isBackgroundBusy`, `markedWaypointIds`, `generationSessionInfo`; `isRendering` stays, for a page-layout run.
- [ ] Texts that name the old button or step: "Create video", "after Generate", "Generate the video first", "Resume Generation". Japanese carried over. `npm run extract && npm run compile`.
- [ ] `npx tsc --noEmit`, `npm test`, `npm run -s e2e`. Expected: pass, no unused exports left. Commit: `feat: the old render and review screens are gone`

### Task 9: Checks before the pull request

- [ ] Whole suites: Vitest, Playwright, pytest, ruff, `cargo check`.
- [ ] A real export of a Shirahama copy, twice: once with nothing made, once after changing one stop. Log the shown percent against the clock. Expected on the second run: never more than 10 points off, time shown before within 25 %. If not, say so and find out which part is off.
- [ ] Press Stop during a voice, a walk, a recording, ffmpeg and a page-layout run. Expected: no process left, Export works again.
- [ ] One final reviewer over the whole branch. Fix what is important, list the rest.

## Not in this pull request

Audio objects, the editing tools and media tabs of boards 21 and 22, keyframes, live page layouts. The user manual's pictures of the old screens need new ones afterwards.
