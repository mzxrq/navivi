# Banner Item Style Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every item inside a banner gets its own properties in the "Banner items" dialog: text size, weight, text color, background color and shape, shown in the dialog and in the rendered video.

**Architecture:** One optional `style` object on `Item`, saved in hud.json with the item. Python validates it (`hudtheme/layout.py`), turns it into one CSS string per item (`hudtheme/cards.py`), and the default banner template appends that string to each item's `style`. The dialog gets a property panel to the right of the canvas that reuses the banner-level controls.

**Tech Stack:** React 19 + TS, Lingui, Vitest; Python, Jinja, pytest.

**Spec:** the request of 2026-12-11 (screenshot of the dialog: "there is no property bar inside such as font size, weight, background color, shape"). Read `docs/agents/frontend-ui.md` before Task 3.

## Decisions (change any before implementation)

| Decision | Choice | Why |
|---|---|---|
| Font size | A multiplier of today's automatic size, 0.5 to 2 (default 1) | Survives resizing the box; text that gets too wide still shrinks (`.fit`) |
| Weight | Bold (700) or Black (900) only | The only weights bundled (`hudtheme/render.py` `_FONTS`); others need a new font file |
| Text color | Included, although not asked for | A dark background is unreadable without it. Unset on a background = contrast color picked automatically |
| Which items | Background and shape: every item, add-on components too. Size, weight, color: text, counter, stop number | Icons, pictures and add-on parts draw their own content |

## Global Constraints

- `style` shape, used identically in TS and Python: `{ size?: 0.5..2, weight?: 700 | 900, color?: "#rrggbb", fill?: Fill, shape?: Shape }`.
- A bad `style` key is dropped alone (Python logs a warning). The item stays.
- An item with no `style` renders byte-identical HTML to today. If a golden would change, stop and ask.
- Reuse `validFill`/`validShape` (TS) and `paint.fill_problem`/`shapes.problem` (Python). No new validators for these.
- UI text is American English; run `npm run extract && npm run compile` and add the ja strings.

## Review Focus

- An imported or hand-edited layout with a broken `style.shape`: the editor opens and the video renders, without that shape.
- A long counter value with size 2: it shrinks to fit instead of running out of the box.
- A stop number with a background or shape: it replaces the pin circle's color and white ring, with no half-clipped ring.
- The counter's small unit text ("km") follows the chosen color.
- A user or add-on `custom/*.html` template that ignores `style`: renders as before (known limit, only the built-in template is changed).

---

### Task 1: The `style` field and its validation

**Files:**
- Modify: `src/features/page/pageModel.ts` (`Item`, `bannersFromHud`)
- Modify: `src-tauri/src-python/services/hudtheme/layout.py` (`_items`)
- Test: the existing Vitest file for `pageModel`; `src-tauri/src-python/tests/test_themed_leg.py`

**Interfaces:**
- Produces: `interface ItemStyle { size?: number; weight?: 700 | 900; color?: string; fill?: Fill; shape?: Shape }`, `Item.style?: ItemStyle`.
- Produces: `layout._items` returns items whose `style`, when present, holds only valid keys.

- [ ] **Step 1: Write the failing tests**

```ts
it("keeps a good item style and drops only the bad keys", () => {
  const style = { size: 1.5, weight: 700, color: "#112233", fill: { color: "#FFFFFF" } };
  const hud = { layout: { custom1: { items: [{ type: "text", x: 0, y: 0, w: 1, h: 1, style: { ...style, shape: { kind: "nope" } } }] } } };
  const [banner] = bannersFromHud(hud);
  expect(banner.items[0].style).toEqual(style);
  expect((hudWithBanners({}, [banner]).layout as any).custom1.items[0].style).toEqual(style);
});
```

```python
def test_a_bad_item_style_key_is_dropped_alone():
    box = {"type": "text", "text": "a", "x": 0, "y": 0, "w": 1, "h": 1}
    good = {"size": 1.5, "weight": 700, "color": "#112233", "fill": {"color": "#FFFFFF"}}
    (item,) = layout._items("custom1", [{**box, "style": {**good, "shape": {"kind": "nope"}}}])
    assert item["style"] == good
    for bad in ({"size": 9}, {"weight": 400}, {"color": "red"}, {"fill": {}}):
        (item,) = layout._items("custom1", [{**box, "style": bad}])
        assert "style" not in item
```

- [ ] **Step 2: Run them and see them fail**

Run: `npm test` and `cd src-tauri/src-python; python -m pytest tests/test_themed_leg.py -q`
Expected: both new tests FAIL (the bad keys are still there).

- [ ] **Step 3: Implement**

TS: `const cleanStyle = (item: Item): Item`, applied to `e.items` in `bannersFromHud`. Python: `_style(value) -> dict`, called from `_items`. In both, an empty result removes `style`.

- [ ] **Step 4: Run both again.** Expected: PASS.

- [ ] **Step 5: Commit** `feat: save a style on banner items`

### Task 2: The video draws the style

**Files:**
- Modify: `src-tauri/src-python/services/hudtheme/cards.py` (`custom_card`, `_look`)
- Modify: `src-tauri/src-python/services/addons/builtin/default-cards/custom/default.html`
- Test: `src-tauri/src-python/tests/test_themed_leg.py`

**Interfaces:**
- Consumes: validated `item["style"]` from Task 1.
- Produces: each shown item has `css: str` ("" when unstyled); the template appends `{{ it.css }}` last in every item branch's `style` attribute.

- [ ] **Step 1: Write the failing test**

```python
def test_a_banner_item_is_drawn_with_its_style():
    style = {"size": 2, "weight": 700, "color": "#112233", "fill": {"color": "#445566"},
             "shape": {"kind": "polygon", "points": [[0, 0], [1, 0], [0.5, 1]]}}
    entry = layout.merge({"custom1": {"w": 306, "h": 106, "items": [
        {"type": "text", "text": "a", "x": 0, "y": 0, "w": 1, "h": 1, "style": style}]}})["custom1"]
    html = cards.custom_card(model.load_theme("sea"), entry, {}).html
    for part in ("font-size:120px", "font-weight:700", "color:#112233", "background:#445566", "clip-path:polygon("):
        assert part in html
```

(Item height is 100 px: today's size is 60, times 2.) Also assert an unstyled item's HTML is unchanged: build it before editing the template and compare.

- [ ] **Step 2: Run it and see it fail.** `python -m pytest tests/test_themed_leg.py -q`

- [ ] **Step 3: Implement `_item_css(item: dict, w: float, h: float) -> str` in `cards.py`**

- Move the gradient string and the `model._text_on` contrast pick out of `_look` into one helper, used by both.
- `font-size` = the template's own size for that type (`h * 0.6`; script sources use its `fs` formula; stop number `min(w, h) * 0.45`) times `size`. Emit it only when `size` is set.
- Polygon points come from `shapes.outline(shape, w, h)`; stop number uses its square `min(w, h)`.
- Stop number with `fill` or `shape`: also add `border:0`.
- Check `.u` in `base.css` and the card styles for a fixed color; if there is one, make it inherit under a styled item.

- [ ] **Step 4: Run the whole file, then `python -m pytest -q`.** Expected: PASS, no golden changed. The template is part of `layout.fingerprint`, so themed videos remake themselves once; no `RENDER_VERSION` bump.

- [ ] **Step 5: Commit** `feat: draw banner item styles in the video`

### Task 3: The property panel in the dialog

**Files:**
- Create: `src/features/page/ItemStyleControls.tsx`
- Modify: `src/features/page/BannerItemsEditor.tsx`
- Modify: `src/locales/{en,ja}/messages.po`, `.agents/CODEMAP.md`

**Interfaces:**
- Consumes: `ItemStyle` (Task 1); `FillControls` (`PaintControls.tsx`), `ShapeControls`, `ColorPicker`, `Select`, `Slider`.
- Produces: `ItemStyleControls({ type, style, onChange }: { type: Item["type"]; style: ItemStyle | undefined; onChange: (s: ItemStyle | undefined) => void })`.

- [ ] **Step 1: Build `ItemStyleControls`**

Size slider (0.5 to 2, step 0.1, shown as %), weight select (Bold, Black), "Text color" toggle with `ColorPicker`, `FillControls` labeled "Background", `ShapeControls`. The first three only for `text`, `counter`, `stop_number`. Unset values are removed, not stored as defaults.

- [ ] **Step 2: Lay out the dialog**

Widen to `w-[880px]`. Canvas on the left, a 240px scrolling column on the right with the panel (empty state: "Select an item to change its look"). The existing "Shows" / "Shows for" / Delete row stays under the canvas.

- [ ] **Step 3: Make the canvas preview match**

Each `Rnd` shows size (artboard px times `W / bw`), weight, color, background (`fillCss`) and shape (CSS `clip-path` from `outline()`, on an inner div so the resize handles stay usable). Replace the fixed `text-[12px]` with the automatic size, `0.6 * item height`. Put `banner.paint.fill` behind the canvas when set, so text colors can be judged.

- [ ] **Step 4: Check**

Run: `npm run extract && npm run compile`, `npx tsc --noEmit`, `npm test`.
Expected: clean. Then in `npm run tauri dev`: style a text and a counter, press Done, reopen (values kept), press Cancel after a change (nothing kept), render a preview and compare it with the dialog.

- [ ] **Step 5: Commit** `feat: item properties in the banner items editor`
