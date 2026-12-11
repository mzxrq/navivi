# Slideshow Intro Moves Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the user pick a camera move for each photo of the slideshow intro.

**Architecture:** One move per stop in `settings.intro_photo_moves`. Python turns it into a zoom and pan for the existing `_render_zoom_in`. The Intro panel lists the photos the intro can play.

**Tech Stack:** React + TypeScript, Python, OpenCV.

**Spec:** `docs/superpowers/specs/2026-12-11-slideshow-intro-moves-design.md`

## Global Constraints

- Moves: Dolly In, Dolly Out, Pan Left, Pan Right, Pan Up, Pan Down, None. Saved as `zoom-in`, `zoom-out`, `pan-left`, `pan-right`, `pan-up`, `pan-down`, `none`.
- Unset = Dolly In = zoom `(1.0, 0.88)`, pan `(0, 0)`: today's output.
- "Move the photos" unchecked: every photo still, choices disabled.
- Cinematic and Documentary do not change.
- Worktree from `origin/main`. The spec is git-ignored: copy it in, or `git add -f` it.
- Edit with Edit/Write only. Commits carry no Co-Authored-By line.
- English UI strings, then `npm run extract && npm run compile` and fill in the ja translations.

## Review Focus

- A photo used by two stops: the first stop's move, shown once in the list.
- A `{photo:stop#2}` cue: that photo uses the stop's move.
- A stop deleted after its move was set: ignored.
- An unknown saved value: Dolly In.
- Stop-bys and the start and end stops are in the list, since the intro plays them.

---

### Task 1: Python renders the chosen move

**Files:**
- Modify: `src-tauri/src-python/services/vdoprocessing/introclip.py` (`_pick_images` ~L458, `generate_intro_clip` ~L532, `_render_intro_zooms` ~L630)
- Modify: `src-tauri/src-python/services/vdoprocessing/videopipeline/intro_step.py` (`render_intro_clip` ~L172-189)
- Test: `src-tauri/src-python/tests/test_intro_moves.py`

**Interfaces:**
- Produces: `intro_move(move: Optional[str]) -> Tuple[Tuple[float, float], Tuple[float, float]]` (zoom, pan); `photo_moves(waypoints: list, moves: dict) -> Dict[str, str]` (every photo path of a stop to its move); `generate_intro_clip(..., moves: Optional[Dict[str, str]] = None)`.

- [ ] **Step 1: Write the failing tests**

```python
IN = ((1.0, 0.88), (0.0, 0.0))

def test_intro_move():
    assert intro_move(None) == IN
    assert intro_move("zoom-in") == IN
    assert intro_move("nonsense") == IN
    assert intro_move("zoom-out") == ((0.88, 1.0), (0.0, 0.0))
    assert intro_move("none") == ((1.0, 1.0), (0.0, 0.0))
    assert intro_move("pan-left") == ((0.88, 0.88), (-1.0, 0.0))
    assert intro_move("pan-right") == ((0.88, 0.88), (1.0, 0.0))
    assert intro_move("pan-up") == ((0.88, 0.88), (0.0, -1.0))
    assert intro_move("pan-down") == ((0.88, 0.88), (0.0, 1.0))

def test_photo_moves_covers_every_photo_first_stop_wins():
    stops = [{"id": "a", "popup_image": ["x.jpg"], "images": ["x.jpg", "y.jpg"]},
             {"id": "b", "popup_image": ["x.jpg"], "images": ["x.jpg"]}]
    assert photo_moves(stops, {"a": "pan-up", "b": "none", "gone": "none"}) == {"x.jpg": "pan-up", "y.jpg": "pan-up"}
```

Plus, with `_render_zoom_in` replaced by a recorder: `generate_intro_clip(..., moves={path: "pan-left"})` passes that zoom and pan; `photo_motion=False` passes `(1.0, 1.0), (0, 0)` for every photo.

- [ ] **Step 2: Run** `python -m pytest tests/test_intro_moves.py -q`. Expected: FAIL.

- [ ] **Step 3: Implement.** Normalize with `camera_pan.normalize_camera_pan` (`"pan-left"` becomes `"panleft"`). Zoom values come from `tuning.INTRO_ZOOM_START` / `END`. Leave the `(seconds, photo)` tuples of `photo_cuts` as they are: moves are looked up by path, and `popup_image` and `images` are saved in the same form. `intro_step` builds the map from `settings.intro_photo_moves`.

- [ ] **Step 4: Run** `python -m pytest tests/test_intro_moves.py tests/test_introclip.py tests/test_intro_photo_cuts.py tests/test_overview_voice_over_intro.py -q`. Expected: PASS.

- [ ] **Step 5: Commit** `feat: slideshow intro photos can each have a camera move`

### Task 2: The list in the Intro panel

**Files:**
- Create: `src/features/map/components/introPhotos.ts`, `src/features/map/components/IntroMoves.tsx`
- Modify: `src/features/map/components/OverviewPanel.tsx` (below the "Move the photos" checkbox, slideshow only)
- Modify: `src/types/index.ts`, `.agents/CODEMAP.md`
- Test: `tests/features/map/introPhotos.test.ts`

**Interfaces:**
- Consumes: Task 1's setting `intro_photo_moves`.
- Produces: `introPhotos(waypoints: Waypoint[]): { stopId: string; name: string; image: string }[]`; `ProjectSettings.intro_photo_moves?: Record<string, string>`.

- [ ] **Step 1: Write the failing test.** `introPhotos` returns, in order: first photo of each stop, stops without photos skipped, repeated image path skipped, at most 5, stop-bys and start/end included, street views and sub-course stops left out (the same filter that makes `stops` in `services/fileSystem.ts` ~L247-271).

- [ ] **Step 2: Run** `npm test -- introPhotos`. Expected: FAIL.

- [ ] **Step 3: Implement.** Each row: thumbnail (`convertFileSrc`), stop name, `Select` with the 6 moves from `useCameraMotions` (without Walk In, Walk Back and add-ons) plus None; default shows Dolly In. Note under the list: "How many appear depends on the length of the opening narration (3 without it)." Disabled when `intro_photo_motion === false`.

- [ ] **Step 4: Run** `npm test && npx tsc --noEmit && npm run extract && npm run compile`. Expected: pass.

- [ ] **Step 5: Check by hand:** set Pan Left on one stop, render, and watch the intro. Change it, render again: the intro changes (it is rebuilt on every run).

- [ ] **Step 6: Commit** `feat: choose intro photo moves in the Intro panel`
