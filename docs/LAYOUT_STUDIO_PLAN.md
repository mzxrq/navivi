# Layout studio plan: page layout and HUD editor redesign

Written 2026-12-09 from a pasted design spec (Figma / CapCut style). Nothing here is built. Work on branch `feature/banner-kinds` (or a new `feature/layout-studio` off it). No Co-Authored-By lines. Run `npm run extract && npm run compile` after UI string changes; `npx tsc --noEmit` and `npm test` before each commit.

Where the editor lives: `src/features/page/PageLayoutEditor.tsx` (canvas + side panel), `BannerItemsEditor.tsx` (items dialog), `pageModel.ts` (types, hud <-> banners, templates). Python side: `services/page_layout.py`, `videopipeline/page_compose.py`, `hudtheme/layout.py`.

## Already in place (do not rebuild)
Phase tabs (Overview, Leg, Stop, Ending), sections (pic / leg_video, fit cover/contain), banners with items, compass box, undo/redo (`useHistory`), "Shows for" stop kinds, import/export layout file (`.navilayout.json`), "Pictures beside leg video" preset.

## Phase 1: editor only (no renderer changes)

- [ ] **Layers panel (left).** HUD banners listed above background sections. Per row: eye (hide in the editor only), lock, rename (double click), duplicate, delete. Drag to reorder z-index (sections have `z`; banners follow list order). Unique default names: `Banner 1`, `Banner 2` ... (a `name` field on `Banner`, saved in the hud layout entry; Python ignores unknown fields, check `layout._field` warns only).
- [ ] **Inspector (right).** Selecting a canvas item fills the panel: X, Y, W, H in percent (numeric inputs), content source / fit for sections, "Shows on", "Shows for", anim, style for banners. Nothing selected: show the add buttons and presets.
- [ ] **Right panel zones.** Group into: Layout presets, Background sections, HUD widgets (Banner, Compass). Move Import / Export into a `•••` menu beside the "Page layout" header. Remove the duplicate undo/redo at the bottom right.
- [ ] **Layout presets.** One click: Full screen, 50/50 side by side, 70/30, top/bottom stack, picture-in-picture. Presets replace the page's sections (`setHere` in the editor); confirm if sections already exist.
- [ ] **Canvas look.** Dot-grid background, 1px selection border, muted tints instead of thick colored outlines. Keep the colors distinguishable by kind (section / banner / compass).
- [ ] **Viewport bar.** Zoom Fit / 50% / 100%, snap to grid on/off, safe-area guide on/off (overlay only, not saved). Arrow-key nudging (1 px, Shift = 10 px; register the key handler once and read state through the ref, see CLAUDE.md).
- [ ] **Splitter.** A draggable edge between two adjacent sections with live "42% / 58%" badges.
- [ ] **Copy layout to another page.** In the `•••` menu: copy this page's banners (and sections for leg/stop) to another tab.
- [ ] Tests: model helpers (names, presets, copy) in `tests/features/page/`; keep existing tests green.

## Phase 2: needs renderer / Python work

- [ ] **Aspect ratios 16:9, 9:16, 1:1.** The page is fixed 16:9 in `page_compose`, `page_layout.leg_frame`, `layout.py` artboards and the exporter. Biggest item: decide where the ratio lives (`settings.layout.aspect`), then thread it through all of those. Do this as its own plan first.
- [ ] **Anchor pins** so a banner keeps its distance from an edge when the ratio changes (needs the ratio work; `Entry.anchor` already exists in Python and the editor writes `top-left`).
- [ ] **Section styling:** corner radius, gap, background fill/blur (`page_compose` + section fields in `page_layout.py`).
- [ ] **New section sources:** map view, photo slideshow, elevation chart (new kinds in `SectionKind` and `page_compose`).
- [ ] **Banner glass blur / opacity** (card style CSS in `addons/builtin/default-cards/custom/`) and **timing** (always, first 3 s, fade in/out; a field on the banner entry that the leg sidecar `02_waypoint_NN_banners.json` and the stop-clip exporter honor).

## Phase 3: nice to have

- [ ] **Live Preview mode:** sample map / photo behind the canvas and real sample text in banners (editor only, not the real render).
- [ ] **Compass styles** (minimal needle, cardinal bar) and an **elevation / stats widget**, as component add-ons (`services/addons/builtin/`, see `compass-dial`, `elevation-chart`).

## Order
Phase 1 in the order listed (layers + inspector first, they change the most), commit after each item. Then write the aspect-ratio plan before touching phase 2.

## Other open items from earlier
- "Recent place name" is built as the stop the walker came from; confirm that is what was meant.
- Page layout with none of our shapes/background: user's own image or color as a section background, or banners alone on an empty page (`BANNER_PLAN.md` item 3).
- Japanese strings are empty for the theme picker, "Shows for", recent place and import/export; CODEMAP and `docs/addons/data.md` do not mention kinds yet.
- The layout template file does not carry the built-in leg cards switch.
