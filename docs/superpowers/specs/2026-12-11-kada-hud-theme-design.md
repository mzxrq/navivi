# Design: "Kada" theme add-on with a built-in page layout

Date: 2026-12-11. Source of the look: [hud_redesign_spec.md](../../hud_redesign_spec.md).

## Intent

A theme add-on that gives route videos the broadcast signage look of the spec, readable on a phone. Picking it also
sets up a page layout, once, which the user can then change like any layout of their own.

**Two tasks:** (1) the theme add-on with its HTML banner decorations, (2) the layout template inside it and the app
change that applies it.

## Goals

- `solid` style of the spec: brand `#CC6256`, opaque plates, crisp borders, hard drop shadow, weights 700 / 900.
- One `.nvv.addon` file of kind `theme`; no import step.
- Cards of this theme use Noto Sans JP, carried inside the add-on (OFL); nothing is downloaded at render time.
- After the first apply the layout belongs to the project and is edited in Page layout.

## Not doing

- The `signboard` and `telop` styles.
- A reset button, a template picker, new banner item types, a new data schema.
- **Anti-goal:** overwriting or deleting a layout the user already has.

## Approaches

| Approach | Trade-off |
|---|---|
| A. Theme plus one card style file per built-in card | Closest to the spec and keeps all live data, but cards cannot be rearranged in Page layout, and needs a second add-on (`card-style`) |
| B. A `.navilayout.json` the user imports by hand | No app change, but an extra step and no theme colors |
| **C. Theme add-on that carries the template (picked)** | One file, editable afterwards; needs a small app change; banners match the spec less exactly than A |

## Design

### The add-on: `addons/kada/` (beside `addons/sea/`)

```
addon.json                 {"id": "kada", "kind": "theme", ...}
theme.json                 spec colors; "dark" repeats them (the spec has no dark variant)
scene.svg, scene_dark.svg, pattern.svg
layout.navilayout.json     the template
fonts/NotoSansJP.ttf       variable font, all weights; fonts/OFL.txt beside it
```

Packed with `docs/addons/pack.py`.

### The template

The existing format (`navivi-page-layout`, version 1, see `templateText` in `src/features/page/pageModel.ts`),
with **no sections**: banners are drawn straight on the normal full-frame leg, and `settings.layout` is never written.
Each banner has its items and a `decor` HTML string (the plate: self-contained, no scripts, at most 100 KB). A
banner's `paint.fill` sets the item text color (white on brand, dark on paper); the decoration draws over the fill.

Positions are in artboard px: 600 high for legs and stops, 568 for the overview. Multiply spec px by 0.556 or 0.526.
Japanese labels (`つぎは`, `残り距離`...) are typed text items.

| Scene | Banners in the template | Built-in cards |
|---|---|---|
| Route guidance (leg) | destination, previous stop, segment figures | hide `next`, `leg_banner`; keep `remaining` (only it knows the whole route) and `compass` |
| Overview | total distance and time | hide `totals`; keep `title`, `modes`, `notices` |
| Spot video (stop) | number and spot name | hide `place` |
| Ending | none | unchanged |

Cards are hidden by `"show": false` entries in the template's `hud.layout`.

### App change

0. A theme's `theme.json` may name `"font"`: a `.ttf` / `.otf` inside its folder. Cards of that theme use it
   (`services/hudtheme/model.py`, `cards.py`, `render.py`); map name pills keep Zen Maru Gothic.
1. `addons_list` (`services/cli/addon_commands.py`) adds `layout`: the text of `layout.navilayout.json`, for a theme
   add-on that has one. An unreadable file is left out.
2. `HudThemePicker.tsx`, on picking a theme with `layout`: **only if** the project has no `custom…` banner in
   `settings.hud.layout`, add to the same `hud` patch
   - its banners and `show: false` entries merged into `hud.layout`, keeping any other values already on those cards.
3. Parse with `pageFromTemplate`; a bad template changes colors only and logs a warning.

## Behavior to know

- Switching to another theme changes colors only. The banners, their red decorations and the hidden cards stay.
- Page sections are left as they are. Deleting every banner, then picking the theme again, applies the template again.
- Updating the add-on does not change projects that already have the layout.

## Known gaps from the spec

- Exact type sizes differ; banner text is sized by its box.
- The notice box, remaining card, walk / ferry rows, overview title and compass keep the app's own look in the theme's colors.

## Checks

- Python test: `addons_list` returns `layout` for a theme that has the file, and the add-on passes `addon_check`.
- Frontend test: picking the theme on an empty project applies the template; on a project with a banner it does not.
- Preview one frame each of leg, overview and stop (Page layout > Preview) and compare with the spec.

## Left to the builder

The hard `0 6px 0` shadow is drawn inside the decoration (plate inset from the bottom), since the decoration is
clipped to the banner's box and `paint.shadow` is a soft one. Also: exact banner sizes, decoration HTML, scene and pattern art, which counter shows the overview totals.
