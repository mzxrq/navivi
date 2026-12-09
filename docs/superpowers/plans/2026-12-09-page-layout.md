# Page layout: sections side by side, and HUD banners the user builds

Status: phases 0-6 built 2026-12-09 (add-on component kinds in phase 8). Slice 6 of the clip runner is still paused.
Built as: banners and counters/animation render on legs only (phase 1-2); with sections on, banners are laid over the composed frame by the
`page_compose` (phase 4, reworked in 9) and their figures roll with the walker; the editor is `features/page/` (phase 5-6). Phase 7: banner `style` picker. Phase 8: "component" data add-ons (`hudtheme/components.py`, `docs/addons/data.md`). Phase 10: banners on attraction clips (`on`: legs / stops / both). Phase 11: banners on the course overview and the ending (`on`: overview / ending / all; still, with the whole route's figures; `ThemedPanels`, `hud["banners_on"]`). Not done: counters that roll on stop clips.
Revised 2026-12-09 after reading the code: build on the existing HUD layout, do not replace it.

## Goal

1. The frame can hold **sections** (background layer) side by side, for example the stop's pictures on the left and the leg
   video on the right, playing at the same time.
2. **HUD banners** sit on top, are created and edited by the user (items inside, theme, animation, rolling numbers), and may
   cross a section's edge.
3. The map editor UI does not change.

## What the sketch shows

- One 16:9 frame. Two sections: **pic** (left) and **leg video** (right).
- Three HUD banners: top of pic, top of leg video, and one at the bottom of pic running over the edge onto the leg video.

## Where we are today (read from the code)

- **HUD cards already have a layout.** `services/hudtheme/layout.py`: `DEFAULTS` per named card (`title`, `totals`, `modes`,
  `next`, `leg_banner`, `compass`, `remaining`, `place`, ...) as `Entry(anchor, x, y, show, scale, style)`, on a fixed
  artboard (`OVERVIEW_HEIGHT` 568, `LEG_HEIGHT` 600). The project's `hud.json` overrides it (`read`, `merge`, `place`).
  The overview, the legs and the attraction clips read it. `RENDER_VERSION` and `fingerprint` re-render on a change.
  Docs: `docs/themed-card-styles.md`.
- **The video has no side-by-side.** It is a sequence of full-frame clips (attraction clip, then leg clip, ...). The clip
  runner (`videopipeline/runner.py`, `scenes.py`, `timeline_step.build_timeline_from_clips`) assembles one clip list into
  `timeline.json`. Two sections playing together is new composition.
- The editor has the parts for drag and resize: `react-rnd`, `useHistory.ts`, `Dialog`, `Switch`.
- Add-ons have kinds, manifests and generated settings forms.

## Design

### HUD: extend `hud.json`, not a new file

- Keep `Entry` and the named cards. Add what is missing, all optional so existing `hud.json` files read the same:
  - `w`, `h` (a card's own size, so it can be resized, not only scaled),
  - `anim`: `none`, `fade`, `slide` (how it comes in),
  - `items`: for a **user-made banner** (a new key under `layout`, e.g. `custom1`), a list of items placed inside it:
    `text`, `stop_number`, `mode_icon`, `counter`, `picture`. A `counter` is a number that rolls over the clip, with a
    `source`: `distance_walked`, `distance_left`, `time_left`, `elevation`, `stop_count`.
- **Create** adds a custom banner; **Edit** opens it to add, move or remove items. Built-in cards keep their names and can
  be moved, resized, hidden and given a style.
- Positions stay anchor + offset, so a banner can sit across a section edge by being placed on the frame.
- `services/page_layout.py` (phase 0, already written) is reduced to the **sections** only; its banner part is dropped in
  phase 0b below.

### Sections (new)

Stored in `job_config.json` as `layout.sections`, fractions of the frame (0-1), 16:9, one layout per project:

```json
"sections": [
  {"id": "pic", "kind": "pic",       "x": 0.0, "y": 0.0, "w": 0.5, "h": 1.0, "z": 0},
  {"id": "leg", "kind": "leg_video", "x": 0.5, "y": 0.0, "w": 0.5, "h": 1.0, "z": 0}
]
```

- `kind`: `pic` (the stop's pictures / attraction clip), `leg_video`; add-ons may add kinds later (`map`).
- No `sections` = today's video: full-frame clips one after another. The default must reproduce today's output exactly.
- With sections, the runner places each section's clip into its box and plays them together.
- Sections can be moved, resized and deleted.

### Renderer

- Sections: a compose step in the runner/timeline that scales each section's clip into its box (FFmpeg overlay). The clips
  themselves keep rendering at their own size; the leg video is a fixed aspect, so a box of another shape crops or letterboxes
  (a per-section `fit`: `cover` or `contain`).
- HUD: the cards already render inside each clip. For a banner that crosses a section edge, the card must be drawn on the
  composed frame, not inside one clip. Banners are therefore drawn in the compose step when sections are on.
- Goldens and the frame comparison guard the default; any golden change stops the phase for a decision.

### Editor

- A page view shows the 16:9 frame with each section and banner as a box over a still frame; drag and resize with
  `react-rnd`, snap to edges and to other boxes, minimum size; changes go through `useHistory.ts`.
- A **Components** panel lists what can be added: a section kind, a banner, and add-on components.
- The preview draws shapes and a sample value for counters; the real render happens on export.
- Add-ons supply data and Python rendering only. No UI code from add-ons runs in the app.

## Phases

| # | Phase | Guard |
|---|---|---|
| 0 | Sections schema, default, validation (`page_layout.py`, written) | unit tests (14 pass) |
| 0b | Drop the banner part from `page_layout.py`; extend `hudtheme/layout.py` with `w`, `h`, `anim`, `items`, `counter` sources, validated like the rest | hudtheme tests; old `hud.json` reads the same |
| 1 | Render custom banners and `anim` inside clips (the existing card path) | goldens unchanged with no custom banners |
| 2 | Rolling counters: value per frame from the leg's route data | frame test at two times shows the number change |
| 3 | Compose step: sections side by side from the clip list; none = today | frame comparison unchanged with no sections; new test with two sections |
| 4 | Banners drawn on the composed frame (cross a section edge) | frame test of a crossing banner |
| 5 | Editor: page view, drag, resize, snap, undo; saves `layout` and `hud.json` | Vitest + Playwright overlay harness |
| 6 | Banner Create / Edit dialog; Components panel; add-on component kind | add-on tests; a sample add-on component renders |
| 7 | Banner `style` picker (added later; not in the first plan) | `card_styles` mode test; model test |
| 8 | "component" data add-ons: a banner item type from an add-on (added later) | `tests/addons/test_component_addons.py` |
| 9 | Rolling counters with sections on: record the walked share per frame, draw the banner in `page_compose` (added later; done) | frame test at two times |
| 10 | Banners on attraction (stop) clips, a per-banner `on` choice (added later; overview and ending still not) | `tests/test_stop_banners.py` |
| 12 | A layout per page: tabs Overview / Leg / Stop / Ending; sections in `layout.pages.{leg,stop}` (flat `sections` still read as both); overview/ending take banners only (added later; done) | `test_page_layout`, `test_page_compose`, editor test |

Each phase ends with the full suite green.

## Open questions

1. **What plays in the two sections at the same time, and with which sound?** Narration is one stream per clip today. Proposal:
   during a stop, the left section shows that stop's pictures; during a leg, the right shows the leg video and the left holds the
   last picture (or the next stop's). One narration track, as now. Needs your yes before phase 3.
2. **Time alignment:** is a side-by-side page for the whole video, or only chosen scenes (e.g. legs only)?

## Risks

- **Banner crossing an edge** needs the card drawn on the composed frame; clips are rendered and cached separately.
- **Leg video shape:** a box of another aspect crops or letterboxes the leg video; the 3D map is captured at a fixed aspect.
- **Legibility:** a banner over a busy photo; themes need a background option.
- **Existing `hud.json` files** must keep rendering the same; every new field is optional.

## Not in scope

- Free-form drawing or text editing on the page.
- Changes to the map editor.
