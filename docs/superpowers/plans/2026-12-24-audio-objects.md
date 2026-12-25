# Audio objects Implementation Plan (one editor, step 3 of 6, pull request 1 of 2)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every narration and every added video's own sound becomes an audio object that can be selected, moved, trimmed, split, unlinked and deleted without changing its clip.

**Architecture:** `Sound` grows into the object and `Segment` loses all its audio fields. One function, `placedSounds`, says where each sound plays; preview, timeline and export all use it. Old timelines are converted by one function that holds the old rules. The export gets every voice and sound in the `sounds` list it can already mix; music keeps its own path.

**Tech Stack:** React 19 + TypeScript, Vitest, Playwright, Lingui; Python + ffmpeg for the exporter. No new dependency, no Rust change.

**Spec:** `docs/superpowers/specs/2026-12-24-audio-objects-design.md` (approved 2026-12-24). Sentences and several songs are pull request 2.

## Decisions for the user

1. **Changing a clip's speed or typing its trim makes it exactly as long as its picture.** Today a clip can't be shorter than its voice: the last picture freezes until the voice ends. From now on the voice may run on over the next clip. "Fit to narration" still matches the picture to the voice. Dragging a clip's edge moves that edge with the pointer, frozen part included. Clips nobody touched keep today's rule.
2. **Deleting the first part of a split clip also asks about the audio.** Today its voice moves to the next part by itself, which is hard to predict.
3. **A narration you delete stays deleted.** Today the next render puts it back.
4. **An added video's own sound stays with its picture:** trimming or speeding up the clip does the same to its sound, as today, until you move, trim or unlink the sound. Voices always keep their natural speed.
5. **The version of an old project is saved at the first save, not on opening.** Only 30 versions are kept, and just looking at projects should not use them up.
6. **Exported voices land closer to their place.** In a test with 40 short clips, voices came 0.02 to 0.12 s late, and up to 1.3 s in a player that ignores time stamps. Added sounds slipped by up to 1.2 s. With this change all are exact. So an old project's export has the same sounds at the planned times, but is not the same file bit for bit.

## Global Constraints

- "Moving audio never moves or stretches a video clip. It may start before its clip and run past the clip's end."
- "A new voice sets the length of its linked clip, as today (the voice plus 0.5 s). Once the user changes that length, or moves or unlinks the voice, the clip keeps its length."
- "Kept audio becomes unlinked and stays at the same second of the video, together with its subtitles." "One undo brings everything back."
- "If a longer voice now reaches the next voice, both stay where they are and the overlap is marked red. Nothing moves by itself."
- "`timeline.json` files made before this still export, and so does a full render without the editor." Python keeps writing the file as now.
- Typed times are exact to 0.01 s. Muted sounds and sounds on a lane that is off are left out of the export.
- Page-layout projects behave as before. No golden file changes.
- Words only from the table below, the spec, or ones that exist. Notes go to `.agents/CODEMAP.md`, `docs/agents/legs-and-attractions.md` and `.agents/pymap/`, not into code.

## New words

| English | Japanese | Where |
|---|---|---|
| {n} clips have audio linked to them. | {n}個のクリップに音声がリンクされています。 | The question, for several clips |
| Delete the clips only | クリップだけ削除 | The question, for several clips |
| This voice runs into the next one | 次の音声と重なっています | Tip on a red voice |
| Before the audio update | 音声アップデート前 | Name of the saved version |

Approved already (spec): Delete the audio too?, This clip has audio linked to it., Delete both, Delete the clip only.

## Review Focus

- A voice arrives, or a render finishes, while a sound is dragged or after its clip was deleted: nothing jumps, nothing comes back. (Task 4)
- An old project with a split clip whose voice runs over the parts, or the overview voice that starts on the intro: every clip and voice at the same second after conversion. (Task 2)
- One damaged or missing voice file: the other voices are still in the export, and a warning names the file. (Task 1)
- A voice moved before second 0, or kept after the end of the video: it stops at 0, and what is past the end is not exported. (Tasks 2, 3)
- A version saved before this change is restored: it is converted too. (Task 2)

Between Tasks 2 and 5 `tsc` reports the callers that are not moved yet. It is clean again at the end of Task 5; run the named test files until then.

---

### Task 1: The exporter plays one list exactly

**Files:** Modify `src-tauri/src-python/services/vdoprocessing/vdoexporter.py` (`_mix_unlinked_audio`). Test: `src-tauri/src-python/tests/test_export_sounds.py` (new; needs ffmpeg).

**Interfaces — Produces:** a `sounds` item is `{path, start, trimIn, length, volume, speed?, role?}`. `length` is seconds on the timeline, so `length * speed` seconds of the file are read. `role: "voice"` warns with code `voice`, anything else with `sound`.

- [ ] **Step 1: Failing tests** with generated clips (160×90) and beeps, finding each beep's onset after decoding with `aresample=async=1:first_pts=0` and again without it:
  - `test_sounds_stay_on_time_over_many_clips`: 20 clips of 1.3 s, one beep per clip: every onset within 0.03 s of its `start`, decoded both ways.
  - `test_a_sound_plays_at_its_speed`: a beep 2 s into a file, `speed: 2`, `start: 1`: heard at 2 s.
  - `test_a_damaged_voice_leaves_the_others`: three voices, the middle one a text file named `.wav`: two are heard and one `voice` warning names the file.
- [ ] **Step 2:** `python -m pytest -o addopts="" -p no:cacheprovider tests/test_export_sounds.py -q`. Expected: 3 failed.
- [ ] **Step 3: Implement.** The joined video's own sound goes through `aresample=async=1:first_pts=0` before `amix` (its samples run ahead of its time stamps at every join). Apply `_tempo_filters(speed)` after `atrim`. Leave out files where `_first_codec(path, "a")` is empty, with the same warning as a missing file.
- [ ] **Step 4:** The same command, then `tests/test_user_videos.py tests/test_export_raw_footage.py tests/test_overview_voice_over_intro.py`. Expected: all pass.
- [ ] **Step 5: Commit** `fix: added sounds and free voices stay on time in long exports`.

### Task 2: The object, conversion and saving

**Files:** Create `src/features/editor/oldTimeline.ts`. Modify `src/features/editor/model.ts`, `src/services/versionHistory.ts`. Test: `tests/features/editor/oldTimeline.test.ts` (new), `model.test.ts`, `loadTimeline.test.ts`.

**Interfaces — Produces (`model.ts`):**

```ts
interface Sound {
  id: string; path: string; label: string; track: number; // track < 0 = the voice lane
  trimIn: number; length: number; duration: number; volume: number;
  start?: number;                       // timeline seconds; absent while linked
  link?: { clip: string; at: number };  // seconds from the clip's start, may be negative
  role?: "voice" | "clip";              // absent = added by the user
  muted?: boolean;
  speed?: number;
  follows?: true;                       // a clip's own sound: trimIn, length and speed come from the clip
  subtitleFile?: string;                // voice
  voiceStart?: number;                  // where the render put an unlinked voice
}
interface PlacedSound extends Sound { globalStart: number } // follows already worked out
```

- `Segment` loses `audio, audioDuration, audioOffset, audioStart, subtitleFile, extraAudio, extraVolume, volume, muted, voiceStart` and gains `ownLength?: true`: no voice sets its length any more. `heldLength` keeps its meaning; `cont` stays, only to put a render's titles on the right part of a split clip. `voice: "estimated"` stays.
- `SubtitleCue` has either `segmentId` (seconds from the clip's start) or `voice` (a sound's id, seconds of the **file**, so trimming or splitting never retimes it). `unlinked` goes away.
- `clipLength(t, seg)` = the longest of its trimmed picture, `heldLength` and, without `ownLength`, `at + length + 0.5` of its linked voices. `layout(t)` keeps its shape without `free`.
- `placedSounds(t, placed): PlacedSound[]`, `voiceOf(t, clipId): Sound | undefined` (the first linked voice), `placedCues` for both kinds of cue, `EDITOR_VERSION = 2`.

**Produces (`oldTimeline.ts`):** `isOldTimeline(t): boolean` (a clip has `audioOffset`), `fromOldTimeline(old): TimelineData`. The old layout and split rules (`runEnd`, `isPieceOf`, the old length rule) move here and nothing else uses them.

- [ ] **Step 1: Failing tests.** `sameSound(old)` compares, for the old rules (kept in the test's helper as `oldSounds`) and `toManifest(fromOldTimeline(old))`, the sorted list of path, start, trimIn, length, volume and speed, plus every clip's `duration` and every subtitle's start and end, each within 0.001 s. Cases: linked voice; `audioOffset` 1.2; unlinked voice; muted voice; voice lane off; clip trimmed shorter than its voice; speed 1.5 with own sound at volume 0.5; clip split in three with the voice over all parts and a silent clip between them; split parts too short for the voice; replaced footage with `heldLength`; overview voice that starts on the intro. Also:
  - a voice at its rendered offset leaves `ownLength` unset; one the user had moved (`audioOffset` differs from `gen`'s first value) and one on a split clip set it;
  - subtitles follow their voice, `unlinked` ones stay on the clip; both keep id, style and track;
  - `timelineFromEditorState` converts version 1 and reads version 2 back unchanged; a restored old version is converted;
  - `toManifest` writes no `audio_path`, `extra_audio_path` or `unlinked_audio`; a sound that starts after the end of the video is not in `sounds`;
  - `timelineFromPipeline` makes linked voices, an unlinked one from `audio_start`, and a `clip` sound that follows from `extra_audio_path` (volume 0.5 when none is given).
- [ ] **Step 2:** `npx vitest run tests/features/editor/oldTimeline.test.ts tests/features/editor/model.test.ts tests/features/editor/loadTimeline.test.ts`. Expected: the new tests fail.
- [ ] **Step 3: Implement.** Conversion takes every clip's length from the old layout, sets `heldLength` where that is longer than the picture and the clip gets `ownLength`, and `at` or `start` from the old narration start. Existing sounds are kept as they are. `carryOverLooks` carries volume and mute from voice to voice.
- [ ] **Step 4:** The same command. Expected: pass, apart from tests of functions that Tasks 3 and 4 rewrite; list those in the ledger.
- [ ] **Step 5: Commit** `feat: audio is its own object, and old timelines are converted`.

### Task 3: Editing sounds and clips

**Files:** Create `src/features/editor/audio.ts` (the sound functions of `model.ts` move here). Modify `model.ts`. Test: `tests/features/editor/audio.test.ts` (new), `model.test.ts`, `speed.test.ts`.

**Interfaces — Consumes:** Task 2. **Produces:**

```ts
moveSound(t, id, start): TimelineData                    // stays linked; 0 or later
trimSound(t, id, edge: "start" | "end", time): TimelineData
splitSound(t, id, time): TimelineData | null
unlinkSound(t, id): TimelineData
linkSound(t, id): TimelineData                           // to the clip under its start
removeSound(t, id): TimelineData
linkedSounds(t, clipIds: string[]): Sound[]
removeClips(t, ids: string[], audio: "delete" | "keep"): TimelineData
resizeClip(t, id, edge: "in" | "out", dt): TimelineData  // dragging: the edge follows the pointer
editClip(t, id, patch: { trimIn?; trimOut?; speed? }): TimelineData // exactly as long as its picture
overlappingVoices(sounds: PlacedSound[]): Set<string>    // the earlier voice of each overlapping pair
```

- [ ] **Step 1: Failing tests**, one rule each: moving, trimming, splitting, unlinking, duplicating or removing a voice leaves every clip's start and length alone; a linked voice goes with its clip on reorder and when an earlier clip gets shorter, an unlinked one stays; `at` may be negative but the voice never starts before 0; a voice may run past its clip's end; subtitles follow a moved voice and go to the part of a split voice that says them; splitting a clip keeps the voice on the first part and all lengths, and gives each part its own part of a following sound; `editClip` with speed 0.5 and 2 on a clip shorter than its voice gives picture length; `resizeClip` moves the edge by exactly `dt`, first through the frozen part; a following sound stays in step with the picture and stops following once it is moved or trimmed; `removeClips` with "keep" leaves voice and subtitles at the same second and with "delete" takes both, for one clip, several clips and a split part; unlinked audio survives "delete"; cutting a clip's voice into the next one marks only the earlier; touching voices are not overlapping.
- [ ] **Step 2:** `npx vitest run tests/features/editor/audio.test.ts`. Expected: fail, no such functions.
- [ ] **Step 3: Implement.** One private `keepLength(t, clipId)` fixes the present length (`ownLength`, and `heldLength` where it is longer than the picture); every edit of a linked voice goes through it. `insertFootage` and `replaceFootage` add a following `clip` sound when `Footage.sound` is true, on the first audio layer free at that time; replacing removes the old picture's following sound and leaves the narration. Remove `moveVoice`, `unlinkAudio`, `linkAudio`, `withVoiceInSync`, `followVoice`, `removeClip`, `narrationStart`, `isUnlinked`. `setCuesLinked` changes a cue between the two kinds without moving it.
- [ ] **Step 4:** All tests in `tests/features/editor/{audio,model,speed,oldTimeline}.test.ts` pass, except those of Task 4.
- [ ] **Step 5: Commit** `feat: move, trim, split and unlink audio without changing the clip`.

### Task 4: New voices from drafts, renders and Regenerate

**Files:** Modify `model.ts` (`mergeRender`, `mergeDraft`, `userEdit`), `src/services/stopRegen.ts`. Test: `mergeDraft.test.ts`, `model.test.ts`, `tests/services/stopRegen.test.ts`.

**Interfaces — Consumes:** Tasks 2 and 3. **Produces:** `withNewVoice(t, ids: string[], file: { path; duration; subtitleFile? }, lines?: TimedText[]): TimelineData` in `audio.ts`, the only place a voice's file is changed; `clipFiles(t, seg)` in `stopRegen.ts`, a clip with its linked voice's path, for `stopIndexOf`, `narrationOf` and `regenTargetOf`.

- [ ] **Step 1: Failing tests:**
  - a voice made again keeps start, `at`, volume, mute and link; an untrimmed one takes the new length, a trimmed one keeps its trim inside the new file, and the last part of a split one grows with the file;
  - a clip nobody touched gets longer with its new voice; one with `ownLength` does not, also when its first voice arrives after the user changed its speed;
  - a voice is matched by its file name (`keyer`), so an unlinked voice, or one kept after its clip was deleted, gets its new recording;
  - a voice or clip sound the user deleted does not come back from a draft or a render, and a clip deleted with its audio brings neither back; replacing a clip's picture does not count as deleting its sound;
  - a stop deleted on the map takes its clip and linked audio away, unlinked audio stays; an unlinked voice still at `voiceStart` goes with it;
  - unlinked audio goes along with the clip under it when a draft changes lengths before it; an unlinked voice still at `voiceStart` takes the render's new start;
  - the existing `mergeDraft` cases (no change returns the same object, subtitles the user worded, titles) still hold.
- [ ] **Step 2:** `npx vitest run tests/features/editor/mergeDraft.test.ts tests/services/stopRegen.test.ts tests/features/editor/model.test.ts`. Expected: the new tests fail.
- [ ] **Step 3: Implement.** `userEdit` notes deleted sounds in `removed` as `sound:<file key>`. `gen` keeps its value, so an old project does not count as changed.
- [ ] **Step 4:** The same command, then `tests/hooks/useWorkspace.background.test.tsx`. Expected: pass.
- [ ] **Step 5: Commit** `feat: a new voice keeps its place, volume and link`.

### Task 5: Timeline, preview and Selected panel

**Files:** Modify `TimelinePane.tsx`, `Preview.tsx`, `Inspector.tsx`, `EditorView.tsx`, `ExportDialog.tsx`, `LaneHead.tsx`, `src/utils/projectCsv.ts`, `src/services/projectfs/timeline.ts`. Test: `Preview.test.tsx`, `lanes.test.ts`, new `soundPanel.test.tsx`.

**Interfaces — Consumes:** Tasks 2 to 4.

- [ ] **Step 1: Failing tests:** the preview plays every placed sound from one path at `trimIn + (time - globalStart) * speed`, two voices at once, none that is muted, off or outside its time; the panel of a voice shows Linked to clip, Starts after or Starts at, Volume, Apply this volume to all clips, Mute, Duplicate and Remove, and that of a clip's own sound shows Original sound; a clip's panel has no narration section; changing speed in the panel calls `editClip`; pressing a voice selects it, not its clip.
- [ ] **Step 2:** `npx vitest run tests/features/editor/Preview.test.tsx tests/features/editor/lanes.test.ts tests/features/editor/soundPanel.test.tsx`. Expected: fail.
- [ ] **Step 3: Implement.** One `soundBlocks` draws all audio: voices green, unlinked ones amber with the icon, own and added sound blue, overlapping voices with a red ring and the tip; a selected one gets the solid ring of the other lanes. Voices get the trim edges sounds have. `syncSounds` replaces the voice, extra and free players; a sound's element is made 3 s before it starts, so it does not start late. The clip menu's narration items move to a menu on the voice: Split at the playhead, Mute, Link or Unlink, Make again and Choose sentences where the voice belongs to a stop, the intro or the overview, Remove. M mutes a selected sound, or the voice of a selected clip.
- [ ] **Step 4:** `npm run typecheck` is clean and all of `npm test` passes.
- [ ] **Step 5: Commit** `feat: voices are selected, moved and set on their own`.

### Task 6: The question, sound of added videos, the saved version

**Files:** Create `src/features/editor/DeleteAudioDialog.tsx`. Modify `EditorView.tsx`, `LaneHead.tsx`, `src/services/projectfs/timeline.ts`, `src/hooks/useWorkspace.tsx`, both `messages.po`. Test: `tests/features/editor/deleteAudioDialog.test.tsx` (new), `tests/hooks/useWorkspace.background.test.tsx`, `loadTimeline.test.ts`.

**Interfaces — Consumes:** `linkedSounds`, `removeClips`, `isOldTimeline`. **Produces:** `hasSound(url): Promise<boolean>` in `projectfs/timeline.ts`; `loadTimelineData` returns `{ timeline, old? }`, where `old` is the timeline as it was in the file.

- [ ] **Step 1: Failing tests:** Del, the menu, the panel's Remove and deleting the whole Video lane ask once when any clip has linked audio, and not at all when none has; each answer does what it says; Cancel and Escape change nothing; one undo restores clip, voice and subtitles. Saving a converted project first saves one version named "Before the audio update" holding `old`; a second save adds none; if that version can't be saved, the project is not saved and the user sees the existing save error. A video without sound gets no sound block.
- [ ] **Step 2:** Run the three files. Expected: fail.
- [ ] **Step 3: Implement.** The dialog uses `Dialog` and `dialogButton`; focus starts on Cancel. `hasSound` loads the video muted with `crossOrigin` and reads `captureStream().getAudioTracks().length` once data is there (checked in Edge, H.264 and HEVC); after 8 s or on an error it answers yes, because the exporter leaves out what has no sound. Then `npm run extract`, fill in the Japanese, `npm run compile`.
- [ ] **Step 4:** `npm test` and `npm run typecheck`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: ask before deleting a clip's audio, and added videos bring their sound`.

### Task 7: Proof and notes

**Files:** Modify `tests/e2e/workflow.spec.ts`, `.agents/CODEMAP.md`, `docs/agents/legs-and-attractions.md`, `.agents/pymap/services/vdoprocessing/vdoexporter.md`.

- [ ] **Step 1: Real projects.** With copies only: convert each edited `timeline.json` in the workspaces folder (11 today, 184 clips, 151 voices) and compare it with the old rules as in Task 2. Expected: no difference. The script stays out of the repository.
- [ ] **Step 2: One real export.** Export a copy of the Shirahama project with the old and the new file. For every voice, cut its part out of both videos and compare: each is found at its planned time within 0.03 s in the new one, with the same loudness within 0.5 dB.
- [ ] **Step 3: Browser test:** split a clip, move its voice, delete the clip and keep the audio, undo; look at the lanes and the panel in light and dark, English and Japanese, 1440 × 900 and 1000 × 600.
- [ ] **Step 4:** Update the notes. Run `npm test`, `npm run typecheck`, `npm run build`, `npm run e2e`, the full Python suite and `python -m ruff check .`. Expected: all pass (six Python tests fail on this PC only, listed in the ledger).
- [ ] **Step 5: Commit** `docs: audio objects`, then the final review.

**Not in this pull request:** sentences, several songs, fades, magic cut, volume keyframes, cut and copy. **For the user to check by ear:** one finished export.
