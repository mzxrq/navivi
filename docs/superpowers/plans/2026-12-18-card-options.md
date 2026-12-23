# Card Options Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One whole-video card look (Solid, Glass, Minimal, Bold; card and text color; corners; Next stop lines), Solid by default for new projects, "Save as my look", and subtitles that move clear of cards.

**Architecture:** The look is a record at `settings.hud.cards`. Python reads it once (`hudtheme/look.py`), carries it inside the loaded theme, and the card drawing applies it as theme colors plus CSS classes on the card page, so templates barely change. Leg cards pick it up through step 2a's `redraw_cards` (no map render); overview, ending and place clips through their normal render. A small shared rule (Python and a TypeScript twin) moves a subtitle above or below the cards on screen during its cue.

**Tech Stack:** Python 3.14 + Jinja2 card templates rendered in headless Chromium; React 19 + TS, Lingui; Vitest; pytest.

**Spec:** `docs/superpowers/specs/2026-12-18-card-options-design.md`

## Global Constraints

- `settings.hud.cards` shape: `{"look": "solid"|"glass"|"minimal"|"bold", "card"?: "#rrggbb", "text"?: "#rrggbb", "corners"?: "square"|"rounded"|"pill", "next"?: {"heading"?: bool, "previous"?: bool, "number"?: bool}}`.
- No `cards` key, or an unusable value, means **Bold**: a project made before this step must draw byte-identical card HTML to today.
- Factory look for new projects: `{"look": "solid", "corners": "rounded"}`. "Save as my look" stores the current record app-wide in `db.appSettings` key `my_card_look`; a new project starts from that, else the factory look.
- The look applies to the cards with a box: `title`, `totals` (incl. remaining), `modes`, `next`, `place`. Not to `strip`, `compass`, `ferry`, `leg_rail`, or user-made `custom` banners.
- Look values: Solid = card `#FFFFFF`, text from `model._text_on(card)`, heading `#5F6368` on light cards, no border, shadow `0 4px 14px rgba(0,0,0,.25)`. Glass = card `#2A2E37` at 92% opacity, text `#FFFFFF`, heading `#D4D8E0`, `1px solid rgba(255,255,255,.35)` edge, shadow `0 4px 14px rgba(0,0,0,.35)` plus a top shine `inset 0 1px 0 rgba(255,255,255,.2)`. Minimal = no background, no border, no box shadow, text `#FFFFFF`, text shadow `0 2px 6px rgba(0,0,0,.9), 0 0 2px #000`. Bold = today's drawing, untouched.
- Custom `card` color applies to Solid and Glass; custom `text` color to Solid, Glass and Minimal. The number circle always keeps its map pin color.
- Corners: square = 4px, rounded = each template's own radius (today's), pill = 999px.
- The wave pattern strip (`svg[data-wave]`) shows only in Bold.
- Subtitle gap above/below a card: 16 px of a 1080-high frame. Subtitle horizontal band for the overlap test: x 320–1600.
- The exported `.srt` stays plain: index, timing, text. No styling tags.
- Do not bump `layout.RENDER_VERSION`; do not regenerate golden frames (`NAVIVI_UPDATE_GOLDENS`). Changing the look must not re-render walking legs.
- Approved wording only (spec's table, English and Japanese). "Corners" and "Bold" get Lingui context `card look` because the catalogs already use them with other meanings.
- Repo rules: icons only via `src/components/ui/icons.tsx`; no `font-mono`/`uppercase`/`tracking-widest`; American English; lean comments (why-notes go in `.agents/CODEMAP.md` and `.agents/pymap/…`); edit with Edit/Write, UTF-8 without BOM; `npm run extract && npm run compile` after strings; Python modes keep the JSON stdout contract.

## Review Focus

1. An existing project with no `hud.cards` (or a classic project with no `hud`) renders exactly as before: same card HTML, same leg fingerprint, goldens untouched.
2. A hand-edited or corrupt `hud.cards` (`"look": "neon"`, `"card": "red"`, `"corners": 3`, `"next": "yes"`) falls back field by field to Bold/defaults without an error.
3. A subtitle never leaves the frame: when the cards can't be cleared (stacked cards, very tall card), it stays where it was.
4. A card that is hidden, or not on screen during the cue, does not move the subtitle; a middle-positioned subtitle never moves.
5. Changing the look on a project whose legs still have cards baked into the video (before step 2a) does not fail; the existing "Make cards editable" banner still shows.

---

### Task 1: The look record in Python

**Files:**
- Create: `src-tauri/src-python/services/hudtheme/look.py`
- Test: `src-tauri/src-python/tests/test_card_look.py`

**Interfaces:**
- Produces:
  - `class Look(NamedTuple)`: `name: str = "bold"`, `card: Optional[str] = None`, `text: Optional[str] = None`, `corners: str = "rounded"`, `heading: bool = True`, `previous: bool = True`, `number: bool = True`.
  - `LOOKS = ("solid", "glass", "minimal", "bold")`, `CORNERS = ("square", "rounded", "pill")`, `BOXED = ("title", "totals", "modes", "next", "place")`.
  - `read_look(value) -> Look`: any input; each bad field falls back to its default on its own.
  - `themed(theme: Dict, look: Look) -> Dict`: a copy of the loaded theme with the colors the look changes (`panel`, `text`, `ink`, `gold`); Bold returns `theme` unchanged.
  - `page_class(look: Look) -> str`: `""` for Bold with rounded corners, else e.g. `"look-solid corners-pill"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_missing_or_broken_is_bold():
    assert read_look(None) == Look()
    assert read_look({"look": "neon", "card": "red", "corners": 3, "next": "yes"}) == Look()

def test_fields_fall_back_one_by_one():
    got = read_look({"look": "glass", "card": "red", "text": "#112233", "corners": "pill", "next": {"previous": False}})
    assert got == Look(name="glass", text="#112233", corners="pill", previous=False)

def test_solid_colors():
    theme = {"panel": "#111111", "text": "#FFFFFF", "ink": "#FFFFFF", "gold": "#E6E6E6"}
    out = themed(theme, Look(name="solid"))
    assert (out["panel"], out["text"], out["gold"]) == ("#FFFFFF", "#1A1A1A", "#5F6368")
    assert themed(theme, Look(name="solid", card="#203040"))["text"] == "#FFFFFF"

def test_bold_untouched_and_classes():
    theme = {"panel": "#FFFFFF", "text": "#1A1A1A", "ink": "#1A1A1A", "gold": "#1A1A1A"}
    assert themed(theme, Look()) is theme
    assert page_class(Look()) == ""
    assert page_class(Look(name="minimal", corners="square")) == "look-minimal corners-square"
```

- [ ] **Step 2: Run them, expect FAIL** — `cd src-tauri/src-python && python -m pytest tests/test_card_look.py -q` (ImportError).
- [ ] **Step 3: Implement `look.py`** with the values from Global Constraints; reuse `model._text_on` for Solid's default text color; colors validated with the `#rrggbb` rule `model._hexes` uses.
- [ ] **Step 4: Run them, expect PASS.**
- [ ] **Step 5: Commit** `feat: the card look record`.

---

### Task 2: Cards drawn in the look

**Files:**
- Modify: `services/hudtheme/model.py` (`load_theme` gains `look=None`, stores `read_look(look)` as `theme["look"]`)
- Modify: `services/hudtheme/cards.py` (`_card`: for kinds in `BOXED`, draw with `themed(theme, look)` and pass the page class on the `Card`)
- Modify: `services/hudtheme/render.py` (put `Card.look_class` on the page's `<body>` class)
- Modify: `services/addons/builtin/default-cards/base.css` (look and corner rules, scoped `body.look-… .card`; hide `svg[data-wave]` outside Bold)
- Modify: `services/addons/builtin/default-cards/next/default.html` (heading, previous and badge shown per `theme.look`; no badge → text starts at the left padding)
- Modify: every `model.load_theme(...)` call that passes `palette=` (themed_leg.py, clip_card.py ×2, layout_preview.py ×2, outro_themed.py, route2vdo.py, cli/card_commands.py) to also pass `look=hud.get("cards")`
- Test: `tests/test_card_look.py`

**Interfaces:**
- Consumes: Task 1's `Look`, `read_look`, `themed`, `page_class`, `BOXED`.
- Produces: `model.load_theme(theme_id, dark=False, scene=None, palette=None, look=None) -> Dict` with key `"look": Look`; `Card` gains a last field `look_class: str = ""`.

- [ ] **Step 1: Write the failing tests** (build a theme with `model.load_theme("light", look=...)`, draw with `cards.next_card` / `cards.totals_card`):
  - `test_no_look_draws_todays_html`: `load_theme("light")` and `load_theme("light", look=None)` give `next_card` HTML equal to the HTML from `load_theme("light", look={"look": "bold"})`, and `look_class == ""`.
  - `test_solid_next_card`: `look={"look": "solid"}` → `look_class == "look-solid corners-rounded"`, the HTML contains `background:#FFFFFF`.
  - `test_next_lines_off`: `look={"look": "solid", "next": {"heading": False, "number": False}}` → the heading text and the badge glyph are absent from the HTML; with `previous=False` the previous label is absent.
  - `test_strip_and_compass_ignore_the_look`: `strip_card` / `compass_card` → `look_class == ""`.
  - `test_every_palette_caller_passes_the_look`: for each file in the list above, every `load_theme(` call that has `palette=` also has `look=` (read the source text).
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** CSS uses `!important` only where the template sets the property inline. Glass background: `color-mix(in srgb, var(--card) 92%, transparent)` with `--card` set from `theme.panel` on the card root by `_card`'s data, or the equivalent; a top shine as given. Pill corners: `border-radius:999px`.
- [ ] **Step 4: Run, expect PASS;** then `python -m pytest tests/test_golden_frames.py -q` must give the same result as on `main` (3 known failures on this PC, no new ones).
- [ ] **Step 5: Add a `## look` note** to `.agents/pymap/services/hudtheme/cards.md` (how the look reaches the page) and commit `feat: cards drawn in the chosen look`.

---

### Task 3: A look change redraws, never re-renders legs

**Files:**
- Modify: `services/hudtheme/layout.py` (`fingerprint` gains `legs: bool = False`; with it, `cards` is dropped from the hashed hud the same way `text_scale` is)
- Modify: the leg callers of `fingerprint` (route2vdo.py, themed_leg.py's `hud["fingerprint"]` source) to pass `legs=True`; overview/finale callers keep the full hash
- Modify: `services/hudtheme/clip_card.py` (place/banner picture cache keys include `hud.get("cards")`)
- Modify: `services/cli/card_commands.py` (`redraw_cards` draws with the project's look; a project without `.cards.json` files returns success with 0 redrawn)
- Test: `tests/test_card_look.py`, `tests/test_redraw_cards.py`

**Interfaces:**
- Produces: `layout.fingerprint(..., legs: bool = False) -> str`.

- [ ] **Step 1: Write the failing tests:**
  - `test_leg_fingerprint_ignores_the_look`: two job configs differing only in `settings.hud.cards` → equal `fingerprint(..., legs=True)`, different `fingerprint(...)`.
  - `test_redraw_uses_the_look`: extend `test_redraw_cards.py`'s fixture with `hud.cards = {"look": "minimal"}`; the redrawn next-card picture differs from the Bold one (compare bytes).
  - `test_redraw_without_card_files`: a project with no `.cards.json` → `{"success": True, ...}` and 0 redrawn.
  - `test_place_card_cache_follows_the_look`: the cache key for the place card changes when `hud.cards` changes.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run them and `tests/test_redraw_cards.py tests/test_card_clip.py`, expect PASS.**
- [ ] **Step 5: Commit** `feat: a card look change redraws the leg cards only`.

---

### Task 4: Subtitles clear of cards in the export; the .srt stays plain

**Files:**
- Create: `services/localization/card_clearance.py`
- Modify: `services/vdoprocessing/vdoexporter.py` (`write_caption_ass` / `_cue_events`: each cue's `margin_v` goes through `clear_margin` with the cards on screen during the cue; boxed cues the same, before `build_box`)
- Test: `tests/test_card_clearance.py`, `tests/test_timeline_export.py`

**Interfaces:**
- Produces:
  - `Box = Tuple[float, float, float, float]` (x, y, width, height in px of a 1920x1080 frame).
  - `clear_margin(position: str, margin_v: float, block_h: float, cards: Sequence[Box]) -> float`: returns the margin to use. Bottom: raise above every card overlapping the band x 320–1600 and the subtitle's rows, gap 16, repeating until clear; top: lower below them the same way; middle: unchanged. If the result would put the block outside 0–1080, return `margin_v` unchanged.
  - `cards_during(overlays: Sequence[Dict], start: float, end: float) -> List[Box]`: card overlays (`kind == "card"`, not hidden) whose time overlaps the cue, scaled to 1920x1080 from their `frame`.

- [ ] **Step 1: Write the failing tests** (the same table is reused by Task 6's TypeScript twin; keep the values):

```python
CASES = [  # position, margin_v, block_h, cards, expected
    ("bottom", 75, 60, [], 75),
    ("bottom", 75, 60, [(1500, 950, 400, 116)], 1080 - 950 + 16),      # card bottom right, in the band
    ("bottom", 75, 60, [(1650, 950, 250, 116)], 75),                    # right of the band
    ("bottom", 75, 60, [(1500, 950, 400, 116), (1500, 820, 400, 110)], 1080 - 820 + 16),  # stacked
    ("bottom", 75, 60, [(300, 40, 1300, 1000)], 75),                    # cannot clear: stays
    ("top", 75, 60, [(100, 40, 600, 120)], 40 + 120 + 16),
    ("middle", 0, 60, [(0, 500, 1920, 100)], 0),
]
```

  plus `test_cards_during_skips_hidden_and_off_screen`, and `test_srt_is_plain`: `VideoExporter.cues_to_srt` on cues carrying a `style` (color, box, position top) gives only index, `HH:MM:SS,mmm --> HH:MM:SS,mmm` and text lines; no `{\`, `<font`, `<b>`.
- [ ] **Step 2: Run, expect FAIL** (the .srt test may already pass: keep it as a guard).
- [ ] **Step 3: Implement**, block height from the cue's line count × its font size × 1.25 when it has no box, `build_box`'s height when it has one; per-cue margin goes in the Dialogue line's MarginV field (unboxed) or into the box position (boxed).
- [ ] **Step 4: Run them and `tests/test_timeline_export.py tests/test_export_options.py`, expect PASS.**
- [ ] **Step 5: pymap note** for `card_clearance.py`; commit `feat: subtitles move clear of the cards in the video`.

---

### Task 5: The look in the app: model, my look, new projects, redraw

**Files:**
- Create: `src/features/editor/cardLook.ts`
- Modify: `src/hooks/useWorkspace.tsx` (a new project's `settings.hud` starts as `{ theme: "light", cards: <my look or factory> }`)
- Modify: `src/features/editor/useCardRedraw.ts` (runs on a change of `hud.text_scale` **or** `hud.cards`, same single-flight)
- Test: `tests/features/editor/cardLook.test.ts`

**Interfaces:**
- Produces:
  - `type CardLookName = "solid" | "glass" | "minimal" | "bold"`, `type Corners = "square" | "rounded" | "pill"`.
  - `type CardLook = { look: CardLookName; card?: string; text?: string; corners?: Corners; next?: { heading?: boolean; previous?: boolean; number?: boolean } }`.
  - `FACTORY_LOOK: CardLook = { look: "solid", corners: "rounded" }`.
  - `lookOf(hud: Record<string, unknown> | undefined): CardLook` — missing or bad → `{ look: "bold" }` (mirror of `read_look`).
  - `MY_LOOK_KEY = "my_card_look"`, `loadMyLook(): Promise<CardLook | null>`, `saveMyLook(look: CardLook): Promise<void>` on `db.appSettings`.
  - `newProjectLook(): Promise<CardLook>` → my look, else `FACTORY_LOOK`.

- [ ] **Step 1: Write the failing tests:** `lookOf(undefined)` and `lookOf({cards: {look: "neon"}})` → `{look: "bold"}`; `lookOf({cards: {look: "glass", card: "red", corners: "pill"}})` → `{look: "glass", corners: "pill"}`; `newProjectLook()` → `FACTORY_LOOK` with an empty store and the saved one after `saveMyLook`; a new project from `useWorkspace` gets `settings.hud.cards` equal to `newProjectLook()`; `useCardRedraw` calls `redraw_cards` once after `hud.cards` changes and not on mount.
- [ ] **Step 2: Run, expect FAIL** — `npx vitest run tests/features/editor/cardLook.test.ts`.
- [ ] **Step 3: Implement.** Find where `DefaultSettings` becomes a new project's settings and await `newProjectLook()` there; opening an existing project never adds `cards`.
- [ ] **Step 4: Run, expect PASS; `npx tsc --noEmit` clean.**
- [ ] **Step 5: CODEMAP entry for `cardLook.ts`; commit** `feat: card look settings, my look and the new project default`.

---

### Task 6: Card look panel and subtitles clear of cards in the preview

**Files:**
- Modify: `src/features/editor/Inspector.tsx` (`CardSection`: a "Card look" group above Text size)
- Create: `src/utils/cardClearance.ts` (TypeScript twin of `clear_margin`)
- Modify: `src/features/editor/Preview.tsx` (`SubtitleOverlay` gets the card boxes on screen now and uses `clearMargin`)
- Modify: `src/locales/{en,ja}/messages.po` (via extract + the spec's Japanese)
- Test: `tests/features/editor/cardLookPanel.test.tsx`, `tests/utils/cardClearance.test.ts`

**Interfaces:**
- Consumes: Task 5's `CardLook`, `lookOf`, `saveMyLook`; Task 4's rule and case table.
- Produces: `clearMargin(position: "top" | "middle" | "bottom", marginV: number, blockH: number, cards: Array<[number, number, number, number]>): number`.

- [ ] **Step 1: Write the failing tests:**
  - `cardClearance.test.ts`: Task 4's `CASES` table, same expected values.
  - `cardLookPanel.test.tsx`: picking Glass calls `updateSettings` with `hud.cards.look === "glass"` and keeps `text_scale`; the "Next stop card shows" switches appear only when the selected card is a Next stop card; Card color is disabled for Minimal; "Save as my look" calls `saveMyLook` with the current record; "Reset to the look" removes `card` and `text` and keeps `look` and `corners`; the panel shows the hint "Subtitles move above cards on their own."
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Controls: `Segmented` for Card look and Corners (labels Solid, Glass, Minimal, Bold with context `card look`; Square, Rounded, Pill; "Corners" with context `card look`), the existing `ColorSwatches` for Card color and Text color, checkboxes for the three Next stop lines, two buttons. The look is whole-video: it ignores the Apply to switch. Strings exactly as the spec's table; then `npm run extract`, fill the ja `msgstr`s from the spec, `npm run compile`.
- [ ] **Step 4: Run, expect PASS; `npx tsc --noEmit` and `npx vitest run` green.**
- [ ] **Step 5: CODEMAP entries; commit** `feat: card look panel; subtitles clear of cards in the preview`.

---

### After the last task

Headless render of the Shirahama copy (`~/Documents/Navivi/Workspaces/shirahama_cards_test`, Kokoro voice, `NAVIVI_BIN_DIR` pointing at the main checkout's `bin`) with `hud.cards = {"look": "solid"}`: export, take frames from a leg with a Next stop card and a subtitle, and put them on canvas board 18 for the user, beside the Bold frame already there.
