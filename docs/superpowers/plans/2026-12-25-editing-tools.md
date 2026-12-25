# Editing Tools Implementation Plan (one editor, step 4 of 6)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The tools people expect in a video editor: cut, copy and paste, a razor, four transitions, fades and noise reduction for audio, Magic cut, and tidier Add and settings panels.

**Architecture:** Every tool is a function from one `TimelineData` to the next, like the ones in `audio.ts`, so undo, saving and background updates work without new code. A transition is drawn onto the start of the clip that comes in and never changes a length. A cleaned sound is an extra file beside the original. One component per setting is used in both the right-click menu and the Selected panel.

**Tech Stack:** React 19 + TypeScript, Vitest, Playwright, Lingui; Python + ffmpeg. No new dependency, no Rust change.

**Spec:** canvas boards 21 (tools), 22 (Add tabs, title settings) and 23c (order), with the user's answers in `docs/superpowers/specs/2026-12-22-live-timeline-design.md` and `2026-12-24-audio-objects-design.md`. Builds on pull request #129; merge that first.

**Three pull requests**, each usable alone, each merged before the next starts:

| | Tasks | What people get |
|---|---|---|
| 1. Clips | 1 to 5 | Cut, copy, paste, razor, speed in the menu, transitions |
| 2. Sound | 6 to 8 | Fade in and out, noise reduction, Magic cut |
| 3. Panels | 9, 10 | Add tabs with used files marked, title settings in groups |

## Already there

Split at the playhead (S), Duplicate, Reset trim, speed in the panel, a dissolve between clips, volume, mute, link and unlink, Regenerate, full screen. They keep working as they do; this plan only puts them in the new menus.

## Decisions for the user

1. **Every clip can have a transition.** Today the export skips a dissolve that directly follows another one. Three of your real projects have such places (1, 1 and 3 of them); there the skipped dissolve will now show.
2. **A transition never changes the video's length,** as today: the old clip's last picture stays while the new clip starts, and the new voice starts at full volume. "Slide" moves the old picture away to the left.
3. **Paste puts a clip at the nearest join to the playhead,** and anything else at the playhead. A copied clip brings its voice, titles and banners along. Cutting a clip takes its audio too, without asking, because Paste brings it back. Copies stay inside the project they came from.
4. **The razor (B) stays on until B or Esc.** It cuts clips, audio and banners where you click. Titles and subtitles are not cut.
5. **Noise reduction is for your own recordings** (sound of your videos, added audio), not for generated voices or songs. It makes steady noise, such as wind or a fan, about half as loud (measured: 6 dB) and leaves the voice as it was. It can't remove other people talking.
6. **Magic cut shortens pauses longer than 0.6 s to 0.3 s,** both adjustable, in what is selected or in the whole video. It shows how much it will cut before you press the button. In real voices most pauses between sentences are 0.75 to 0.8 s.
   - Your own video: never cut (changed by the user on 2026-12-25: its quiet may be scenery). An added recording is cut, and its gaps close.
   - A stop's photo clip: its sentences move closer and the clip gets shorter by the same time.
   - A walk: its sentences move closer, the walk keeps its length, because cutting it would make the walker jump.
   - The course overview is left out: its cards appear when the voice names them.
7. **"Pop" for banners waits for keyframes** (next step), which brings growing and shrinking to banners. Fade and Slide are there already.

## Global Constraints

- "speed changes only the picture": a clip's speed never changes its narration.
- "magic cut = cut silent gaps". "keyframes should replace things entire tab": no keyframes in this step.
- A project nobody edits looks and sounds as before, except decision 1. Timelines saved before this still open and export. A full render without the editor still works.
- The preview and the export show the same thing. Whatever is new in one is tested in the other.
- Every tool is one undo step. Background updates (`mergeRender`, `mergeDraft`) keep what the user did.
- Toolbar buttons are icon-only with a `Tip`; icons come from `components/ui/icons.tsx`. Smallest window 1000 × 600.
- Page-layout projects behave as before. No golden file changes. Notes go to `.agents/CODEMAP.md` and `.agents/pymap/`.
- Words only from the tables below, boards 21 and 22, or ones that exist.

## Words

Approved with board 22: Not used yet 未使用 · In the video 使用中 · Not shown 表示なし · Subtitle (third title line) サブタイトル

From board 21, Japanese new:

| English | Japanese | Where |
|---|---|---|
| Razor | レーザー | Toolbar, menu |
| Magic cut | マジックカット | Toolbar, menu, window |
| Set speed… | 速度を指定… | Speed menu |
| This does not affect audio narration. | ナレーションの音声には影響しません。 | Under the speeds |
| Fade through black | 黒を挟んでフェード | Transition |
| Wipe | ワイプ | Transition |
| Use between all clips | すべてのクリップ間に使う | Transition |
| Fade in / Fade out | フェードイン / フェードアウト | Audio |
| Noise reduction | ノイズ除去 | Audio |

Not seen before:

| English | Japanese | Where |
|---|---|---|
| Between {a} and {b} | 「{a}」と「{b}」の間 | Under the transitions (board 21, no Japanese yet) |
| Pauses longer than | これより長い間 | Magic cut |
| Shorten to | 短縮後の長さ | Magic cut |
| {n} pauses, {s} s shorter | {n}か所、{s}秒短縮 | Magic cut |
| No long pauses found | 長い間は見つかりませんでした | Magic cut |
| The course overview is left out, because its cards follow the voice. | 全体マップは、カードが音声に合わせて出るため対象外です。 | Magic cut, only when it applies |
| The noise could not be reduced: {error} | ノイズを除去できませんでした：{error} | Message |

## Review Focus

- A transition into or out of a clip that has none of its own picture: a walk playing live, a part still being generated, a hidden Video lane, a clip shorter than the transition. (Tasks 1, 2)
- Paste after the original changed: its clip is deleted, regenerated or in an older state; pasted twice; then a background update arrives. Nothing may be doubled or come back. (Task 4)
- A split, moved, muted or unlinked voice that then gets a fade, or is cut by Magic cut, and is regenerated afterwards: fades stay at its outer ends, no sentence is lost. (Tasks 6, 8)
- The cleaned file is missing (shared project, new PC) or the original was replaced: the original plays, the export makes the cleaned one again. (Task 7)
- Keys in the wrong place: Ctrl+C in a text field copies text, B in a name field types a B, nothing cuts behind an open window. (Tasks 4, 5)

---

# Pull request 1: Clips (branch `feature/editing-tools`)

### Task 1: The export draws four transitions, also in a row

**Files:** Modify `src-tauri/src-python/services/vdoprocessing/vdoexporter.py` (`_crossfade_pair`, `_join_crossfades`). Test: `tests/test_transitions.py` (new, needs ffmpeg), `tests/test_crossfade_sound.py`.

**Interfaces, produces:** a track may have `"transition": "black" | "slide" | "wipe"` beside `fade_into_next_seconds`; absent = fade. `VideoExporter._transition_into(ffmpeg_cmd, before: Path, clip: Path, seconds: float, kind: str | None, tmp_dir, index, target_fps=None) -> Path | None` gives `clip` with the transition drawn over its first `min(seconds, half its length)` seconds; None under 0.1 s or when ffmpeg fails. `_join_transitions(...)` replaces `_join_crossfades` and returns as many paths as it got.

- [ ] **Step 1: Write the failing tests** with a red, a green and a blue clip, 2 s each, 30 fps, tone in the sound.
  - `test_two_transitions_in_a_row_both_show`: fade into green and into blue: both joins are a mix halfway.
  - `test_each_kind_halfway`: 1 s into green at 0.5 s: fade about half red and half green; black under 10 in every channel; slide red in the left half, green in the right; wipe green left, red right.
  - `test_no_length_changes`: frame count and sound length of the joined video are those of a hard cut, for every kind.
  - `test_the_new_voice_is_at_full_volume_from_the_start`: the old test, on `_transition_into`.
  - `test_a_clip_shorter_than_the_transition` (0.3 s clip, 1 s asked) and `test_a_broken_clip_is_a_hard_cut`.
- [ ] **Step 2: Run** `python -m pytest -q -o addopts= tests/test_transitions.py tests/test_crossfade_sound.py`. Expected: FAIL on the missing functions.
- [ ] **Step 3: Implement.** Input 0 is the clip before with `-sseof -0.5`, then `reverse,trim=end_frame=1,setpts=PTS-STARTPTS,fps,tpad=stop_mode=clone:stop_duration=d` in yuv420p (no PNG, so no color shift). fade, slide, wipe: `xfade=transition=fade|revealleft|wiperight:duration=d:offset=0`. black: the new clip with `fade=t=in:st=d/2:d=d/2`, the old picture with `fade=t=out:d=d/2` laid over it until `d/2`, so both halves are even. Sound: `-map 1:a -c:a copy`. `before` is always the clip without its own transition. Proven on this PC: exact frame count for all kinds.
- [ ] **Step 4: Run** both files, `tests/test_timeline_export.py`, `tests/test_export_color_range.py`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: four transitions, also one after another`.

### Task 2: The preview shows them

**Files:** Create `src/features/editor/transitions.ts`. Modify `model.ts` (`Segment`, `fadeIns`, `toManifest`), `Preview.tsx`, `live/LiveWalks.tsx`. Test: `tests/features/editor/transitions.test.ts` (new), `model.test.ts`.

**Interfaces, produces:** `Segment.transition?: Transition`, `type Transition = "black" | "slide" | "wipe"`. `leavingStyle(kind: Transition | undefined, p: number): { opacity: number; transform?: string; clipPath?: string }` and `blackness(kind, p): number` for `p` from 0 to 1. `setTransition(t, id, { kind?, seconds }): TimelineData`, `setAllTransitions(t, { kind?, seconds }): TimelineData` (every clip but the last).

- [ ] **Step 1: Write the failing tests.** `fadeIns` gives every clip its own, in a row too, half a clip at most, none under 0.1 s. `leavingStyle` at 0, 0.5 and 1 for each kind, equal to Task 1's pictures; `blackness` 0, 1, 0 for black and always 0 for the rest. `setAllTransitions` leaves the last clip alone; `seconds: 0` removes the kind too. `toManifest` writes `transition` only when set. `mergeRender` and `mergeDraft` keep a kind the user set, and a clip nobody edited takes the render's.
- [ ] **Step 2: Run** `npx vitest run tests/features/editor/transitions.test.ts tests/features/editor/model.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.** Both the leaving `<video>` and the leaving live page get `leavingStyle`; one black layer above them gets `blackness`. The leaving picture's clip-path and transform go on its own element, never on the parent, which would reload a live page.
- [ ] **Step 4: Run** the same. Expected: PASS.
- [ ] **Step 5: Commit** `feat: transitions in the preview`.

### Task 3: Choosing a transition

**Files:** Create `src/features/editor/TransitionFields.tsx`. Modify `components/ui/menuItems.ts` and `ContextMenu.tsx` (an entry `{ type: "panel"; render: () => ReactNode }`), `TimelinePane.tsx` (a button on each join), `EditorView.tsx`, `Inspector.tsx`. Test: `tests/features/editor/transitionFields.test.tsx` (new), `tests/components/ui/contextMenu.test.tsx` (new).

**Interfaces, consumes:** Task 2. **Produces:** `<TransitionFields timeline id commit />`: None, Fade, Fade through black, Slide, Wipe; Length 0.1 to 2 s; Use between all clips; "Between {a} and {b}". Panel entries stay open while used and close on Esc or a click outside.

- [ ] **Step 1: Write the failing tests.** Picking a kind with no transition yet sets 0.5 s; changing the kind keeps the length; None removes it; Use between all clips copies kind and length. The join's button is there for every join but the video's end, always visible when there is a transition, else on hover and on keyboard focus. A slider in a menu panel takes arrow keys without moving the menu.
- [ ] **Step 2: Run** both files. Expected: FAIL.
- [ ] **Step 3: Implement.** The panel's "Transition" section and the menu's Transition entry use the same component. Delete "Cut to next clip", "Fade into next clip" and "Fade into next" with their texts.
- [ ] **Step 4: Run** `npx vitest run tests/features/editor tests/components`. Expected: PASS. Look at 1440 × 900 light and 1000 × 600 dark Japanese.
- [ ] **Step 5: Commit** `feat: pick a transition between two clips`.

### Task 4: Cut, copy and paste

**Files:** Create `src/features/editor/clipboard.ts`. Modify `EditorView.tsx` (keys, menus). Test: `tests/features/editor/clipboard.test.ts` (new).

**Interfaces, produces:** `copied(t: TimelineData, s: Selection): Copied | null`; `pasted(t: TimelineData, c: Copied, time: number): { timeline: TimelineData; selection: Selection } | null`; `withoutCopied(t, s): TimelineData` for Cut. `Copied` holds the objects themselves, so what happens to the originals later doesn't matter.

- [ ] **Step 1: Write the failing tests.** For a clip (with voice in parts, subtitles, title, banner, its own sound), a voice, one sentence, a song, a title, a banner, several subtitles: copy then paste gives equal objects with new ids, references among them kept, at the time decision 3 says. Paste works after the original is deleted, and twice. Cut then paste: the clip is not in `removed`, its voice is there once. A pasted song follows the song rules (`addSong`), a pasted banner stays inside the video. After `mergeRender` and `mergeDraft` nothing is doubled or back.
- [ ] **Step 2: Run** the file. Expected: FAIL.
- [ ] **Step 3: Implement** with `linkedSounds`, `removeClips(…, "delete")`, `addSong`, `freeTrack`, `anchorCue`. Keys Ctrl+X, C, V, and Ctrl+D for clips, titles and banners too, after the existing guards for text fields, open windows and full screen. The menus of clips, sounds, titles, banners and subtitles start with Cut, Copy, Paste, Duplicate; the lanes' own menus get Paste. Paste is disabled when nothing was copied. The copy is dropped when another project opens.
- [ ] **Step 4: Run** `npx vitest run tests/features/editor`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: cut, copy and paste on the timeline`.

### Task 5: The razor, speed in the menu, and checking pull request 1

**Files:** Modify `model.ts` (`splitOverlay`, taken out of `splitAt`), `TimelinePane.tsx`, `EditorView.tsx`, `.agents/CODEMAP.md`, `.agents/pymap/…/vdoexporter.md`. Test: `tests/features/editor/razor.test.tsx` (new), `tests/e2e/tools.spec.ts` (new).

**Interfaces, produces:** `splitOverlay(t: TimelineData, id: string, time: number): TimelineData | null`; `TimelinePane` prop `razor: boolean`.

- [ ] **Step 1: Write the failing tests.** B turns the razor on and off, Esc turns it off, and neither happens while typing. With it on, a click cuts the clip, sound or banner under the pointer at that time (snapped to the playhead unless Alt is held), selects nothing and drags nothing; too near an edge it does nothing and adds no undo step. The Speed submenu sets 0.5, 0.75, 1, 1.25, 1.5 and 2, is not there for the opening and the ending, and "Set speed…" selects the clip and puts the cursor in the panel's field. e2e: copy a clip, paste it, cut it with the razor, give it a wipe, undo everything.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.** Clip menu in board 21's order: Cut, Copy, Paste, Duplicate · Split at the playhead, Razor · Speed, Transition · Regenerate entries as today · Reset trim, Full screen · Remove. The line "This does not affect audio narration." also goes under the panel's speeds.
- [ ] **Step 4: Check everything.** All frontend, e2e and Python tests; build; lingui with no missing Japanese of ours; ruff. The 12 real projects in memory: same manifest as before except the transitions of decision 1. A real 360p export of a Shirahama copy with all four transitions, one of them into a live walk: length as before, each transition's middle picture compared with the preview's.
- [ ] **Step 5: Commit** `docs: clip tools`. One review of the whole branch, one round of fixes, then ask before pushing.

---

# Pull request 2: Sound (branch `feature/sound-tools`)

### Task 6: Fade in and fade out

**Files:** Modify `model.ts` (`Sound`, `toManifest`), `audio.ts`, `soundPlayer.ts`, `Inspector.tsx`, `EditorView.tsx` (Audio submenu), `vdoexporter.py` (`_mix_unlinked_audio`, `_mix_songs`). Create `src/features/editor/SoundLevels.tsx` (Volume, Fade in, Fade out; used by the panel and the menu). Test: `tests/features/editor/fades.test.ts` (new), `tests/test_export_sounds.py`, `tests/test_export_songs.py`.

**Interfaces, produces:** `Sound.fadeIn?: number`, `Sound.fadeOut?: number` in seconds, at the outer ends of a whole voice. `fadeAt(s: PlacedSound, time: number): number` from 0 to 1. `setFades(t, id, { in?, out? }): TimelineData`. Manifest items gain `fadeIn`, `fadeOut` and, for a song to the end, `fadeOutEnd` (the video's length).

- [ ] **Step 1: Write the failing tests.** Level at the start, middle and end of each fade, in `fadeAt` and measured in an exported file (within 1 dB of each other). Two fades longer than the sound meet in the middle. A voice in parts fades only at its first and last part; Split leaves the fade in on the first piece and the fade out on the second; moving a sentence, regenerating and duplicating keep them. A song to the end of the video fades out at the end of the video. A sound with a speed fades in timeline seconds.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.** Export: `afade` after the cut and the speed, before `adelay`; both sliders 0 to 5 s in 0.1 s steps.
- [ ] **Step 4: Run** `npx vitest run tests/features/editor` and both Python files. Expected: PASS.
- [ ] **Step 5: Commit** `feat: sounds can fade in and out`.

### Task 7: Noise reduction

**Files:** Create `src-tauri/src-python/services/cli/audio_commands.py`, `src/features/editor/useCleanAudio.ts`. Modify `main.py`, `model.ts`, `SoundLevels.tsx`, `soundPlayer.ts`, `vdoexporter.py`. Test: `tests/test_clean_audio.py` (new), `tests/features/editor/cleanAudio.test.tsx` (new).

**Interfaces, produces:** `main.py clean_audio '{"source": …, "target": …}'` prints `{"success": true, "path": …}` or the usual error. `Sound.clean?: string`, a file in `.navivi/clean_audio/` named after the original and its content. `heardPath(s: Sound, missing: Set<string>): string`. The manifest has `path` (the original) and `clean`.

- [ ] **Step 1: Write the failing tests.** Python: a voice with brown noise gets at least 5 dB less noise in its pauses and its words change by less than 0.5 dB; the result is as long as the original (10 ms); a video as the source; a silent file and a missing file give an error, not a crash. The export makes a missing cleaned file itself, and uses the original with one warning if that fails. Frontend: the switch is offered for own recordings only; it shows "Generating" while working; off goes back to the original at once; a replaced file drops the cleaned one.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement** with `highpass=f=80,afftdn=nr=20:nf=-25` (measured on a real voice: 6.4 dB less noise, voice 0.2 dB). It runs through `run_python_background`'s queue, so it never stops an export.
- [ ] **Step 4: Run** them. Expected: PASS.
- [ ] **Step 5: Commit** `feat: noise reduction for own recordings`.

### Task 8: Magic cut, and checking pull request 2

**Files:** Create `src/features/editor/magicCut.ts`, `MagicCutDialog.tsx`. Modify `audio_commands.py` (`silences`), `main.py`, `EditorView.tsx`, `.agents/CODEMAP.md`, pymap. Test: `tests/features/editor/magicCut.test.ts` (new), `tests/test_silences.py` (new), `tests/e2e/tools.spec.ts`.

**Interfaces, produces:** `main.py silences '{"path": …, "longer": 0.6}'` prints `{"success": true, "silences": [{"start", "end"}]}` in seconds of the file (`silencedetect=n=-35dB`). `longPauses(t, scope: Selection, longer: number, silences: Map<string, Silence[]>): Pause[]`; `magicCut(t, pauses: Pause[], keep: number): { timeline: TimelineData; saved: number }`.

- [ ] **Step 1: Write the failing tests.** Three sentences with gaps 0.3, 0.8 and 1.2 s → 0.3, 0.3, 0.3; subtitles go along; a photo clip ends as much earlier, a walk keeps its length, the overview is not touched. A pause the user made by moving a sentence counts too. An own video with 2 silences becomes 3 clips that follow each other, its sound with the picture, 0.15 s of quiet kept on each side. Whole video, one clip, one voice; nothing found; voices whose sentences aren't known are left alone; one undo brings everything back. Regenerating afterwards keeps sentences in order without overlap.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement** with `moveSentence`, `splitAt`, `removeClips` and `editClip`, last pause first so earlier times stay right. The window has the two sliders, the count, Cancel and a Magic cut button, and reads silences once per file, from the cleaned one if there is one.
- [ ] **Step 4: Check everything** as in Task 5, with a real export after Magic cut: every voice and subtitle within 0.05 s of the timeline, no word cut (each cut lies in a pause under -35 dB).
- [ ] **Step 5: Commit** `feat: Magic cut`. One review, one round of fixes, then ask before pushing.

---

# Pull request 3: Panels (branch `feature/editor-panels`)

### Task 9: Add tabs

**Files:** Modify `MediaPanel.tsx`, `EditorView.tsx`. Test: `tests/features/editor/mediaPanel.test.tsx` (new).

**Interfaces, produces:** `usedFiles(t: TimelineData, waypoints: Waypoint[]): Set<string>`: files in clips, sounds, songs, banners and stop photos.

- [ ] **Step 1: Write the failing tests.** Tabs Photos, Videos, Audio, Text as icons, only the open one with its name, arrow keys move between them, the open one is remembered. "Not used yet" comes first with its count, then "In the video", grey with a check; a file changes group when it is added or removed. Text has Title, Subtitles and Banner, which do what the toolbar buttons do. Dragging, replacing, listening and importing work as before.
- [ ] **Step 2: Run.** Expected: FAIL. **Step 3: Implement** from board 22; today's "Waypoint clips" go into Videos. **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: Add tabs that show what is used`.

### Task 10: Title settings in groups, and checking pull request 3

**Files:** Modify `Inspector.tsx`; move the title part to `TitlePanel.tsx`. Test: `tests/features/editor/titlePanel.test.tsx` (new).

- [ ] **Step 1: Write the failing tests.** The three text boxes are together at the top ("Not shown" when empty); picking one, there or in the tabs under them, shows its settings; groups Look, Animation, Position, Box behind, Timing, one open at a time, each with a short summary when closed; every setting there today is still there and writes the same data; Reset style works for the picked line only.
- [ ] **Step 2: Run.** Expected: FAIL. **Step 3: Implement** from board 22; clips and banners get the same groups for the settings they have.
- [ ] **Step 4: Check everything** as in Task 5, without the export. **Step 5: Commit** `feat: title settings in groups`. One review, one round of fixes, then ask before pushing.

## Not in this step

Keyframes and Pop for banners (step 5). Pitch or speed of single words, transitions between sounds, reversed clips, removing voices or music from a recording. Later, if asked for: cutting titles and subtitles with the razor.
