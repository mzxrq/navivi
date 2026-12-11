# Kada HUD Theme Add-on Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A `kada` theme add-on in the broadcast-signage look, with Noto Sans JP, that sets up a page layout the first time it is picked.

**Architecture:** The add-on is data only (colors, art, font, `layout.navilayout.json`). The app learns two things: a theme may bring its own card font, and may bring a layout template that `HudThemePicker` copies into `settings.hud` when the project has no custom banners.

**Tech Stack:** Python 3.14 + Playwright card renderer, React 19 + TS, Vitest, pytest.

**Spec:** [2026-12-11-kada-hud-theme-design.md](../specs/2026-12-11-kada-hud-theme-design.md) (look: [hud_redesign_spec.md](../../hud_redesign_spec.md))

## Global Constraints

- Colors: brand `#CC6256`, brand-dark `#A64A3F`, paper `#FAF8F5`, sumi `#221D1B`, muted `#5E5450`, divider `#DDD6CE`.
- Only the `solid` style. No blur, no gradients, no translucent plates, no weight under 500.
- Never overwrite an existing custom banner. Never write `settings.layout` (no page sections).
- No network at render time. Map pin colors are unchanged.
- Template px: legs and stops are 600 high, overview 568. Spec px at 1080 × 0.556 or × 0.526.
- Python runs with the system `python` from `src-tauri/src-python`. UTF-8 without BOM.
- Commit only if the user has asked; no `Co-Authored-By` lines.

## Review Focus

- A project that already has a banner picks Kada: its layout is untouched (Task 3 test).
- A broken template (bad JSON): theme colors change, nothing else (Task 3 test).
- `"font"` points outside the add-on or at a missing file: default font, one warning, no failed render (Task 1 test).
- A long Japanese stop name (`友ヶ島野奈浦桟橋`) stays inside its plate (Task 4 preview).
- A dark project: text stays readable on both red and paper plates (Task 4 preview).

---

### Task 1: A theme can bring its card font

**Files:**
- Modify: `src-tauri/src-python/services/hudtheme/model.py` (`load_theme`), `cards.py` (`Card`, `_card`), `render.py` (`render_cards`, `_new_page`, `_serve_font`), `clip_card.py` (both cache keys)
- Modify: `docs/addons/data.md` (theme section)
- Test: `src-tauri/src-python/tests/addons/test_hud_addons.py`

**Interfaces:**
- Produces: `load_theme(...)["font"]: str` (absolute path or `""`); `Card.font: str = ""` (fourth field, default empty).

- [ ] **Step 1: Write the failing tests** (reuse `_theme_addon` and `addons_dir`)

```python
def _with_font(folder, value):
    data = json.loads((folder / "theme.json").read_text(encoding="utf-8"))
    (folder / "theme.json").write_text(json.dumps({**data, "font": value}), encoding="utf-8")


def test_a_theme_font_reaches_its_cards(addons_dir):
    folder = _theme_addon(addons_dir)
    (folder / "fonts").mkdir()
    shutil.copy(Path(__file__).parents[2] / "assets/fonts/LINESeedJP-Bold.ttf", folder / "fonts/own.ttf")
    _with_font(folder, "fonts/own.ttf")
    theme = model.load_theme("harbor")
    assert theme["font"] == str((folder / "fonts/own.ttf").resolve())
    assert cards.place_card(theme, "1", "Kada").font == theme["font"]


@pytest.mark.parametrize("value", ["../outside.ttf", "fonts/missing.ttf", "theme.json", 5])
def test_a_bad_theme_font_is_ignored(addons_dir, value):
    _with_font(_theme_addon(addons_dir), value)
    (addons_dir / "outside.ttf").write_bytes(b"x")
    assert model.load_theme("harbor")["font"] == ""
```

- [ ] **Step 2:** `python -m pytest tests/addons/test_hud_addons.py -q` — expect FAIL on `theme["font"]`.
- [ ] **Step 3: Implement.**
  - `load_theme`: accept `data.get("font")` only as a string naming an existing `.ttf`/`.otf` whose resolved path is inside the theme folder; else `""`, with a warning when the key is present. Read it before the `dark` branch rebuilds `data`.
  - `_card`: pass `theme.get("font", "")` into `Card`.
  - `render_cards`: take the first non-empty `card.font` (one theme per call). Then `_new_page` also adds `@font-face{font-family:'theme-font';font-weight:100 900;src:url('{_HOST}theme-font')}` and, after `base.css`, `.card{font-family:'theme-font','LINE Seed JP',sans-serif}`; `_serve_font` serves that one URL from the path.
  - `clip_card.py`: add `card.font` to both hashed key strings.
  - `data.md`: one bullet for `font`.
- [ ] **Step 4:** `python -m pytest tests/addons/test_hud_addons.py tests/test_hudtheme.py tests/test_themed_place_card.py -q` — PASS.

### Task 2: `addons_list` sends a theme's layout

**Files:**
- Modify: `src-tauri/src-python/services/cli/addon_commands.py` (`addons_list`), `src/hooks/useAddons.ts` (`Addon`)
- Test: `src-tauri/src-python/tests/addons/test_addon_commands.py`

**Interfaces:**
- Produces: `Addon.layout?: string` — the raw text of `<theme folder>/layout.navilayout.json`; absent for other kinds or an unreadable file.

- [ ] **Step 1: Write the failing test** (`make` and `THEME` are already imported)

```python
def test_a_theme_sends_its_layout_template(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    folder = make(tmp_path, THEME["id"], THEME)
    (folder / "layout.navilayout.json").write_text('{"format": "navivi-page-layout"}', encoding="utf-8")
    found = {a["id"]: a for a in addon_commands.addons_list({})["addons"]}
    assert found[THEME["id"]]["layout"] == '{"format": "navivi-page-layout"}'
    assert "layout" not in found["sea"]
```

- [ ] **Step 2:** `python -m pytest tests/addons/test_addon_commands.py -q` — FAIL with `KeyError: 'layout'`.
- [ ] **Step 3:** Implement (read with `utf-8-sig`; skip on `OSError`/`UnicodeDecodeError`) and add `layout?: string` to `Addon`.
- [ ] **Step 4:** Same command — PASS.

### Task 3: Picking the theme applies the template once

**Files:**
- Modify: `src/features/page/pageModel.ts`, `src/components/ui/settings/HudThemePicker.tsx` (`pick`)
- Test: `tests/components/ui/settings/hudThemePicker.test.ts`

**Interfaces:**
- Consumes: `Addon.layout?: string`; existing `pageFromTemplate`, `hudWithBanners`, `CUSTOM_PREFIX`.
- Produces: `hudWithTemplate(hud: Record<string, unknown>, text: string): Record<string, unknown>`

- [ ] **Step 1: Write the failing tests**

```ts
const template = JSON.stringify({ format: "navivi-page-layout", version: 1, layout: {}, hud: { layout: {
  custom1: { anchor: "top-left", x: 16, y: 14, w: 300, h: 80, items: [] },
  next: { show: false },
} } });

it("adds the template's banners and hides the cards it replaces", () => {
  const out = hudWithTemplate({ theme: "kada", layout: { next: { scale: 2 } } }, template) as any;
  expect(out.layout.custom1).toMatchObject({ x: 16, y: 14, w: 300, h: 80 });
  expect(out.layout.next).toEqual({ scale: 2, show: false });
});

it("leaves a project with its own banner alone", () => {
  const hud = { theme: "kada", layout: { custom9: { items: [] } } };
  expect(hudWithTemplate(hud, template)).toBe(hud);
});

it("ignores a broken template", () => {
  const hud = { theme: "kada" };
  expect(hudWithTemplate(hud, "{")).toBe(hud);
});
```

- [ ] **Step 2:** `npx vitest run tests/components/ui/settings/hudThemePicker.test.ts` — FAIL, `hudWithTemplate` not exported.
- [ ] **Step 3: Implement** `hudWithTemplate` in `pageModel.ts`: banners come from `pageFromTemplate` through `hudWithBanners`; non-custom entries with `show === false` come from the raw JSON and are merged over the project's entry. `console.warn` on a broken template. In `pick`, when `next` is an add-on id with `layout`, pass `hudForTheme(...)` through it.
- [ ] **Step 4:** Same command, then `npx tsc --noEmit` — PASS, no errors.

### Task 4: The `kada` add-on

**Files:**
- Create: `addons/kada/` — `addon.json`, `theme.json`, `scene.svg`, `scene_dark.svg`, `pattern.svg`, `layout.navilayout.json`, `fonts/NotoSansJP.ttf`, `fonts/OFL.txt`
- Test: `src-tauri/src-python/tests/addons/test_kada_addon.py`

**Interfaces:**
- Consumes: `"font"` (Task 1), the template file name (Task 2), `show: false` handling (Task 3).

- [ ] **Step 1: Get the font** (a network download): `NotoSansJP[wght].ttf` and `OFL.txt` from `github.com/google/fonts`, folder `ofl/notosansjp`. Save as `fonts/NotoSansJP.ttf` and `fonts/OFL.txt`.
- [ ] **Step 2: Write the failing test**

```python
KADA = Path(__file__).resolve().parents[4] / "addons" / "kada"


def test_the_kada_template_loads_cleanly(monkeypatch, tmp_path, caplog):
    shutil.copytree(KADA, tmp_path / "kada")
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    theme = model.load_theme("kada")
    assert theme["font"].endswith("NotoSansJP.ttf")
    template = json.loads((KADA / "layout.navilayout.json").read_text(encoding="utf-8"))
    entries = layout.merge(theme["layout"], template["hud"]["layout"])
    assert "dropped" not in caplog.text and "ignored" not in caplog.text and "using the default" not in caplog.text
    assert [n for n in ("next", "leg_banner", "totals", "place") if entries[n].show] == []
    assert entries["remaining"].show and entries["compass"].show
    assert layout.custom_for(entries, "legs") and layout.custom_for(entries, "stops") and layout.custom_for(entries, "overview")
    assert template["layout"] == {}
```

- [ ] **Step 3:** `python -m pytest tests/addons/test_kada_addon.py -q` — FAIL, no folder.
- [ ] **Step 4: `addon.json` and `theme.json`.** `{"id": "kada", "name": "Kada", "version": "1.0.0", "api": 1, "kind": "theme"}`. `theme.json` has every color key of `services/addons/builtin/light/theme.json`: `panel`/`paper` paper, `ink`/`primary` sumi, `muted` muted, `accent`/`gold` brand, `pattern_dark` divider, `edge` white; `mode_colors` as light; `dark` repeats `colors` and `mode_colors`; `"font": "fonts/NotoSansJP.ttf"`. `scene.svg` / `scene_dark.svg`: a flat 110×76 picture; `pattern.svg`: same `<pattern id="$id">` form as `addons/sea/pattern.svg`, drawing nothing.
- [ ] **Step 5: The template.** Seven banners:

| id | `on` | Anchor area | Items | Plate |
|---|---|---|---|---|
| `custom1` destination | legs | top left | `stop_number` (next), text `つぎは`, text source `place_name` | brand |
| `custom2` previous | legs | under 1 | `stop_number` (`which: "prev"`), text source `recent_place` | brand-dark |
| `custom3` segment | legs | bottom right | text `区間距離`, `leg_distance`, text `所要時間`, `leg_time` | paper |
| `custom4` total | overview | bottom right | text `合計距離`, `distance_left`, text `合計時間`, `time_left` | paper |
| `custom5` course tag | overview | above 4 | text `周回` | brand-dark |
| `custom6` spot | stops | top left | `stop_number`, text source `place_name` | brand |
| `custom7` heading label | overview | top right | text `全体マップ` | brand |

  Each banner: `paint.fill.color` = plate color (this sets white or dark text), `shape` = rectangle polygon with `"round": 0.04`, `decor` = one self-contained `<div>`: paper plates get a brand top border and a dark bottom strip; red plates the bottom strip only. Plus `next`, `leg_banner`, `totals`, `place` as `{"show": false}`. `layout` is `{}`.
- [ ] **Step 6:** `python -m pytest tests/addons/test_kada_addon.py -q` — PASS.
- [ ] **Step 7: Pack and check:** `python main.py addon_check ../../addons/kada`, then `python ../../docs/addons/pack.py ../../addons/kada <scratch>/kada.nvv.addon`.
- [ ] **Step 8: Look at it.** Install the package, pick Kada in a copy of a real project, open Page layout > Preview for leg, overview and stop, once light and once dark. Compare with the spec: plates opaque, text inside, long names fit, nothing overlaps `remaining`, `compass`, `title` or `modes`. Adjust the template until so.
- [ ] **Step 9:** `python -m pytest -q`, `npm test`, `npx tsc --noEmit` — all pass. Update `.agents/CODEMAP.md` (theme `font`, layout template).
