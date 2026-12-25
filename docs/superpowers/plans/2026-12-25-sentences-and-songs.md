# Sentences and Songs Implementation Plan (one editor, step 3 of 6, pull request 2 of 2)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One sentence of a voice can be selected, moved and made again on its own, and a video can have several songs.

**Architecture:** A voice stays one `Sound` that knows where its sentences are in its file. Only when a sentence is moved is the voice cut around it, into parts of the same file that share a `group`; nothing is re-encoded. Music becomes ordinary `Sound`s with role `music`, so `MusicBed` and its own editing code go away. The export keeps music apart, because it dips under the voices.

**Tech Stack:** React 19 + TypeScript, Vitest, Playwright, Lingui; Python + ffmpeg. No new dependency, no Rust change.

**Spec:** `docs/superpowers/specs/2026-12-24-audio-objects-design.md` (approved 2026-12-24); look: board 22b. Builds on pull request #127; merge that first.

## Decisions for the user

1. **Sentence starts are exact for voices made from now on.** For older voices they are found from the pauses. Measured on 9 real voices with 22 known starts: 19 within 0.05 s, 3 at a wrong pause (1.6 to 1.9 s off). A cut is always in a pause, so no word is cut. Regenerating the voice makes its starts exact. If the starts can't be told apart, the voice stays one piece.
2. **The first click selects the whole voice, the second click one sentence** (board 22b). Dragging moves what is selected. The arrow keys move a selected sentence by 0.1 s.
3. **A moved sentence stops at the voice before and after it.** The silence around it is not moved, so it can go right up to its neighbor.
4. **Short sentences are recorded together,** so Regenerate on one of them also makes the ones recorded with it again. The panel says so before you press it.
5. **A second song starts at the playhead** and plays until the next song, or to the end. The song that played there stops there. With the playhead at 0:00 it replaces the first one, as today.
6. **Songs don't overlap.** A dragged song stops at the next one. A song shorter than its length repeats, as today.
7. **Removing a part of the music really removes it.** Today it is only muted. Muted parts in old projects stay, as muted songs.

## Global Constraints

- "Sentences never overlap: a dragged sentence stops at the next one." "A subtitle follows its sentence, unless that subtitle was unlinked." "Typed times are exact to 0.01 s."
- "Position, volume, mute and link stay. If only some sentences were voiced again, the others are untouched." "If the number of sentences changed, sentences with the same text keep their place and new ones follow the one before."
- "Music added from the toolbar still covers the whole video and keeps covering it when the video gets longer, until someone changes its start or end."
- "a voice nobody has touched sounds exactly as before"; an old project sounds the same after it is opened and saved. `timeline.json` files made before this still export, and so does a full render without the editor.
- Page-layout projects behave as before. No golden file changes.
- Words only from the table below, the spec, board 22, or ones that exist. Notes go to `.agents/CODEMAP.md` and `.agents/pymap/`, not into code.

## Words

Approved with board 22: Whole voice ボイス全体 · {n} s earlier / later {n}秒早く / 遅く · In its place 元の位置 · Its subtitle moves with it. 字幕も一緒に動きます。 · Whole video 動画全体

New:

| English | Japanese | Where |
|---|---|---|
| Sentences | 文 | Heading of the list in a voice's panel |
| These sentences were recorded together. | これらの文はまとめて録音されています。 | Under Regenerate, when it makes more than one |
| Songs | 曲 | Heading of the list when nothing is selected |

## Review Focus

- A voice is remade while one of its sentences is moved, and the script gained, lost or reordered a sentence: moved ones keep their place, no sentence is said twice or missing. (Task 5)
- A project with music saved before this, cut into parts with different volumes, one muted, the video now longer: same sound in the preview and the export. (Tasks 1, 2)
- A render or draft arrives in a project with songs: they stay, once each, also when nothing else was edited. (Task 2)
- The same sentence twice in one voice, a script without a full stop, English with "Mt." and "3.5 km": the right number of sentences, or one piece. (Task 4)
- A moved sentence at 0:00, at the end of the video, or with no room between its neighbors: it stops, and nothing is lost. (Task 5)

Between Tasks 2 and 3 `tsc` reports the music callers that are not moved yet; run the named test files until then.

---

### Task 1: The exporter plays several songs

**Files:** Modify `src-tauri/src-python/services/vdoprocessing/vdoexporter.py` (the music part of `_finish_timeline_output`), `src-tauri/src-python/services/vdoprocessing/videopipeline/pipeline.py:460` (paths of a list). Test: `src-tauri/src-python/tests/test_export_songs.py` (new, needs ffmpeg).

**Interfaces — Produces:** `timeline["music"]` is a list of `{path, start, trimIn, length, volume, duck?}`, or the old single object, or null. `VideoExporter._songs(music, total: float) -> list[dict]` turns either into the list; `VideoExporter._mix_songs(ffmpeg_cmd, songs, output_path, tmp_dir) -> None`.

- [ ] **Step 1: Write the failing tests.** Tones of 440 and 880 Hz as songs over a 6 s clip; loudness per half second from the exported file.
  - `test_two_songs_each_at_their_own_time`: 440 at 0–2, 880 at 3–5 → each only there, silence between.
  - `test_a_short_song_repeats`: a 1 s file with `length: 4` is heard for 4 s; `trimIn: 0.5` starts half a second into it.
  - `test_the_old_music_still_exports`: the old object with `parts` (0.5, 0, 0.25) and the same as a list give levels within 0.1 dB in every half second, also when the last part ends before the video does.
  - `test_only_songs_that_should_dip_do`: a voice at 2–3 s, one song with `duck` and one without: only the first gets quieter there.
  - `test_a_missing_song_leaves_the_others`: one path missing → the other is heard, one warning `{"code": "music", "detail": <name>}`.
- [ ] **Step 2: Run** `python -m pytest -q -o addopts="" tests/test_export_songs.py`. Expected: all fail, except the old object's own export.
- [ ] **Step 3: Implement.** One ffmpeg command: each song `-stream_loop -1`, `atrim=start:duration`, `asetpts`, `volume`, `adelay=…:all=1`; those with `duck` mixed and put through `sidechaincompress=tuning.MUSIC_DUCK_COMPRESSOR`, then all mixed with `normalize=0`. In batches of `_MIX_AT_ONCE`. The old object: its last part, or the whole bed, runs to `total`; `trimIn = start`.
- [ ] **Step 4: Run** the file and `tests/test_export_sounds.py`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: the export can play several songs`.

### Task 2: Songs are sounds

**Files:** Modify `src/features/editor/model.ts`, `audio.ts`, `soundPlayer.ts`, `Preview.tsx`. Test: `tests/features/editor/songs.test.ts` (new), `soundPlayer.test.ts`, `loadTimeline.test.ts`.

**Interfaces — Produces:**
- `Sound.role` gains `"music"`; `Sound.toEnd?: true` (its end is the end of the video), `Sound.duck?: boolean`, `Sound.credit?: string`. `MUSIC_TRACK = -2`; `soundLane` gives `"music"` for the role.
- `isMade(s: Sound): boolean` = role `voice` or `clip`; every place that today asks `s.role` for "the render made it" asks this.
- `songsFromBed(bed: MusicBed, total: number): Sound[]` for old projects, called by `savedEditor`; `TimelineData.music` goes away, `MusicBed` stays only as the old file's type.
- `addSong(t, file: Footage & { credit?: string }, time: number): { timeline: TimelineData; sound: Sound }` (decision 5; volume 0.25, `duck: true`, or those of the song it takes over from).
- `placedSounds` gives a `toEnd` song its length from the video's; a song's `trimIn + length` may pass its `duration`.

- [ ] **Step 1: Write the failing tests.** `songsFromBed`: whole bed → one `toEnd` song; parts → one song each with `trimIn = start % duration`, volume 0 → `muted`, the last `toEnd`. `addSong` at 0, inside a song, before a later song, after the last. Longer video → `toEnd` song longer, a trimmed one not. Moving or trimming a `toEnd` song's end drops `toEnd`; moving its start keeps it. `mergeRender` and `mergeDraft` with two songs, edited and not edited → both there once, never in `removed`. `toManifest`: songs in `music`, not in `sounds`; a muted song or lane left out. The player: `currentTime` wraps at the song's own length.
- [ ] **Step 2: Run** the three files. Expected: FAIL on the missing exports.
- [ ] **Step 3: Implement.** Delete `musicParts`, `splitMusic`, `patchMusicPart`, `removeMusicPart`, `musicVolumeAt` and the preview's music element; `splitSound`, `patchSound` and `removeSound` do their work.
- [ ] **Step 4: Run** `npx vitest run tests/features/editor`. Expected: only tests of the deleted functions fail; move their cases to `songs.test.ts`, then PASS.
- [ ] **Step 5: Commit** `feat: songs are audio objects`.

### Task 3: Songs on the timeline and in the panel

**Files:** Modify `TimelinePane.tsx` (Music lane draws `soundBlocks`, violet), `Inspector.tsx`, `EditorView.tsx`, `MediaPanel.tsx`, `ExportDialog.tsx`, `src/services/projectfs/timeline.ts` (song paths), `src/locales`. Test: `soundPanel.test.tsx`, `loadTimeline.test.ts`.

**Interfaces — Consumes:** Task 2. **Produces:** `limitedStart(t, id, start): number` in `audio.ts`: `start` moved no further than the neighbors on the same lane; used for songs here and sentences in Task 5.

- [ ] **Step 1: Write the failing tests.** A song's block can be dragged and stops at the next song; the panel has Whole video (a switch), Starts at, Length, Play from, Volume, Lower under voice, Mute, Duplicate, Remove; Whole video on → 0:00 to the end, off → same place with its own length. With nothing selected the panel lists all songs and a click selects one. The export window names every song and every credit once.
- [ ] **Step 2: Run** them. Expected: FAIL. **Step 3: Implement.** Selection kind `music` goes away; `sound` covers it. Toolbar Music, "Use as music", the library and a drop on the lane all call `addSong` (a drop at its own time).
- [ ] **Step 4: Run** `npx vitest run`, `npx tsc --noEmit`, extract + Japanese + compile. Expected: clean.
- [ ] **Step 5: Commit** `feat: several songs on the Music lane`.

### Task 4: Where the sentences are

**Files:** Create `src-tauri/src-python/services/tts/sentences.py`. Modify `services/tts/clients.py` (`_join_takes`, `generate_speech`), `services/vdoprocessing/videopipeline/audio_step.py` (`_speak`), `timeline_step.py:540` (the track). Test: `src-tauri/src-python/tests/test_sentences.py` (new).

**Interfaces — Produces:** a track with a voice carries `sentences: [{text, start, end, piece?}]`, seconds of its file; left out when there are fewer than two. `piece` = index in `pieces.json`. `sentences.write(audio_path, pieces: list[tuple[str, float, float]]) -> None` keeps the exact times of the recorded pieces beside the file (`<wav>.sentences.json`, with the file's size and time); `sentences.read(audio_path, script: str) -> list[dict]`.

- [ ] **Step 1: Write the failing tests** with tones and silences as voices: exact piece times are kept to 0.01 s with random gaps between them; two sentences in one piece are divided at the pause nearest to where the text says; a voice without kept times is divided the same way; the same sentence twice; no full stop, or starts that are not in order, or two at one pause → `[]`; "Mt. Fuji is 3.5 km away. Go on." → 2; the wav is newer than its note → the note is not used; `end` is where the speech stops, not the pause.
- [ ] **Step 2: Run** `tests/test_sentences.py`. Expected: FAIL, no module. **Step 3: Implement** with `SENTENCE_END`, `cues.cue_times` and `analyze_pauses`; nothing new listens to the voice. The words shown are the script's; if its number of sentences is not the spoken text's, the spoken text's.
- [ ] **Step 4: Check on real voices** (read only): the 9 voices of decision 1, with this function. Expected: 19 or more of 22 within 0.15 s without kept times, 22 of 22 with them; listing a project takes at most 0.5 s longer.
- [ ] **Step 5: Run** the voice, draft and timeline tests; **commit** `feat: a voice knows where its sentences are`.

### Task 5: Moving one sentence

**Files:** Modify `model.ts` (`Sound.sentences`, `Sound.group`, reading them in `timelineFromPipeline`, both merges), `audio.ts`. Test: `tests/features/editor/sentences.test.ts` (new), `mergeVoices.test.ts`.

**Interfaces — Produces:**
- `Sound.sentences?: { text: string; start: number; end: number; piece?: number }[]` (the same list on every part), `Sound.group?: string`.
- `partsOf(t, id): Sound[]` (the whole voice), `sentencesOn(s: Sound): number[]` (those a part says).
- `moveSentence(t, id, index, start): TimelineData` cuts it out if needed, then moves it, within `limitedStart`; `sentenceShift(t, id, index): number` = seconds from its own place; `resetSentence(t, id, index)` puts it back and joins parts that meet again.
- `moveVoice(t, id, start)`, `patchVoice(t, id, patch)`, `removeVoice(t, id)`, link and unlink: all parts together.
- `withNewVoice` places parts by sentence when both files have them.

- [ ] **Step 1: Write the failing tests.** Moving the middle of three: three parts, the others at the same second, every subtitle with its sentence, an unlinked one not, the clip's length unchanged. Stops at both neighbors, at 0 and at the next voice; no room → unchanged. 0.01 s exact. Reset gives back the very same timeline. Whole voice moves all parts by the same amount. A new recording: same text → place kept; a sentence added in the middle → after the one before it; one gone → its part gone; one part cut inside a sentence keeps its distance from the sentence's start; order changed; without sentences → today's rule. Undo is one step.
- [ ] **Step 2: Run** them. Expected: FAIL. **Step 3: Implement.** A new recording is laid out by sentence: each new sentence goes to the part that said the same text, else to the part of the sentence before it; runs of neighbors become one part.
- [ ] **Step 4: Run** `npx vitest run tests/features/editor`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: one sentence of a voice can be moved`.

### Task 6: Sentences on the timeline and in the panel

**Files:** Modify `TimelinePane.tsx`, `Inspector.tsx`, `EditorView.tsx`, `src/locales`. Test: `soundPanel.test.tsx`, `tests/features/editor/sentencePanel.test.tsx` (new).

**Interfaces — Consumes:** Task 5. **Produces:** the `sound` selection gains `sentence?: number`.

- [ ] **Step 1: Write the failing tests.** The Voice lane shows a block with its words per sentence; first click all, second click one; dragging moves what is selected; arrow keys move a selected sentence by 0.1 s, not the playhead. The panel: Whole voice and each sentence with Listen and its length; Starts with 0.1 s earlier / later, "0.5 s earlier" or "In its place", Reset, a typed time; "Its subtitle moves with it." only when it has one that does; Volume; Regenerate queues `redo` with the right piece and says when more than one is made. Delete on a sentence removes that one. A voice without sentences looks and works as today.
- [ ] **Step 2: Run** them. Expected: FAIL. **Step 3: Implement.** Listen plays the video from the sentence's start to its end. Regenerate reuses `sentencesOf(...).redo`.
- [ ] **Step 4: Run** `npx vitest run`, `npx tsc --noEmit`, extract + Japanese + compile; look at it at 1440 × 900 and 1000 × 600, light and dark, English and Japanese. Expected: clean.
- [ ] **Step 5: Commit** `feat: pick and move a sentence on the Voice lane`.

### Task 7: Proof and notes

- [ ] **Step 1: Real timelines, in memory only:** every project in the workspace, before and after this branch: same voices, sounds, subtitles and music at every second. Expected: 0 differences.
- [ ] **Step 2: A real export** of a throwaway Shirahama copy at 360p, untouched, with one old song: loudness per half second within 0.1 dB of the export from before. Then with one sentence moved 0.5 s and two songs: measured within 0.03 s of the plan.
- [ ] **Step 3: Browser test** `tests/e2e/audio.spec.ts`: move one sentence, reset it, add a second song, save, open again.
- [ ] **Step 4: Notes and checks:** `CODEMAP.md` (Audio), `pymap` for `sentences.py`, `vdoexporter.py`; `npm test`, `npm run typecheck`, `npm run build`, `npm run e2e`, the full Python suite, `python -m ruff check .`. **Commit** `docs: sentences and songs`, then the final review.
