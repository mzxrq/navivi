# Cue jigsaw pieces: design

Size: a project (one new component used by five boxes).

## Intent

Cues are typed as `{tag}` text and added with small text buttons. Make each cue a jigsaw piece
that sits inside the script: drag it in, drag it around, click it to change or remove it.

**Goals:** every script box that accepts cues shows them as pieces; pieces can be placed anywhere,
including mid-sentence; Japanese typing behaves as it does today.

**Non-goals:** no change to the saved format or the Python pipeline; no block or node editor;
no pieces in subtitles, outro descriptions or prompt boxes (they take no cues).

**Anti-goals:** the script text changing when nothing was edited; broken IME or caret.

## Approaches

| | How | Trade-off |
|---|---|---|
| **1. Layer over the textarea (chosen, builder's call)** | The textarea stays. A layer with identical text layout, transparent except for the pieces, sits on top. | No dependency, IME untouched. A piece is exactly as wide as its `{tag}` text. |
| 2. contentEditable with chips | Pieces are real inline elements. | Any width, but IME, caret and undo have to be rebuilt by hand. |
| 3. CodeMirror 6 widgets | Library handles IME and atomic pieces. | Best fidelity, but a new dependency for a handful of small boxes. |

The user picked "pieces inside the text" over "connected blocks". The choice among these three is the builder's.

## Boxes

| Box | Where | Cues offered |
|---|---|---|
| Arriving script | `ScriptsTab` | start, arrive, end, slow, fast, stop, walk on, at N, at N%; view and turn sets when enabled |
| Attraction / "Why it's closed" | `ScriptsTab` | next (when the stop has 2+ photos) |
| Overview body | `OverviewNarration` | n, go, end, **distance, closed** (new buttons), **extras** (new, course style only) |
| Overview opening | `OverviewNarration`, plain textarea today | **open, close, photo:X** (new buttons), **scene** (new, text-led intro styles only, not slideshow) |
| Redo voice | `ReviewStep` | arriving or attraction set by row kind; overview and title-card rows show pieces read-only |
| Ending narration | `ScriptsTab` | none (unchanged) |

Any cue already in a script shows as a piece in every box, offered there or not (including old ones
such as `{route}`). An unknown `{word}` stays plain text, because the voice would read it.

## Behaviour

- **Tray:** the cue buttons under the box become piece-shaped. Click inserts at the caret (as today);
  drag drops at the pointer.
- **Moving:** drag a piece to a new position. A drop inside another piece snaps to its nearer edge.
- **Click:** a small popover with Delete, plus the value where there is one: stop number (`{n}`),
  turn number or percent (`{at}`), seconds (`{walk on}`), street view name (`{view:X}`,
  `{view wait:X}`, `{view wait slow:X}`), stop name and optional photo number (`{photo:X}`,
  `{photo:X#3}`).
- **Pairs** (`slow`, `fast`, `stop`, `view`, `turn`): opening and closing pieces share a color and
  move separately, but a piece of a pair can only be dropped between its partner and the nearest
  piece of the same kind, so pairs never cross or swap (the pipeline would silently drop or
  re-end them). Deleting a `slow`, `fast` or `stop` piece deletes its partner. Deleting a view or
  turn closing piece leaves the opening (it then ends with its sentence). Deleting the opening
  removes the closing too.
- **Keyboard:** Backspace/Delete next to a piece removes the whole piece (pair rules apply). The caret
  cannot rest inside one. Pieces are focusable; Enter opens the popover.
- **Saving:** a drag, delete or value change in `ScriptInput` is an unsaved edit, saved the same way as
  typing. Focus returns to the textarea so the existing blur-commit still runs.
- **Pieces show** a short label (the tag without braces) with the existing hint as tooltip.

## First step: prove the layer

Before anything else, try approach 1 in `ScriptInput` alone:

- pieces stay aligned through Japanese wrapping, scrolling, resizing and a trailing newline;
- a pointer position gives a character index in the layer (hit testing skips `pointer-events: none`,
  so the layer probably has to take pointer events for the length of a drag);
- Japanese IME typing right before and after a piece behaves as before;
- piece edits made with `setSelectionRange` + `execCommand("insertText")` keep Ctrl+Z working.

If alignment, drop position or IME fails, switch to approach 3 (CodeMirror 6).

## Parts

- `src/utils/cues.ts`: one regex mirroring `CUE_RE` in `services/localization/cues.py`, a tokenizer,
  and move / delete / replace functions that work on the string. `utils/overviewScript.ts` uses this
  regex (its own is missing next, view, turn and at, which also skews the spoken-length estimate).
- A shared list of tag samples that both pytest and Vitest check, so the two regexes cannot drift.
- `components/ui/CueTextarea.tsx`: textarea plus piece layer and popover. Used by `ScriptInput`,
  the opening box and Redo voice.

## Constraints

- Layer and textarea share font, padding, wrapping and scrollbar gutter, and scroll together.
- Dragging uses pointer events, not HTML5 drag and drop (unreliable in Tauri on Windows).
- `{n}` stays right before the stop name; the existing mismatch warning keeps working.
- UI strings go through Lingui with ja translations.

## Checks

- Vitest: tokenizer round trip returns the identical string; move, delete and pair rules (including a drop that would cross a pair).
- `ScriptInput` tests updated (they expect button labels with braces); insert behaviour unchanged.
- `.agents/CODEMAP.md` gets entries for the two new files.
- By hand in the app: Japanese IME next to a piece, alignment after wrapping and scrolling, both themes,
  drag in each box.

## Left to the builder

Exact piece shape and colors (quiet desktop look, one accent family; see `docs/agents/frontend-ui.md`).
