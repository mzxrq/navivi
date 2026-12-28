# Keyframes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (native, one final reviewer). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Position, size, rotation, opacity and volume can change over time in the editor, look the same in the export, and are edited in a Keyframes panel on the left, on the video and on the timeline.

**Architecture:** One small list format (`Keys`) on overlays, titles and sounds, read by one interpolation function in TypeScript (`keyframes.ts`) and its twin in Python (`keyframes.py`), pinned to the same numbers by tests. At export every moving picture or title becomes a transparent clip before the normal export starts, so the ffmpeg graph does not change; a moving volume becomes a `volume` expression.

**Tech Stack:** React 19, Tailwind v4, Lingui, Vitest, Playwright; Python 3.14, OpenCV, Pillow, FFmpeg (qtrle).

**Spec:** Boards 24, 24b and 24c of the canvas "Navivi UX plan", with the three answers in note q27 (2026-12-28).

## Global Constraints

- Existing tests are never edited, skipped or deleted; new tests go in new files. Goldens are not touched.
- No graphics chip. No Claude attribution in commits. `package-lock.json` and `Cargo.toml` stay out of commits.
- An item with no keyframes, no rotation and no Pop is drawn and exported exactly as today (same ffmpeg arguments).
- Wording (en / ja): the approved table. New here, to be listed in the report: the question about cards, "Custom", "Speed curve", the settings row, the volume tip.
- No font-mono, uppercase or tracking-widest; icons from `icons.tsx`; notes in `.agents/`.
- The branch sits on `feature/faster-render`; its pull request is opened only after #135 is merged, and only when the user says so.

## Decisions

- **Time.** Overlay and title keys count seconds from the item's start. Sound keys count seconds of the *file*, so cutting, trimming, moving and splitting a voice into sentences leave each point on the same sound.
- **A cut keeps all keys in both halves** (shifted in the second), so the movement does not change at the cut. Diamonds outside the item are not drawn.
- **Units.** `position` [x, y] of the middle, px of 1920×1080; `size` a factor of the item's own width; `rotation` degrees; `opacity` 0–1; `volume` 0–1 (voices 1.5). For a title, `position` is stored as an offset from where its settings put it, so margin and alignment still work.
- **Curves.** `ease` of the key a stretch starts from: absent = Smooth (p²(3−2p)), `"steady"`, `"jump"`, or `[x1, y1, x2, y2]` drawn by the user, like CSS `cubic-bezier`, all 0–1. Smooth is exactly `[1/3, 0, 2/3, 1]`, so the curve editor starts there.
- **All audio gets volume points**, voices too (board: "scale audio volume on the spots"). Drag the line = louder or quieter; double-click the line = a point; drag a point = level and time.
- **Cards.** The first keyframe on a card asks once: this leg or all legs. The answer sets the existing `CardScopeSwitch`, which also gets a row in Settings.
- **The right panel's "Position and size" group stays for now**: `titlePanel.test.tsx` pins it. It edits the same values. Removing it needs the user's yes to change that test.
- **Subtitles do not dodge a card that moves** (its `keys` hold position, size or rotation), in the preview and the export alike.

## Review Focus

- A key exactly at the item's first or last frame, and two keys closer than 0.05 s: no division by zero, no jump.
- A keyed item that crosses into the next clip, or whose clip is trimmed shorter than its keys.
- A looping song cut or trimmed past its own length: points stay where they were on the timeline.
- Project saved before this change, and one whose keyed picture is missing: opens, exports, warns.
- A keyed card on a long walk: export time and memory stay reasonable.

---

### Task 1: The list format and its math

**Files:** Create `src/features/editor/keyframes.ts`, `src-tauri/src-python/services/vdoprocessing/keyframes.py`; Test `tests/features/editor/keyframes.test.ts`, `src-tauri/src-python/tests/test_keyframes.py`

**Interfaces — Produces:**
```ts
export type Ease = "steady" | "jump" | [number, number, number, number];
export interface Key { t: number; v: number[]; ease?: Ease }
export type Prop = "position" | "size" | "rotation" | "opacity" | "volume";
export type Keys = Partial<Record<Prop, Key[]>>;
export const SAME = 0.05;
eased(ease: Ease | undefined, p: number): number
valueAt(list: Key[] | undefined, t: number): number[] | undefined
keyAt(list, t): Key | undefined
withKey(list, t, v): Key[]          // replaces the one there, keeping its ease
withoutKey(list, t): Key[]
keyTimes(keys: Keys | undefined): number[]
retimed(keys: Keys, from: number, to: number): Keys
shifted(keys: Keys | undefined, by: number): Keys | undefined
pop(p: number): number
```
Python: `eased(ease, p)`, `value_at(keys, t)`, `pop(p)`.

- [ ] Tests, the same table in both languages: `eased(undefined, .25)=.15625`, `eased("steady", .25)=.25`, `eased("jump", .99)=0`, `eased([1/3,0,2/3,1], .25)=.15625`, `eased([.42,0,.58,1], .25)≈.12916`; before the first key = first value, after the last = last value; two keys at one time; `pop(0)=0`, `pop(1)=1`, `pop(.6)>1`; `withKey` within 0.05 s replaces; `retimed` onto another key replaces it.
- [ ] See them fail, implement (curve: 30 halvings on x), see them pass, commit.

### Task 2: Overlays, titles and sounds carry keys

**Files:** Modify `model.ts`, `audio.ts`, `cards.ts`, `overlays.tsx`, `soundPlayer.ts`; Create `keyed.ts`; Test `tests/features/editor/keyed.test.ts`

**Interfaces — Produces:**
```ts
// model.ts: Overlay { keys?: Keys; rotation?: number; fullWidth?: number }; OverlayAnim adds "pop"
//           TextClip { keys?: Keys; rest?: Partial<Record<Prop, number[]>> }; Sound { keys?: Keys }
overlayLook(o, t, length): { cx, cy, width, height, opacity, rotation }
textLook(x, t): { dx, dy, size, rotation, opacity }
textAnchor(x: TextClip): [number, number]
volumeAt(s: PlacedSound, time): number
// keyed.ts
interface Keyed { type: "overlay" | "text" | "sound"; id: string; card: boolean; name: string; props: Prop[]; keys: Keys; from: number; to: number;
  local(time): number; global(t): number; value(prop, time): number[] }
keyedOf(timeline, selection): Keyed | null
setValue(timeline, k: Keyed, prop, v, time): Patch     // a key when the prop has keys, else the item's own value
patchKeyed(timeline, k: Keyed, patch: Patch): TimelineData
```
- [ ] Tests: `overlayLook` equals `overlayFrame` without keys; Pop scales about the middle; position + size keys; cutting an overlay with keys gives the same look on both sides of the cut; dragging its left edge leaves keys at their time on the video; a title the same; a song trimmed past its end and cut keeps its volume over time; a voice's sentence moved keeps its points; `setValue` with and without keys; a changed size keeps the middle; a card keeps keys through `carryCards`; burned-in titles give null.
- [ ] Fail, implement, pass, run the existing editor tests, commit.

### Task 3: Export

**Files:** Modify `model.ts` (`toManifest`), `vdoexporter.py`, `export_pieces.py`; Extend `keyframes.py`; Test `tests/features/editor/keyframesManifest.test.ts`, `tests/test_keyframes_export.py`

**Interfaces — Produces:** manifest overlays get `keys`, `rotation`; texts get `keys`, `rest`, `anchor`; sounds and music get `volumeKeys` in timeline seconds. `keyframes.as_clips(timeline, size, fps, folder) -> dict` replaces each moving overlay or title by a `video` overlay of a transparent clip cropped to where it goes; `keyframes.volume_filter(item, default) -> str`.

- [ ] Tests with ffmpeg on small frames: a square moving left to right is at the middle at half time; rotation, opacity and Pop change pixels where expected; a title with keys is drawn moved and not twice; a missing picture warns and the export goes on; a second export reuses the clips; nothing moving → `as_clips` returns the same timeline object; a tone with volume points measured before, between and after; a song starting late.
- [ ] Fail, implement, pass, ruff, existing export tests, commit.

### Task 4: On the video

**Files:** Create `Handles.tsx`; Modify `overlays.tsx`, `Preview.tsx`; Test `tests/features/editor/handles.test.tsx`

**Interfaces — Produces:** `<Handles cx cy width height rotation k onLive onDone label>`: drag to move, four corners resize, round handle rotates (Shift: steps of 15°). `onDone({cx, cy, width, rotation})`.

- [ ] Tests: move, resize and rotate commit once each; with keys they set a key at the playhead; a click without a move commits nothing; the path shows only with two or more position keys.
- [ ] Fail, implement (titles too), pass, commit.

### Task 5: The Keyframes panel, the curve and the question

**Files:** Create `KeyframesPanel.tsx`, `CurveEditor.tsx`; Modify `EditorView.tsx`, `CardScopeSwitch.tsx`, `Inspector.tsx` (Pop), `components/ui/settings/GeneralTab.tsx`, `icons.tsx`; Test `tests/features/editor/keyframesPanel.test.tsx`

- [ ] Tests: rows per kind; diamond adds and removes; arrows jump; typing sets a key only when there are some; the four speeds, Custom shows the curve and its handles move with the arrow keys; Remove all keeps what shows now; X clears the selection; a card asks once, both answers, and never again.
- [ ] Fail, implement, pass, commit.

### Task 6: On the timeline

**Files:** Create `KeyMarks.tsx`; Modify `TimelinePane.tsx`, `SoundLevels.tsx`; Test `tests/features/editor/keyMarks.test.tsx`

- [ ] Tests: the selected item's lane is taller; diamonds click to jump and drag to retime; the volume line drags without points (whole sound) and with points (the two around the pointer); double-click adds one; voices up to 150 %, others 100 %.
- [ ] Fail, implement, pass, commit.

### Task 7: Words, notes and checks

- [ ] Lingui extract, Japanese, compile. `CODEMAP.md`, `.agents/pymap/services/vdoprocessing/keyframes.md`.
- [ ] `npx tsc --noEmit`, whole Vitest, e2e, ruff, whole Python suite. Expected: as before plus the new tests; only the six failures known on this computer.
- [ ] Look at it in a hidden browser, light and dark, English and Japanese; export a short keyed video and compare a frame with the preview.
- [ ] One final review (Sonnet), fix what matters, commit.
