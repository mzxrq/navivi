# Cue Jigsaw Pieces Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show every `{tag}` cue in a script box as a jigsaw piece that can be dragged in, moved, edited and removed.

**Architecture:** The saved script stays a plain string. Pure functions in `src/utils/cues.ts` find and edit tags; `CueTextarea` keeps a real `<textarea>` and lays a same-metrics layer over it that is transparent except for the pieces.

**Tech Stack:** React 19, TypeScript, Tailwind v4, Lingui v6, Vitest (jsdom), Playwright with installed Edge. No new dependency. `@hello-pangea/dnd` is not used (it only reorders lists).

**Spec:** `docs/superpowers/specs/2026-12-11-cue-jigsaw-design.md`

## Global Constraints

- Work on branch `frontend/cue-jigsaw` (`git switch -c frontend/cue-jigsaw` before the first edit).
- Do not commit or push unless the user asks. Commit messages carry no `Co-Authored-By` line.
- No change to the saved format or to the Python pipeline. Only a pytest file is added there.
- Dragging uses pointer events, never HTML5 drag and drop.
- UI text is American English, through Lingui. Existing hint msgids stay byte-identical. After adding strings: `npm run extract`, fill the ja entries, `npm run compile`.
- Icons come from `components/ui/icons.tsx`. Accent is `navi`. Read `docs/agents/frontend-ui.md` before UI work.
- Few comments in source; explanations go in `.agents/CODEMAP.md`.
- Edit files directly; no patch scripts.

## Review Focus

1. A value the regex does not accept (`{photo:}`, `{at 1.5}`, `{view:a{b}`): the voice would read it aloud, so no tray button or popover may ever write one. (Tasks 1, 3, 4)
2. Text that only looks like a cue (`{unknown}`, a literal `{n}`): stays plain text and round-trips unchanged. (Task 1)
3. Backspace between two touching pieces (`{1}{go}`): removes exactly one. (Tasks 1, 3)
4. The script changes from outside while a popover is open (Auto-Write finishes): the popover closes and no edit lands on the wrong piece. (Task 3)
5. A piece edit during Japanese composition, or while the box is read-only: nothing changes. (Task 2)

---

### Task 1: Cue string functions

**Files:**
- Create: `src/utils/cues.ts`, `tests/utils/cues.test.ts`, `tests/fixtures/cue_tags.json`, `src-tauri/src-python/tests/test_cue_fixture.py`
- Modify: `src/utils/overviewScript.ts:2` (drop its `CUE`), `src/components/ui/ScriptInput.tsx:29,53-63` (move `PAIRED` and `insertCue` out, re-export `insertCue`)

**Interfaces — Produces** (all pure, no imports):

```ts
export const CUE_SOURCE: string;               // CUE_RE from services/localization/cues.py, same alternatives, same order
export const cueRegex: () => RegExp;           // a new /g RegExp each call
export type PairKind = "slow" | "fast" | "stop" | "view" | "turn";
export interface CueToken { tag: string; from: number; to: number }   // tag without braces
export function findCues(text: string): CueToken[];
export function cueKind(tag: string): PairKind | null;
export function partnerOf(cues: CueToken[], index: number): number;   // -1 when none
export function moveCue(text: string, index: number, to: number): string;
export function deleteCue(text: string, index: number): string;
export function retagCue(text: string, index: number, tag: string): string;
export function insertCue(text: string, tag: string, from: number, to: number): { text: string; caret: number };
export function snapCaret(text: string, pos: number, prev?: number): number;
export function deleteAt(text: string, caret: number, dir: "back" | "forward"): { text: string; caret: number } | null;
export type CueValue = { field: "stop" | "at" | "seconds" | "view" | "photo"; value: string; photo: string };
export function cueValue(tag: string): CueValue | null;               // null: the tag has no value
export function setCueValue(tag: string, value: string, photo?: string): string | null;  // null: would not be a cue
```

Rules the signatures don't show:
- **Pairing mirrors `_CueScan`:** a closer belongs to the latest opener of its kind before it, and only if that opener has no closer yet. Otherwise it is unpaired. `view`, `view wait`, `view wait slow`, `view:X`, `view wait:X`, `view wait slow:X` are all kind `view`; `turn`, `turn wait` are `turn`.
- **`moveCue`:** `to` is an index in the old string. Inside any tag it snaps to the nearer edge. A paired kind may only land between the previous and next cue of the same kind; otherwise the text is returned unchanged.
- **`deleteCue`:** `slow`/`fast`/`stop` remove both halves. A view or turn opener removes its closer too; a closer removes only itself.
- **`snapCaret`:** inside a tag, go to the far side in the direction of travel from `prev`; without `prev`, the nearer edge.

- [ ] **Step 1: Write the fixture**

`tests/fixtures/cue_tags.json`:

```json
{
  "cues": ["start", "arrive", "end", "distance", "route", "extras", "closed", "permit", "scene", "next",
    "slow", "/slow", "fast", "/fast", "stop", "/stop", "at 3", "at 50%", "at 12.5%", "walk on 6", "walk on 2.5",
    "view", "/view", "view wait", "view wait slow", "view:灯台", "view wait:灯台", "view wait slow:灯台",
    "turn", "turn wait", "/turn", "open", "close", "photo:友ヶ島", "photo:加太#3", "goPre2", "go", "1", "12"],
  "not_cues": ["unknown", "n", "at", "at 1.5", "walk on", "photo:", "view:", "view:a{b", "/go", "Start", " end", "walk on x"]
}
```

Run `git check-ignore tests/fixtures/cue_tags.json`. Expected: no output.

- [ ] **Step 2: Write the pytest**

```python
import json
from pathlib import Path

from services.localization.cues import CUE_RE

FIXTURE = json.loads((Path(__file__).parents[3] / "tests/fixtures/cue_tags.json").read_text(encoding="utf-8"))


def test_fixture_matches_cue_re():
    assert [t for t in FIXTURE["cues"] if not CUE_RE.fullmatch("{%s}" % t)] == []
    assert [t for t in FIXTURE["not_cues"] if CUE_RE.search("{%s}" % t)] == []
```

Run: `cd src-tauri/src-python; python -m pytest tests/test_cue_fixture.py -q`. Expected: PASS (it records today's behavior). If an entry fails, the fixture is wrong, not `cues.py`.

- [ ] **Step 3: Write the failing Vitest**

```ts
import { describe, expect, it } from "vitest";
import fixture from "../fixtures/cue_tags.json";
import * as c from "../../src/utils/cues";

const tags = (s: string) => c.findCues(s).map((t) => t.tag);

describe("cue tokens", () => {
  it("accepts exactly what the pipeline accepts", () => {
    for (const tag of fixture.cues) expect(tags(`{${tag}}`)).toEqual([tag]);
    for (const tag of fixture.not_cues) expect(tags(`{${tag}}`)).toEqual([]);
    expect(tags("{unknown}{n}{1}")).toEqual(["1"]);
    expect(tags("{1}")).toEqual(["1"]); // a second call starts from the beginning
  });

  it("pairs a closer with the latest opener only", () => {
    const cues = c.findCues("{view}{view wait:灯台}{/view}{/view}");
    expect([0, 1, 2, 3].map((i) => c.partnerOf(cues, i))).toEqual([-1, 2, 1, -1]);
  });

  it("moves a piece, snapping out of another one", () => {
    expect(c.moveCue("{1}あい{go}", 0, 4)).toBe("あ{1}い{go}");
    expect(c.moveCue("{1}あい{go}", 0, 8)).toBe("あい{go}{1}");
    expect(c.moveCue("あい{end}", 0, 0)).toBe("{end}あい");
    expect(c.moveCue("{end}あ\n", 0, 7)).toBe("あ\n{end}");
  });

  it("never lets a pair cross", () => {
    const text = "あ{slow}い{/slow}う{slow}え{/slow}";
    expect(c.moveCue(text, 1, 0)).toBe(text);              // closer before its opener
    expect(c.moveCue(text, 0, text.length)).toBe(text);    // opener past its closer
    expect(c.moveCue("{slow}い{/slow}う", 1, 15)).toBe("{slow}いう{/slow}");
  });

  it("deletes pairs by kind", () => {
    expect(c.deleteCue("{slow}あ{/slow}", 1)).toBe("あ");
    expect(c.deleteCue("{view}あ{/view}", 0)).toBe("あ");
    expect(c.deleteCue("{view}あ{/view}", 1)).toBe("{view}あ");
  });

  it("deletes one piece at a time from the keyboard", () => {
    expect(c.deleteAt("{1}{go}", 3, "back")).toEqual({ text: "{go}", caret: 0 });
    expect(c.deleteAt("{1}{go}", 3, "forward")).toEqual({ text: "{1}", caret: 3 });
    expect(c.deleteAt("あい", 1, "back")).toBeNull();
  });

  it("keeps the caret outside pieces", () => {
    expect(c.snapCaret("{end}", 1, 0)).toBe(5);
    expect(c.snapCaret("{end}", 4, 5)).toBe(0);
    expect(c.snapCaret("{end}", 1)).toBe(0);
  });

  it("edits values and refuses ones the voice would read", () => {
    expect(c.cueValue("view wait:灯台")).toEqual({ field: "view", value: "灯台", photo: "" });
    expect(c.cueValue("photo:加太#3")).toEqual({ field: "photo", value: "加太", photo: "3" });
    expect(c.cueValue("end")).toBeNull();
    expect(c.setCueValue("view wait", "灯台")).toBe("view wait:灯台");
    expect(c.setCueValue("view wait:灯台", "")).toBe("view wait");
    expect(c.setCueValue("at 3", "50%")).toBe("at 50%");
    expect(c.setCueValue("walk on 6", "2.5")).toBe("walk on 2.5");
    expect(c.setCueValue("photo:加太", "友ヶ島", "2")).toBe("photo:友ヶ島#2");
    for (const [tag, bad] of [["at 3", "1.5"], ["photo:加太", ""], ["1", "x"], ["view", "a{b"]]) expect(c.setCueValue(tag, bad)).toBeNull();
    expect(c.retagCue("{end}", 0, "nonsense")).toBe("{end}");
  });
});
```

Add to `tests/utils/overviewScript.test.ts`: `expect(spokenChars("{view wait}あ{/view}{next}{at 50%}")).toBe(1);`

- [ ] **Step 4:** Run `npm test -- tests/utils`. Expected: FAIL (`src/utils/cues` not found).
- [ ] **Step 5:** Write `src/utils/cues.ts`; point `overviewScript.ts` (`spokenChars`, `cueNameMismatches`) at `cueRegex()`; move `insertCue` with its `PAIRED` set and re-export it from `ScriptInput.tsx`.
- [ ] **Step 6:** Run `npm test` and `npx tsc --noEmit`. Expected: PASS. If tsc rejects the JSON import, set `resolveJsonModule` in the config that covers `tests/`.

---

### Task 2: Piece layer and dragging (gate)

**Files:**
- Create: `src/components/ui/CueTextarea.tsx`, `src/components/ui/cueTags.ts`, `tests/components/ui/CueTextarea.test.tsx`, `.agents/scratch/cue-layer/{index.html,main.tsx,check.mjs}`
- Modify: `src/components/ui/ScriptInput.tsx` (textarea → `CueTextarea`; `CueTag` and `getCueHints` move to `cueTags.ts`, msgids unchanged, so the two components don't import each other)

**Interfaces — Consumes:** Task 1. **Produces:**

```tsx
type Props = Omit<React.TextareaHTMLAttributes<HTMLTextAreaElement>, "value" | "onChange"> & {
  value: string;
  onChange: (value: string) => void;
  ref?: React.Ref<CueEditor>;
};
export interface CueEditor {
  el: HTMLTextAreaElement | null;
  insert(tag: string): void;                       // at the selection, as insertCue does
  drop(tag: string, x: number, y: number): void;   // at a screen point; ignored outside the box
}
export function CueTextarea(props: Props): JSX.Element;
export function offsetFromPoint(layer: HTMLElement, x: number, y: number): number | null;  // index into value
export function replaceText(el: HTMLTextAreaElement, next: string, onChange: (v: string) => void): void;
```

How it works:
- Wrapper `relative`; the textarea keeps the classes passed in. The layer is `absolute overflow-hidden whitespace-pre-wrap break-words pointer-events-none`, with `scrollTop` copied on scroll and after each value change, and a trailing `​`. `offsetFromPoint` never returns more than `value.length`.
- The layer measures the textarea; it does not copy class names. The three callers differ (ScriptInput has no border and is `flex-1` with `custom-scrollbar`; the opening and Redo voice boxes have a 1px border and `resize-y`). Copy the computed padding, border widths (as transparent borders), font, line height, letter spacing, `box-sizing` and the scrollbar class, set `scrollbar-gutter: stable` on both, and position the layer on the textarea's own box (an inline textarea leaves a baseline gap below it). Recopy from a `ResizeObserver`.
- A piece must not change layout: no horizontal padding, margin or border, no change of weight, size or letter spacing, no `nowrap` or `inline-block`. Draw the tab and notch inside the transparent braces (background or pseudo-element).
- Piece and tray drags call `setPointerCapture` on press.
- The textarea's `onKeyDown`, `onSelect`, `onScroll` and composition handlers also call the caller's, so ScriptInput's Ctrl+Enter keeps saving.
- Plain text in the layer is `aria-hidden` and `text-transparent`. A piece is an inline `<span role="button">` around the real `{tag}` characters with the two braces transparent, so width and wrapping equal the textarea's. It has an opaque tinted background (`box-decoration-clone`), `pointer-events-auto`, `aria-label` = the tag, and `title` = the hint when there is one. Paired kinds use a stronger tint than single cues.
- `offsetFromPoint`: `document.caretPositionFromPoint`, falling back to `caretRangeFromPoint`; sum text-node lengths up to the hit node. The layer gets `pointer-events: auto` only while hit testing.
- A press that moves more than 4px is a drag. While dragging, set the textarea selection to the target index so the caret shows it. Release calls `moveCue`.
- `replaceText`: select the span that differs between old and new (common prefix and suffix) and call `document.execCommand("insertText")` (`"delete"` when the new part is empty), so one edit is one Ctrl+Z. If it returns false or is missing (jsdom), call `onChange(next)`.
- No piece edit while `readOnly` or `disabled` (Redo voice uses `disabled`), or between `compositionstart` and `compositionend`.

- [ ] **Step 1: Failing test**

```tsx
// @vitest-environment jsdom
// same imports, i18n setup and cleanup as ScriptInput.test.tsx
it("shows one piece per cue and leaves unknown words alone", () => {
  render(<CueTextarea value="{start}あ{unknown}{go}" onChange={vi.fn()} aria-label="s" />);
  expect(screen.getAllByRole("button").map((b) => b.getAttribute("aria-label"))).toEqual(["start", "go"]);
});

it("ignores piece edits while composing or read-only", () => {
  const ref = createRef<CueEditor>();
  const onChange = vi.fn();
  const { rerender } = render(<CueTextarea ref={ref} value="あ" onChange={onChange} />);
  fireEvent.compositionStart(screen.getByRole("textbox"));
  act(() => ref.current!.insert("end"));
  fireEvent.compositionEnd(screen.getByRole("textbox"));
  rerender(<CueTextarea ref={ref} value="あ" onChange={onChange} readOnly />);
  act(() => ref.current!.insert("end"));
  rerender(<CueTextarea ref={ref} value="あ" onChange={onChange} disabled />);
  act(() => ref.current!.insert("end"));
  expect(onChange).not.toHaveBeenCalled();
});

it("keeps the caller's key handler", () => {
  const onKeyDown = vi.fn();
  render(<CueTextarea value="あ" onChange={vi.fn()} onKeyDown={onKeyDown} />);
  fireEvent.keyDown(screen.getByRole("textbox"), { key: "Enter", ctrlKey: true });
  expect(onKeyDown).toHaveBeenCalled();
});
```

- [ ] **Step 2:** Run `npm test -- CueTextarea`. Expected: FAIL (module not found).
- [ ] **Step 3:** Implement, then use it in `ScriptInput` (`onChange={setLocalPrompt}`, `readOnly={isGenerating}`, `addCue` calls `editor.current.insert`). `handleScanKanji` focuses `editor.current.el`.
- [ ] **Step 4:** Run `npm test` and `npx tsc --noEmit`. Expected: PASS.
- [ ] **Step 5: Check the layout in a real browser**

`main.tsx` mounts three `CueTextarea`s with the real wrappers and class strings of the arriving script, the overview opening and Redo voice, each holding long Japanese text with 8 cues (one `{view wait slow:...}` long enough to wrap, one at the very end after a newline), and exposes `window.offsetFromPoint`. `check.mjs` (Playwright, `channel: "msedge"`, dev server on :1420) runs on each box at widths 280, 420 and 700, at scroll top and bottom, and once more after dragging a `resize-y` handle:
  - `layer.scrollHeight === textarea.scrollHeight`;
  - for a 20×10 grid of points not on a piece, the `selectionStart` after clicking equals `offsetFromPoint` at that point;
  - dragging the first piece to a point lands it at that point's index, and Ctrl+Z restores the exact original string.

Copy to the repo root to run if `@playwright/test` does not resolve (see `docs/agents/frontend-ui.md`). Expected: all pass. Also take one screenshot per theme and look at it.

- [ ] **Step 6: STOP for the user.** Ask them to try an arriving script in the app: type Japanese just before and after a piece, press Ctrl+Z, drag a piece. If Step 5 or this fails and a small fix does not solve it, stop the plan: the spec's fallback is CodeMirror 6, and Tasks 3–5 get rewritten for it.

---

### Task 3: Popover and keyboard

**Files:** Modify `src/components/ui/CueTextarea.tsx`, `tests/components/ui/CueTextarea.test.tsx`, both `messages.po`.

**Interfaces — Consumes:** `cueValue`, `setCueValue`, `retagCue`, `deleteCue`, `deleteAt`, `snapCaret`. **Produces:** new optional props `streetViewNames?: string[]`, `photoNames?: string[]`.

- Clicking a piece, or Enter/Space on it (`tabIndex={0}`), opens a popover under it: the value field if `cueValue(tag)` is not null, and a Delete button. Escape or an outside press closes it and focuses the textarea, and so does Delete. No popover while read-only or disabled.
- The popover is a portal to `document.body`, `fixed`, above the dialogs and the render overlay (the script box and the layer are `overflow-hidden`). Its Escape calls `stopPropagation`, so the stop editor or overlay does not close with it.
- Fields: `stop` number input min 1; `at` text input ("3" or "50%"); `seconds` number input; `view` a `Select` of `streetViewNames` plus "Next one" (value ""); `photo` a `Select` of `photoNames` (the current name added if missing) plus a "Photo number" input, empty = first.
- Inputs apply on blur and Enter. A `setCueValue` of null leaves the script as is and puts the old value back.
- The popover closes whenever `value` changes from outside the popover.
- `keydown` Backspace/Delete with an empty selection uses `deleteAt`; null lets the browser handle it. `onSelect` applies `snapCaret` to each selection end. Neither runs during composition.

- [ ] **Step 1: Failing tests**

```tsx
const Box = ({ start }: { start: string }) => { const [v, set] = useState(start); return <CueTextarea value={v} onChange={set} />; };
const box = () => screen.getByRole("textbox") as HTMLTextAreaElement;

it("changes a value, and refuses one the voice would read", () => {
  render(<Box start="{at 3}あ" />);
  fireEvent.click(screen.getByRole("button", { name: "at 3" }));
  const field = screen.getByDisplayValue("3");
  fireEvent.change(field, { target: { value: "1.5" } });
  fireEvent.blur(field);
  expect(box().value).toBe("{at 3}あ");
  fireEvent.change(field, { target: { value: "50%" } });
  fireEvent.blur(field);
  expect(box().value).toBe("{at 50%}あ");
});

it("backspace removes one whole piece", () => {
  render(<Box start="{1}{go}" />);
  box().setSelectionRange(3, 3);
  fireEvent.keyDown(box(), { key: "Backspace" });
  expect(box().value).toBe("{go}");
});

it("closes the popover when the script changes underneath", () => {
  const { rerender } = render(<CueTextarea value="{end}" onChange={vi.fn()} />);
  fireEvent.click(screen.getByRole("button", { name: "end" }));
  rerender(<CueTextarea value="{go}" onChange={vi.fn()} />);
  expect(screen.queryByRole("button", { name: "Delete" })).toBeNull();
});
```

- [ ] **Step 2:** Run `npm test -- CueTextarea`. Expected: the three new tests FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** `npm run extract`, add ja for "Delete", "Next one", "Photo number" and any other new msgid, `npm run compile`. Run `npm test` and `npx tsc --noEmit`. Expected: PASS.

---

### Task 4: Tray and the map editor boxes

**Files:**
- Modify: `cueTags.ts` (new tags; run `grep -rn legCues src tests` before moving it), `CueTextarea.tsx` (add `CueTray`), `ScriptInput.tsx`, `stopEditor/ScriptsTab.tsx`, `features/map/components/OverviewNarration.tsx`, `tests/components/ui/ScriptInput.test.tsx`, both `messages.po`

**Interfaces — Produces:**

```ts
// cueTags.ts
export type CueTag = /* today's union */ | "distance" | "closed" | "extras" | "scene" | "open" | "close" | "photo";
export const getCueHints: () => Record<CueTag, string>;
export function legCues(streetViews: boolean, turnPhotos: boolean): CueTag[];   // moved from ScriptsTab, unchanged
// CueTextarea.tsx
export function CueTray(props: { cues: CueTag[]; editor: React.RefObject<CueEditor | null>; text: string; photoNames?: string[] }): JSX.Element;
```

- Tray buttons look like pieces; the label is the tag without braces. Click calls `insert`; a drag past 4px calls `drop` on release. `"n"` becomes `String(nextStopNumber(text))`. `"photo"` becomes `photo:<first photoNames entry>` and is not rendered when there is none, or when that name contains a brace.
- New hint texts:
  - distance: "Insert a cue: the sentence about the total distance ends here"
  - closed: "Insert a cue: the places that can't be visited appear here"
  - extras: "Insert a cue: the stop-bys appear on the map here"
  - scene: "Insert a cue: the intro cuts to its next scene here"
  - open: "Insert a cue: the intro heading appears here"
  - close: "Insert a cue: the intro heading fades out here"
  - photo: "Insert a cue: that stop's photo shows in the intro from here"
- Overview body cues: `["n", "go", "end", "distance", "closed", ...(course ? ["extras"] : [])]`.
- Overview opening: `CueTextarea` + `CueTray` with `["open", "close", "photo", ...(textLed ? ["scene"] : [])]`, `textLed = settings.intro_style === "cinematic" || settings.intro_style === "documentary"`. Its `onChange` keeps today's logic exactly (course style also writes `settings.overview_intro`). Replace the wrapping `<label>` with a `<div>` and give the box an `aria-label`, so a piece click is not forwarded to the textarea.
- `photoNames`: names of waypoints with `images?.length`. `streetViewNames`: names of waypoints with `isStreetView`. `ScriptInput` takes both as props and passes them on.

- [ ] **Step 1: Failing tests** — in `ScriptInput.test.tsx` change the three expected labels to `"start"`, `"arrive"`, `"end"`, and add:

```tsx
it("offers a photo cue only when a stop has a photo", () => {
  show({ cues: ["photo"] });
  expect(screen.queryByRole("button", { name: /photo shows in the intro/ })).toBeNull();
  cleanup();
  const { box } = show({ cues: ["photo"], photoNames: ["加太駅"] });
  box.setSelectionRange(0, 0);
  fireEvent.click(screen.getByRole("button", { name: /photo shows in the intro/ }));
  expect(box.value).toBe("{photo:加太駅}こんにちは");
});
```

- [ ] **Step 2:** Run `npm test -- ScriptInput`. Expected: FAIL.
- [ ] **Step 3:** Implement. The tray still hides while generating.
- [ ] **Step 4:** `npm run extract`, ja entries for the seven hints, `npm run compile`; `npm test`, `npx tsc --noEmit`. Expected: PASS, and no existing ja hint turned empty (`git diff src/locales/ja/messages.po` shows only additions and line-number comments).

---

### Task 5: Redo voice, codemap, final check

**Files:** Modify `src/components/ui/render/ReviewStep.tsx:248-255`, `.agents/CODEMAP.md`

- The textarea becomes `CueTextarea` with `readOnly={row.kind === "overview"}` (title card included), the same classes and `aria-label`, plus a `CueTray` for editable rows.
- `ReviewStep` calls `useWorkspace()` itself (`RenderOverlay` renders inside the provider). Leg rows: `legCues(any isStreetView, !!settings.street_photos_at_turns)`. Attraction rows: `["next"]` when that waypoint (`row.wpIndex`) has 2+ images, else `[]`. Overview rows: no tray.
- The finale box already passes `cues={[]}` and needs no change.

- [ ] **Step 1:** Implement.
- [ ] **Step 2:** In CODEMAP add entries for `utils/cues.ts` (regex must follow `CUE_RE`; shared fixture; pairing and move rules) and `components/ui/CueTextarea.tsx` (layer metrics must match the textarea; why braces are transparent; `execCommand` for undo), `cueTags.ts` in the `ScriptInput` entry.
- [ ] **Step 3:** Run `npm test`, `npx tsc --noEmit`, `npm run e2e`, `cd src-tauri/src-python; python -m pytest tests/test_cue_fixture.py tests/test_cues.py -q`. Expected: all PASS.
- [ ] **Step 4:** By hand in the app, in each of arriving, attraction, overview body, overview opening and Redo voice: tray drag, move, value edit, delete; both themes. Then remove `.agents/scratch/cue-layer/`.
