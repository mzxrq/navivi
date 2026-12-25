# Frontend UI notes

Moved out of `.agents/CLAUDE.md`.

- Accent colour: `navi` (= `--accent-base`, e.g. #4287f5) is the real accent for solid fills and accent text.
  The numbered scale is *not* darker-by-number: `navi-500`/`navi-600` are light tints (#88c5eb / #66abef), so white
  text on `bg-navi-500` looks disabled. Use `bg-navi` + `hover:brightness-110`; tints like `bg-navi/10` for washes.
- Map editing is wired with window CustomEvents: `enter-draw-mode` / `enter-via-mode` / `exit-via-mode`
  ({ wpId } = the stop whose *outgoing leg* is edited), `select-anchor` ({ index } insert-after point),
  `open-context-menu`, `preview-finished`. Drawing is per-leg: `activeWaypointId` + `isDrawMode` in MapArea,
  UI in `DrawBar.tsx`. The WaypointEditor is hidden while drawing/adding.
- Global key handlers: register once (`[]` deps) and read state through a ref. Several window `keydown`
  listeners handle Escape; React flushes their setState between listeners, and a handler that re-subscribes
  on render gets removed mid-dispatch and silently misses the key (MapToolbar had exactly this bug).
- Map camera is **uncontrolled** (`initialViewState`); read/drive it through `mapRef` (`getBearing`, `easeTo`,
  `fitBounds`) and subscribe to map events for live values (see `MapCompass.tsx`). Don't reintroduce a
  `viewState` + `onMove` setState loop: it re-rendered all of MapArea every frame (perf fix 2026-09-30).
  The save thumbnail is a small canvas in a ref; don't push per-move data into workspace state.
- Toolbars: the user wants icon-only buttons with a hover tooltip (name + shortcut), not always-visible labels.
  Use `components/ui/Tip.tsx` inside a `group/tool relative` button. Selected tool/state = accent (`bg-navi text-white`
  or `bg-navi/10 text-navi`), never black. The page is `bg-frame` with `rounded-[20px] bg-panel` panels on it, 12 px apart and 16 px from the window; bars and buttons are pills (`components/ui/frame.ts`: `panel`, `accentPill`, `panelPill`, `roundButton`, `floatBar`, `floatButton`). Menus and popovers use `pop-box`, windows `pop-window` (App.css). Hover and quiet fills are `bg-raised`: `zinc-100` cannot be seen on a panel.
  Settings-style screens use the Section/Row pattern in `AppSettings.tsx` (label + description left, control right).
- Shared UI pieces: `Dialog.tsx` (+ `dialogButton`, `dialogInput`) for small modals; `menuItems.ts` →
  `openContextMenu(event, items)` for every right-click / "⋯" menu (rendered by `ContextMenu.tsx`; map menus are
  built in `features/map/hooks/useStopMenus.ts`); `Switch.tsx`; `Slider.tsx` (never a bare `<input type="range">`); `Checkbox.tsx`; `ComboBox.tsx`; `Tip.tsx`. Overlays inset `top-9` below the TitleBar, and `short:top-0 short:pt-14` in the editor.
- Tailwind pitfall: `duration-*` also sets `transition-duration`, and the default `transition-property` is `all`,
  so an element using `animate-in … duration-100` that is moved after mount will *slide* there. Add
  `transition-none` (ContextMenu had this: it slid in from its off-screen measuring spot).
- Lingui: some old msgids are kebab keys whose English text is wrong or missing (`project-name` → "Untitled
  Project", `hide-track`). When restyling, prefer plain-English msgids and check the en catalog.
- UI style the user likes (sidebar redesign 2026-09-30): quiet desktop-tool look — sentence-case
  labels (no ALL-CAPS tracking), zinc neutrals, hairline borders, `rounded-md/lg` (no pill buttons), 13px body /
  11px meta, one accent. They dislike Material-ish pills, WordPress-style lists and "AI-ish" sparkle panels.
- react-rnd windows (WaypointEditor, layers panel): **don't** put `animate-in` / transform classes on them — it fights rnd positioning.
- Nor put `Rnd` items inside something that scales in (`zoom-in-95`; `Dialog zoom={false}`): they are measured at mount, start a few px off and jump on the first click. And `onDragStop` must not return `false`: the item then stays stuck to the mouse.

## Screenshot harness and layout

  - `scratch/overlay-check/` — reusable visual harness: mounts the real App in headless Chromium with a mocked
    `__TAURI_INTERNALS__` (incl. `window.__emit(event, payload)` for render events) and
    screenshots/measures it at several window sizes. URL params: `theme=light|dark`, `locale=en|ja`,
    `stops=demo` (6-stop Shirahama route with stop-by, mixed modes, media, via points), `render=0` (otherwise the
    app is locked as during an export). `sidebar.mjs` / `sidebar-states.mjs` capture the sidebar and its menus/edit states. Copy `shoot.mjs` to the repo root to run it (needs
    `@playwright/test` resolution), with a dev server on :1420. The user often already has `npm run tauri dev`
    running on 1420; reuse it instead of starting another Vite.
- Layout facts: TitleBar is `h-9` (`z-100000`, above the `z-99999` dialogs/settings so its menu isn't blurred under them) and StatusBar `h-10`, `short:h-7` (`z-9999`); the user wants TitleBar to stay on top.
  Full-window overlays inset `top-9` / `bottom-10` (StatusBar only exists in the editor view). In a window of 760 px or less (`short:`) the editor's TopBar moves up into the TitleBar's row, so an overlay starts at `top-0` with `pt-14` to cover it; TitleBar is see-through there and only its buttons take the pointer.
  `short:` Tailwind variant (App.css) = `max-height: 760px`.
