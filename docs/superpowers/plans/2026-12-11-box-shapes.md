# Box Shapes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Banners and page sections can be rectangle, rounded, circle / oval, polygon or slanted, with draggable corners.

**Architecture:** An optional `shape` on a section and a banner, in fractions of its box. One function on each side (`services/shapes.py`, `features/page/shapes.ts`) turns a shape into a list of px points; banners use it as a CSS `clip-path` in their HTML card, sections as an ffmpeg alpha mask, the editor as an SVG outline.

**Tech Stack:** React 19 + react-rnd, Python (PIL, Jinja2, ffmpeg).

**Spec:** [docs/superpowers/specs/2026-12-11-box-shapes-design.md](../specs/2026-12-11-box-shapes-design.md)

## Global Constraints

- Shape model, verbatim: missing = rectangle; `{"kind": "ellipse"}`; `{"kind": "polygon", "points": [[x, y], ...], "round": r}` with 3-8 points, each 0-1, `round` 0-0.5 of the box's shorter side (optional, 0).
- A project without shapes looks exactly as before: no new HTML in cards, no new ffmpeg inputs, no `RENDER_VERSION` / `COMPOSE_VERSION` bump. (Editing the built-in card template changes `hudtheme.layout.fingerprint`, so themed projects re-render once; that is expected.)
- A point is exactly two finite numbers, not booleans. `shapes.problem` (Python) and `validShape` (TS) refuse the same inputs: a section with a bad shape fails the whole render, so the import must never let one through.
- No new dependencies.
- UI text is American English, with `ja` translations; run `npm run extract && npm run compile`. Icon-only buttons use `Tip`; sliders use `Slider`.
- Do not commit unless the user asks (this overrides the skill's commit steps). The working tree has unrelated changes; leave them.
- Python tests run from `src-tauri/src-python` with the system `python`.

## Review Focus

1. A bad `shape` in an imported `.navilayout.json` would be saved and then break the render: the import drops it (Task 4).
2. A corner dragged outside its box: it stops at the edge (Task 4).
3. A shape changed after a render: the composed clip and banner picture are remade, not reused (Tasks 2, 3).
4. Crossed or flattened corners (bow-tie, all in a line): the render finishes, no crash (Task 3).
5. A user's own card style that ignores the new template value: it still draws, as a rectangle (Task 2).

---

### Task 1: Shape rules in Python

**Files:**
- Create: `src-tauri/src-python/services/shapes.py`
- Modify: `src-tauri/src-python/services/page_layout.py` (`_validate_sections`), `services/hudtheme/layout.py` (`Entry`, `_field`)
- Test: `src-tauri/src-python/tests/test_shapes.py`

**Interfaces:**
- Produces: `shapes.problem(shape) -> Optional[str]` (what is wrong, None if valid); `shapes.outline(shape: dict, width: float, height: float) -> list[tuple[float, float]]`; `layout.Entry.shape: Optional[dict] = None`.

- [ ] **Step 1: Write the failing test**

```python
import pytest

from services import shapes
from services.hudtheme import layout
from services.page_layout import side_by_side, validate_layout

SQUARE = {"kind": "polygon", "points": [[0, 0], [1, 0], [1, 1], [0, 1]]}


def test_outline_of_a_rounded_square_and_a_circle():
    points = shapes.outline({**SQUARE, "round": 0.2}, 100, 100)
    assert len(points) == 36
    assert points[0] == pytest.approx((0, 20)) and points[4] == pytest.approx((5, 5)) and points[8] == pytest.approx((20, 0))
    oval = shapes.outline({"kind": "ellipse"}, 200, 100)
    assert len(oval) == 64 and oval[0] == pytest.approx((100, 0)) and oval[16] == pytest.approx((200, 50))


@pytest.mark.parametrize("bad", ["circle", {"kind": "star"}, {"kind": "polygon", "points": [[0, 0], [1, 1]]},
                                 {"kind": "polygon", "points": [[0, 0]] * 9},
                                 {**SQUARE, "points": [[0, 0], [1, 0], [2, 1]]}, {**SQUARE, "round": 0.6},
                                 {**SQUARE, "round": True}, {**SQUARE, "round": -0.1},
                                 {**SQUARE, "points": [[0, 0, 0], [1, 0], [1, 1]]}, {**SQUARE, "points": [[0, 0], [1, 0], [True, 1]]}])
def test_a_bad_shape_is_refused_by_a_section_and_dropped_by_a_banner(bad):
    project = side_by_side()
    project["sections"][0]["shape"] = bad
    with pytest.raises(ValueError, match="section 'pic'"):
        validate_layout(project)
    assert layout.merge({}, {"custom1": {"shape": bad}})["custom1"].shape is None


def test_a_good_shape_is_kept():
    assert layout.merge({}, {"custom1": {"shape": SQUARE}})["custom1"].shape == SQUARE
```

- [ ] **Step 2:** `python -m pytest tests/test_shapes.py -q` → FAIL (no module `services.shapes`).
- [ ] **Step 3: Implement.** `outline`: ellipse = 64 points from the top, clockwise. Polygon with `round` 0: the points times width / height. With `round` > 0, per corner P: `d = min(round * min(width, height), half of each adjacent edge)`, `a` = P moved `d` toward the previous point, `b` = toward the next, then 9 points of the quadratic Bezier `a, P, b` (t = 0/8..8/8); a zero-length edge gives d = 0. Round the returned px to 2 places. `_validate_sections` raises `f"{where}: {problem}"`; `_field` returns the value only when `problem` is None.
- [ ] **Step 4:** `python -m pytest tests/test_shapes.py tests/test_page_layout.py tests/test_hudtheme.py tests/test_hud_fingerprint.py -q` → PASS.

### Task 2: Shaped banners in the video

**Files:**
- Modify: `services/hudtheme/cards.py` (`custom_card`), `services/addons/builtin/default-cards/custom/default.html`
- Test: `tests/test_shapes.py`

**Interfaces:**
- Consumes: `shapes.outline`, `Entry.shape`.
- Produces: template value `outline`: list of `(x, y)` px in the card's `width` x `height`, or None. Always passed.

- [ ] **Step 1: Failing test**

```python
def test_a_shaped_banner_is_clipped_and_a_plain_one_is_unchanged():
    from services.hudtheme import cards, model

    theme = model.load_theme("light")
    plain = layout.merge({}, {"custom1": {"w": 200, "h": 100, "items": []}})["custom1"]
    html = cards.custom_card(theme, plain, {}).html
    assert "clip-path" not in html and "<polygon" not in html
    shaped = cards.custom_card(theme, plain._replace(shape={"kind": "ellipse"}), {}).html
    assert "clip-path:polygon(100px 0px," in shaped and "<polygon" in shaped
```

- [ ] **Step 2:** run it → FAIL on `clip-path`.
- [ ] **Step 3: Implement.** `default-cards/base.css` gives `.card` a `box-shadow` and `border-box`, so clipping `.card` itself would cut the shadow off. Only when `outline`:
  - `.card`: same `width` x `height`, `border:3px solid transparent`, no background, radius or box-shadow, `filter:drop-shadow(0 5px 8px rgba(16,48,78,0.28))`.
  - one child div at left/top -3px, `width` x `height`, `box-sizing:border-box;border:3px solid transparent`, the panel background and `clip-path:polygon(...)`. It holds the items, which stay where they are today.
  - first in that div, an SVG at left/top -3px with `<polygon>` of the outline, `fill="none"`, `stroke=theme.edge`, `stroke-width="6"` (the clip leaves 3px, like today's edge).

  Format numbers with the `g` filter. `custom_card`'s callers (`clip_card`, `themed_leg`, `course_themed`) need no change; check that `course_themed` does not reuse an old picture for changed card HTML.
- [ ] **Step 3b:** `tests/test_hud_fingerprint.py` records the fingerprint of the built-in files; update `RECORDED` for the template change.
- [ ] **Step 4:** `python -m pytest tests/test_shapes.py tests/test_hudtheme.py tests/test_stop_banners.py tests/test_themed_leg.py tests/test_hud_fingerprint.py -q` → PASS.
- [ ] **Step 5: Look at it.** Render one pentagon card with `hudtheme.render.render_cards` to a PNG in the scratchpad: edge follows all five sides, outside is transparent. Compare with a rectangle card: same edge thickness, a similar shadow.

### Task 3: Shaped sections in the video

**Files:**
- Modify: `services/vdoprocessing/videopipeline/page_compose.py` (`_compose_one`)
- Test: `tests/test_page_compose.py`

**Interfaces:**
- Consumes: `shapes.outline`; `section.get("shape")`.

- [ ] **Step 1: Failing test** (reuse `_pixel`; mark `skipif` like its neighbors)

```python
@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
@pytest.mark.parametrize("shape, corner_cut", [({"kind": "ellipse"}, True),
    ({"kind": "polygon", "points": [[0, 0], [1, 1], [1, 0], [0, 1]]}, False),  # bow-tie: only has to render
    ({"kind": "polygon", "points": [[0, 0], [0.5, 0.5], [1, 1]]}, False)])      # flat: only has to render
def test_a_shaped_section_shows_black_outside_its_shape(tmp_path, shape, corner_cut):
    clip = tmp_path / "pic.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=320x180:r=10:d=1",
                    "-pix_fmt", "yuv420p", str(clip)], check=True)
    clips = [Clip(path=str(clip), kind="attraction", duration=1.0)]
    layout = side_by_side()
    plain = page_compose.compose(clips, str(tmp_path), {"layout": layout})[0].path
    layout["sections"][0]["shape"] = shape
    out = page_compose.compose(clips, str(tmp_path), {"layout": layout})[0].path
    assert out not in (str(clip), plain)
    if corner_cut:
        assert _pixel(tmp_path, out, 0, (3, 3))[0] < 40 and _pixel(tmp_path, out, 0, (80, 90))[0] > 200
```

- [ ] **Step 2:** `python -m pytest tests/test_page_compose.py -q` → the ellipse case FAILS on the corner.
- [ ] **Step 3: Implement.** For a section with `shape`: write `stills/<id>_mask.png` (mode L, exactly the evened `box` size, or `alphamerge` fails; outline filled at 4x then downscaled, for smooth edges), add it as a looped input at `fps`, and `alphamerge` it onto the fitted picture before the `overlay`. Advance `n` for the extra input so banner inputs keep the right index.
- [ ] **Step 4:** `python -m pytest tests/test_page_compose.py -q` → PASS.

### Task 4: Shape model in the frontend

**Files:**
- Create: `src/features/page/shapes.ts`
- Modify: `src/features/page/pageModel.ts`
- Test: `tests/features/page/shapes.test.ts`

**Interfaces:**
- Produces:
  - `type Shape = { kind: "ellipse" } | { kind: "polygon"; points: [number, number][]; round?: number }`
  - `type ShapePreset = "rect" | "rounded" | "ellipse" | "polygon" | "slant"`
  - `presetShape(p: ShapePreset): Shape | undefined`: rounded = box corners, round 0.15; polygon = `regularPolygon(5)`; slant = `slanted(0.15)`
  - `regularPolygon(sides: number): Shape`: from the top, clockwise, stretched to fill the box, rounded to 4 places (no `-0`)
  - `slanted(s: number): Shape`: s from -0.4 to 0.4; s >= 0: `[[s,0],[1,0],[1-s,1],[0,1]]`, else `[[0,0],[1+s,0],[1,1],[-s,1]]`
  - `presetOf(shape?: Shape): ShapePreset`
  - `outline(shape: Shape | undefined, w: number, h: number): [number, number][]`: same rule as Python (Task 1 Step 3); rectangle for no shape
  - `movePoint(shape: Shape, at: number, x: number, y: number): Shape`: clamped to 0-1, rounded to 4 places
  - `validShape(v: unknown): v is Shape`
  - `Section.shape?: Shape`, `Banner.shape?: Shape`

- [ ] **Step 1: Failing test**

```ts
import { describe, expect, it } from "vitest";
import { movePoint, outline, presetOf, presetShape, regularPolygon, slanted, validShape } from "../../../src/features/page/shapes";
import { bannersFromHud, hudWithBanners, pageFromTemplate, templateText } from "../../../src/features/page/pageModel";

describe("shapes", () => {
  it("outlines like the video does", () => {
    const p = outline({ ...(presetShape("rounded") as object), round: 0.2 } as never, 100, 100);
    expect(p).toHaveLength(36);
    expect(p[4][0]).toBeCloseTo(5);
    expect(p[4][1]).toBeCloseTo(5);
    expect(outline({ kind: "ellipse" }, 200, 100)[16][0]).toBeCloseTo(200);
  });
  it("knows which preset a shape is", () => {
    for (const p of ["rect", "rounded", "ellipse", "polygon", "slant"] as const) expect(presetOf(presetShape(p))).toBe(p);
    expect(presetOf(slanted(-0.3))).toBe("slant");
    expect(regularPolygon(4)).toEqual({ kind: "polygon", points: [[0.5, 0], [1, 0.5], [0.5, 1], [0, 0.5]] });
  });
  it("keeps a dragged corner inside the box", () => {
    expect(movePoint(regularPolygon(4), 0, 1.4, -2)).toMatchObject({ points: [[1, 0], [1, 0.5], [0.5, 1], [0, 0.5]] });
  });
  it("survives hud.json and a template; a bad one is dropped on import", () => {
    const shape = { kind: "ellipse" } as const;
    const [b] = bannersFromHud({ layout: { custom1: { shape, items: [] } } });
    expect(bannersFromHud(hudWithBanners({}, [b]))[0].shape).toEqual(shape);
    const section = { id: "pic", kind: "pic" as const, x: 0, y: 0, w: 1, h: 1, z: 0, shape: { kind: "star" } as never };
    const read = pageFromTemplate(templateText({ sections: { leg: [section], stop: [] }, banners: [{ ...b, shape: { kind: "star" } as never }], compass: null }));
    if (typeof read === "string") throw new Error(read);
    expect(read.sections.leg[0].shape).toBeUndefined();
    expect(read.banners[0].shape).toBeUndefined();
    const square = [[0, 0], [1, 0], [1, 1], [0, 1]];
    for (const bad of ["circle", { kind: "star" }, { kind: "polygon", points: [[0, 0], [1, 1]] }, { kind: "polygon", points: Array(9).fill([0, 0]) },
      { kind: "polygon", points: [[0, 0], [1, 0], [2, 1]] }, { kind: "polygon", points: square, round: 0.6 }, { kind: "polygon", points: square, round: true },
      { kind: "polygon", points: square, round: -0.1 }, { kind: "polygon", points: [[0, 0, 0], [1, 0], [1, 1]] }, { kind: "polygon", points: [[0, 0], [1, 0], [true, 1]] }])
      expect(validShape(bad)).toBe(false);
  });
});
```

- [ ] **Step 2:** `npm test -- tests/features/page/shapes.test.ts` → FAIL (no module).
- [ ] **Step 3: Implement.** `bannersFromHud` and `pageSections` keep `shape` only when `validShape` (delete the key otherwise); `hudWithBanners` writes it when set.
- [ ] **Step 4:** `npm test -- tests/features/page` and `npx tsc --noEmit` → PASS.

### Task 5: Picking a shape in the editor

**Files:**
- Create: `src/features/page/ShapeControls.tsx` (side panel), `src/features/page/ShapeOutline.tsx` (SVG)
- Modify: `src/features/page/PageLayoutEditor.tsx`, `src/features/page/BannerItemsEditor.tsx`
- Test: `tests/features/page/PageLayoutEditor.test.tsx`

**Interfaces:**
- Produces: `<ShapeControls shape={Shape | undefined} onChange={(s: Shape | undefined) => void} />`; `<ShapeOutline shape={Shape} w={number} h={number} dimOutside?={boolean} />` (absolute, `pointer-events-none`, stroke `currentColor`).

- [ ] **Step 1: Failing test**, in that file's own setup: add a banner, click the button named "Circle", click "Save"; assert the saved `settings.hud.layout.custom1.shape` equals `{ kind: "ellipse" }`.
- [ ] **Step 2:** `npm test -- tests/features/page/PageLayoutEditor.test.tsx` → FAIL (no "Circle").
- [ ] **Step 3: Implement.**
  - `ShapeControls`: heading "Shape", five icon buttons with `Tip` and `aria-label`: Rectangle, Rounded, Circle, Polygon, Slanted. For `polygon` and `rounded` a "Roundness" slider (0-0.5, step 0.01); for `polygon` a "Corners" slider (3-8, resets the points, keeps roundness); for `slant` a "Slant" slider (-0.4..0.4); keep that slider up when the points are the plain box (`slanted(0)` reads as "rounded", and dragging through 0 must not remove the slider). Check how `Slider` reports changes and make one drag one undo step if it offers a commit callback.
  - `PageLayoutEditor`: show it for a selected section or banner (not the compass), `onChange={(shape) => change(id, { shape })}`. A shaped box drops its fill and solid border (keep a dashed 1px bounding box) and draws `ShapeOutline` filled with its tone.
  - `BannerItemsEditor`: for a shaped banner, `ShapeOutline dimOutside` over the canvas, above the items, so cut-off parts show.
- [ ] **Step 4:** the test, then `npx tsc --noEmit` → PASS.

### Task 6: Dragging corners

**Files:**
- Create: `src/features/page/ShapeHandles.tsx`
- Modify: `src/features/page/PageLayoutEditor.tsx`
- Test: `tests/features/page/PageLayoutEditor.test.tsx`

**Interfaces:**
- Consumes: `movePoint`, `ShapeOutline`.
- Produces: `<ShapeHandles shape={Shape} w={number} h={number} onPreview={(s: Shape) => void} onCommit={(s: Shape) => void} />`, nothing for an ellipse.

- [ ] **Step 1: Failing test:** add a banner, click "Polygon", focus the button "Corner 1", press ArrowRight, Save; assert `custom1.shape.points[0]` equals `[0.51, 0]`.
- [ ] **Step 2:** run → FAIL (no "Corner 1").
- [ ] **Step 3: Implement.** One round button per point on the selected box, `className="shape-handle"`, `aria-label` "Corner {n}". Pointer drag with pointer capture: `onPreview` while moving (local state, no history), `onCommit` on release (one undo step). Arrow keys commit 0.01. Give `Rnd` `cancel=".shape-handle"` so a corner drag does not move the box; make sure the editor's Delete / Ctrl+Z listener still works with a handle focused.
- [ ] **Step 4:** `npm test` and `npx tsc --noEmit` → PASS.
- [ ] **Step 5: Strings and docs.** `npm run extract`, fill the `ja` msgstrs for the new strings, `npm run compile`. Add the new files to `.agents/CODEMAP.md` (it has uncommitted edits: only add lines).
- [ ] **Step 6: Check in the app.** In the running app: shape a section and a banner, drag a corner (box must not move), undo, save, reopen. Render one leg with a page layout and compare the frame with the editor.
