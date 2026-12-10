# Navivi — agent guide

Navivi is a desktop app (Tauri v2) that turns waypoints / GPS tracks into narrated,
cinematic map-route travel videos. Three layers:

| Layer | Where | Role |
|---|---|---|
| Frontend | `src/` | React 19 + TS + Vite 7 + Tailwind v4. Map editor (Mapbox GL via react-map-gl), clip-sequence video editor (`features/editor`), render UI. |
| Shell | `src-tauri/src/` (`lib.rs` setup, `commands/`) | Thin Rust layer: spawns the Python sidecar, streams its logs as events, zip/unzip `.nvv`, gpsbabel, open-in-explorer. |
| Media pipeline | `src-tauri/src-python/` | Python CLI: GPS parse → TTS → subtitles → attraction clips (ComfyUI) → route render (pydeck + Playwright) → timeline/export (FFmpeg). |

This `.agents/` folder is shared with Antigravity. Only `CLAUDE.md`, `CODEMAP.md`, `TECH_STACK.md` and `scratch/overlay-check/` are in git (see `.gitignore`); the rest of `scratch/` and `archive/` stay local. See [Housekeeping](#housekeeping-agents).

## Working style

- Keep token use proportionate: spread effort over the task, and don't overthink small things. Removing a feature or a line needs no test
  to prove it is gone (a deleted line is gone); spend verification on behavior that can actually break.
- Screenshots of the user's screen are fine and need no warning. Prefer headless browsers, CDP or silent flags over scripts that
  inject keys or move the mouse, which can steal their input; keep any such script short.

## Commands

```bash
npm run tauri dev          # full app (Vite on 127.0.0.1:1420 + Rust build)
npm run dev                # frontend only (Tauri APIs unavailable in a plain browser)
npx tsc --noEmit           # type-check (was clean as of 2026-09-30)
npm test                   # Vitest (jsdom): sidecar client, timeline model, file naming, GPX helpers, history
npm run typecheck           # same as tsc --noEmit
npm run build              # tsc && vite build
npm run extract && npm run compile   # Lingui: after adding/changing UI strings
npm run build:setup        # our own setup exe in setup/dist (see CODEMAP "Custom setup program"); add -- --skip-app to repackage only
npm run build:installer    # older NSIS installer in src-tauri/target/release/bundle/nsis (see CODEMAP "Installer")

# Python (run from src-tauri/src-python, with the SYSTEM python — see gotchas)
cd src-tauri/src-python
python -m pytest -q                     # ~1,290 tests; ~55 need ffmpeg/ffprobe on PATH
python -m pytest tests/test_subtitle.py -q
python main.py <job_config.json> <mode> [waypoint_index] [--force] [--no-llm]
python main.py full_pipeline <job_config.json> [output_dir] [--force]
python main.py render_timeline <timeline.json> [output_video]
```

pytest was fully green on 2026-10-05 (the earlier known failures in `test_introclip.py` and `test_route_brief.py` no longer fail).

Goldens (`tests/golden/`: last overview frames, timeline, tour scripts) are rewritten with
`NAVIVI_UPDATE_GOLDENS=1`; look at the diff before committing. A refactor that needs a golden updated: stop and ask.

E2E: `tests/e2e/*.spec.ts` (Playwright) mocks `window.__TAURI_INTERNALS__`. `npm run e2e` runs them in the installed
Edge (`playwright.config.ts`, no browser download), reusing a dev server on :1420 or starting `npm run dev`.

## Frontend (`src/`)

- Entry: `main.tsx` → providers `ThemeProvider > I18nProvider > UIProvider > WorkspaceProvider` → `App.tsx`.
- Views (`hooks/useUI.tsx`): `currentView` = `title_screen | new_project | editor`; in editor,
  `editorMode` = `map` (Sidebar + MapArea) or timeline (`features/editor/EditorView`).
- **`hooks/useWorkspace.tsx`** is the state owner: waypoints, route segments, metadata, settings,
  timeline, dirty state, load/save. Extend it rather than adding parallel state. `useHistory.ts` = in-memory undo/redo.
- `services/fileSystem.ts` — project save/load (and the one import point); `services/projectfs/` holds `gpx.ts`, `paths.ts` (including `writeFileSafely`), `timeline.ts` and `routeCache.ts`.
- `services/versionHistory.ts` — persistent snapshots in `<project>/.history/` (max 30).
- `services/ollamaApi.ts` — script/prompt generation via Ollama (`127.0.0.1:11434`) through `@tauri-apps/plugin-http`.
- `features/map|editor` — feature folders; `components/ui` — shared chrome (TitleBar, StatusBar, AppSettings…), with `settings/`, `render/` (render overlay) and `setup/` (first run, components, installs) subfolders.
- Render screen: `hooks/useRenderSession.ts` holds the run (events, review, redo, export); `RenderOverlay.tsx` only picks a view from `components/ui/render/`.
- `types/index.ts` — `Waypoint`, `ProjectSettings`, `ProjectMetadata`, `TimelineData` (segments + subtitle cues, defined in `features/editor/model.ts`).
- `config/constants.ts` — `appConfig`, `fileSystem` names, `mapDefaults`, default settings, map styles.
- Icons: import from `components/ui/icons.tsx` (lucide re-exports), not lucide directly.
- Accent colour: `navi` (= `--accent-base`, e.g. #4287f5) is the real accent for solid fills and accent text.
  The numbered scale is *not* darker-by-number: `navi-500`/`navi-600` are light tints (#88c5eb / #66abef), so white
  text on `bg-navi-500` looks disabled. Use `bg-navi` + `hover:brightness-110`; tints like `bg-navi/10` for washes.
  (RenderOverlay still uses navi-500 in places — the user approved that look, leave it unless asked.)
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
  or `bg-navi/10 text-navi`), never black. Floating bars/popovers are `rounded-xl` with `rounded-lg` buttons.
  Settings-style screens use the Section/Row pattern in `AppSettings.tsx` (label + description left, control right).
- Shared UI pieces: `Dialog.tsx` (+ `dialogButton`, `dialogInput`) for small modals; `menuItems.ts` →
  `openContextMenu(event, items)` for every right-click / "⋯" menu (rendered by `ContextMenu.tsx`; map menus are
  built in `features/map/hooks/useStopMenus.ts`); `Switch.tsx`; `Slider.tsx` (never a bare `<input type="range">`); `Checkbox.tsx`; `ComboBox.tsx`; `Tip.tsx`. Overlays inset `top-10` below the TitleBar.
- Tailwind pitfall: `duration-*` also sets `transition-duration`, and the default `transition-property` is `all`,
  so an element using `animate-in … duration-100` that is moved after mount will *slide* there. Add
  `transition-none` (ContextMenu had this: it slid in from its off-screen measuring spot).
- Lingui: some old msgids are kebab keys whose English text is wrong or missing (`project-name` → "Untitled
  Project", `hide-track`). When restyling, prefer plain-English msgids and check the en catalog.
- UI style the user likes (RenderOverlay, sidebar redesign 2026-09-30): quiet desktop-tool look — sentence-case
  labels (no ALL-CAPS tracking), zinc neutrals, hairline borders, `rounded-md/lg` (no pill buttons), 13px body /
  11px meta, one accent. They dislike Material-ish pills, WordPress-style lists and "AI-ish" sparkle panels.
- UI text is American English ("color", not "colour"). Changing a msgid drops its ja translation, so carry it over when you rename one.
- i18n: Lingui v6 macros (`t`, `<Trans>`), locales `en` (source) and `ja`. Catalogs in `src/locales/{en,ja}/messages.po`; compiled `.ts/.js/.mjs` are generated.
- Env: `.env` → `VITE_ORS_API_KEY` (OpenRouteService routing), `VITE_MAPBOX_TOKEN`.
- Window is frameless (`decorations: false`); the custom `TitleBar` handles drag/min/max/close.
- react-rnd windows (WaypointEditor, layers panel): **don't** put `animate-in` / transform classes on them — it fights rnd positioning.

## Frontend ⇄ Python contract

Rust commands (`commands/`: `python.rs`, `render.rs`, `files.rs`, `archive.rs`, `system.rs`; registered in `lib.rs`), called with `invoke(...)`:

- `run_python_blueprint({ action, payload })` → runs `python src-python/main.py <action> <payload>` and returns stdout.
  **Naming is misleading:** `action` is the job_config path (argv[1]) and `payload` is the mode (argv[2]).
  One tracked process at a time; a new call kills the previous one. `cancel_python_blueprint` kills it.
- `start_render({ configPath, force? })` → `main.py full_pipeline <config> [--force]`, streams
  `render-log` / `render-error` events per line, then `render-finish` = `Success | Failed | Cancelled`. `cancel_render` stops it.
- `export_video({ projectDir })` → `main.py render_timeline <projectDir>/timeline.json`, emits `render-complete`.
- `export_project_archive` / `unzip_project` (`.nvv` archives), `copy_asset_file`, `open_in_explorer`,
  `convert_gps_to_gpx` (needs `gpsbabel` on PATH), `wake_up_ollama`.
- Python always prints a JSON result to stdout — on failure too (`{"success": false, "error", "traceback"}`, exit 1).
  Keep that contract when adding modes; progress text goes to stderr.

Rust spawns `python` with cwd = `src-tauri/`, i.e. whatever `python` is first on PATH
(currently `C:\Python314`). The root `.venv` exists but lacks deps (no pytest) — don't rely on it.

## Project on disk

Workspace dir: `~/Documents/Navivi/Workspaces/<project_id>/`. A project is that folder; it opens from the folder and
`job_config.json` is its one project file (the app database is the source of truth for settings, versions and the route
cache; job_config.json is what Python reads). A `.nvv` is only a zip made on demand by "Export for sharing" (lean by
default, see CODEMAP), never kept in sync with the folder.

```
<project>/
  job_config.json  timeline.json  thumbnail.png  raw_track.gpx
  assets/{image,audio,subtitles,video/{route,attraction,user}}
  .navivi/         # generated bookkeeping: routecache.json narration_cues.json overview_narration.json
                   #   asset_manifest.json gpsdata/   (see services/projectfiles.py)
```
Map tiles are shared: `~/Documents/Navivi/Cache/tiles` (env `NAVIVI_CACHE_DIR` overrides). Folders from older versions are
tidied the first time they are opened (Rust `tidy_project_folder`), and Python readers fall back to the old root names.

## Python pipeline (`src-tauri/src-python/`)

- `main.py` — argv dispatcher only. Per-stage modes (`gps`, `map`, `residential`, `tts`, `tts-all`,
  `attraction-tts[-all]`, `attraction[-all]`, `attraction-finalize`, `intro`, `outro`, `subtitle[-all]`,
  `concat`, `mux`, `overview-script`, default = overview) live in `services/cli/`; a whole render is `full_pipeline`
  (the old `all` and `transition` modes were removed 2026-11-21).
  Also `get_furigana` (readings) and `extract_words` (whole words with readings from a script) for the pronunciation dictionary, both via `services/localization/japanese_words.py` (fugashi + UniDic, pykakasi as the fallback).
- `services/vdoprocessing/videopipeline/pipeline.py::run_full_pipeline` — the real 8-stage pipeline:
  GPS → TTS (+cues) → subtitles → attraction videos → route render → leg narration splits →
  optional subtitle burn → intro/outro → `build_timeline`. Each stage is a `*_step.py` in that package.
  Steps checkpoint their outputs; `--force` regenerates everything.
- `services/config/job_config.py` — `JobConfigManager` is a **process-wide singleton** (tests reset it in `conftest.py`).
- `services/tuning.py` — central hand-tuned constants (speeds, colors, timings, GPU cooldown, FFmpeg threads).
  Per-project overrides come from `job_config.json` `settings.*`; tuning.py holds fallback defaults only.
- Stop numbering (S, 1, 2 … E) is one rule, `route_inputs.stop_is_numbered` + `returns_to`: in the video a stop-by and a stop
  skipped in export show "+1", "+2" … (`route_inputs.stopby_labels`; "・" only for one with no number; test a glyph with
  `is_stopby_label`, never `int()`), and a return stop ("Add return stop", a copy at the same spot) shows again the number of the stop it
  comes back to and has no number of its own (in the course overview, saying `{n}` a second time times it: cue `n#2`, `cues.py`). Five places count it for their own data shape — `overview_pin_glyphs` (legs),
  `spatial_renderer/overview.py`'s `order`, `waypoints.py`'s `_numbers`, `outrocard._route_badges`
  and `overview_script.visible_waypoints` — so a change has to go through all of them (`tests/test_stop_numbering.py`).
  The map editor's own `src/utils/stopLabel.ts` still numbers a return stop separately (it also names asset files).
- Overview cards (all styles, `docs/OVERVIEW_RULES.md` 8.18, `tests/test_card_layout.py`,
  `tests/test_card_spots.py`): one card per place with a photo, one spot and one size for the whole video, the
  recap / last frame included. `RingLayout._layout_ring_cards` lays them all out before the first frame: freely round
  their pins (`card_spots.place_cards`: leaders ≤ `OVERVIEW_CARD_MAX_LEADER_PX` 250 that cross nothing and pass over
  no other pin, cards facing away from their group; `RingLayout._free_search` tries every size from the largest down, as
  a size can fit where a smaller one does not; counts bound the search, never time), falling back to the
  nearest-free-spot search (`_layout_ring_search`) where nothing fits or one group has over 30 pins. Pins that get no
  card are passed as `others` so cards and leaders keep off them too. walk/map stamp the stay spot
  (`WalkOverview._ov_layout_stay_cards`, via `CardSpot.stamp`), course in `CourseOverview._course_cards`. Typed view of the card
  dict: `services/vdoprocessing/overview_model.py` (`CardSpot`, `PlaceTiming`, `LeaderStyle`, `CardState`,
  `CardStyle`, `Place`); the dict stays the carrier between functions and the painter's API. A place without a photo
  shows its pin only (`no_card`). Route map's big arriving photo (`CardState.big`) becomes the standing card when
  it closes.
  Leaders are straight, pin to the nearest point of the rounded card (`leader_straight`, set in `_ov_style_badges`);
  the course cuts them under the card as DRAWN (`popup_card_geometry`, not the layout footprint). The fallback search
  keeps cards off earlier leaders and `_ring_untangle` re-deals the spots among the pins.
  `settings.overview_cards_stay` off closes cards during the walk (course: when the next one pops, up at least
  `tuning.COURSE_CARD_MIN_SECONDS`); the recap / last map shows them at the same spots.
  There is no pill badge recap setting any more (`overview_recap_style` removed).
- Course overview extras: its progress rail shrinks to the room right of the stop-by / closed notices as they come up
  (`_course_rail_left`), and its summary is always the discs-and-chips `create_summary_card_circles`, whatever
  `summary_card_style` says. The walk overview draws no preview badge for the stop ahead (removed 2026-11-21); the
  top bar is the same in every style (`render_overview_hud`: title left; remaining over whole route right; no
  headline, "A → B", mode times or stop counter, 8.14). `shoot.py` previews the course last frame for a course project.
- Pill badges (`pill_lattice.py::PillLattice._layout_recap_cards`, `tests/test_recap_pill_layout.py`): used by the ending clip
  (`finale_step._recap_badges`) and by a recap whose storyboard keeps no cards up. **No leader lines**
  (`leaders=False`), so the badges pack at `_RECAP_BADGE_TOUCH_GAP`. Numbered stops are never locked into one cluster
  block (each takes its nearest cell, the run ordering keeps S, 1, 2 …), a band of lattice columns slides its rows off
  the route and pins together (`_slots_slide_bands`), and the start's badge claims the free cell nearest its pin
  before the matching (`_recap_cards_lock_start`). A badge pays for the route it buries (`_recap_cards_route_cover`,
  `_ROUTE_COVER_PULL_PX`, per badge WIDTH of line) and far more for a pin head it hides (`_recap_cards_pin_cover`);
  one left more than `_BADGE_FAR_PX` from its pin sets `badge_far` and `PinPainter.draw_dot` then draws the numbered pin.
  A cluster's head is picked by the pins its whole block would hide.
- The course overview passes its drawn path to the layout
  resampled every 6 px (a ferry leg's raw points are only its ends). The course map is fetched
  `tuning.COURSE_OPEN_ZOOM` wider (`overview_framing._widen`) and the video eases out to it (`course._open_zoom`). After the trace,
  stop-bys and closed places come up one by one across their sentence (`_set_reveal_times`, with a ring `_draw_ripple`),
  and the walked stops' cards fade away entirely (`_BADGE_DIM` 0, the user's choice 2026-11-30).
  To the end of the map: `{distance}` said before `{end}` makes the trace wait at the last stop and run the last leg at
  `{end}` (`course.hold_for_goal`); repeating rings go only to permit places, from the warning on (the user found rings
  on every quiet pin too busy, 2026-11-30); a stop-by
  with a `permitNote` (stop editor) is amber and at `{permit}` (else just after the pins) `spatial_renderer/permit.py`
  dims the rest and shows the note in a banner styled like the stop-by notices (no connecting line: the user can't
  control what it would link). Walking legs send one
  such ring (`LEG_RIPPLE_COUNT`) from a `quiet` landmark or quiet destination (`pydeckrecorder/ripple.py`, drawn on the captured frames).
  The intro dissolves into the overview (0.3 s, `timeline_step._apply_fades`).
  The GL ending stays a hard cut (a crossfade was tried 2026-11-21; the user preferred the cut).
  Cluster zoom is off unless a style's storyboard file says `"cluster_zoom": true` (all three say false since
  2026-11-30, the user's choice). When on, camera moves are real map zooms (`spatial_renderer/cluster_zoom.py`, 8.9): a cluster is the
  storyboard's `cluster_min_stops` (2) or more stops in route order, each within one pin width
  (`CLUSTER_PIN_WIDTH_RADII` marker radii) of the next on screen (`cluster_views`; true positions, not decluttered
  pins). The course times it by its trace (`course_timing.zoom_view(t)`: the opening ease-out, then `dense_zooms`, held until
  the trace leaves); walk and map by the walker (`WalkCamera`, counted in written frames so a wait on the voice stays
  in; `_NoticeWriter` swaps in `_walk_zoomed_frame`, and the walk ends back on the whole map). The GL map is captured
  once per distinct view (`_gl_view_frames`, `gl_view_state`, frames saved to a temp dir as they come), and
  `_course_zoomed_map` / `_walk_zoomed_frame` redraw route, pins, walker and cards on it at their zoomed places but
  normal size. A zoomed frame redraws the Route map's card, so it restores `graphics.cards._slide_frames` (one count a frame), and
  that big card fades to its own zoomed spot too (`_walk_zoom_big_spot`; left in place, the pins moved under it).
  A card up during a zoom keeps its size: it fades out at its spot and in at the nearest clear one by its zoomed pin,
  and back (`layout_geometry.zoom_card_alphas`; never sliding). A card whose pin is out of view is hidden meanwhile
  (`_place_zoom_cards`, circle or ring search, all in-view cards at once, kept for the zoom). The overview background
  is always the straight-down GL map in every style (`mapfetcher.fetch_image`, GPU; no key or a failed capture is an
  error, no raster fallback; `raster=True` only for `recap_frame` and `test_overview_map`). If only the zoom capture
  fails, the base map is cropped and the cards redrawn on it. The flat pydeck overview (`use_pydeck_overview`) is
  removed. The ending reads job_config.json from the
  folders ABOVE the output dir, so a test render outside the project silently has no ending.
- Pill badge lattice detail: one badge per PLACE (a return stop shares the first visit's, `_recap_popup_set`), all on one frame-wide lattice
  (`_recap_card_slots`, cells offered nearest-pin-first) so they line up in rows and columns and can never overlap.
  A badge within `_BADGE_BESIDE_PIN` of its own pin may rest on the route line and its leader is not charged the
  route-crossing penalty — every stop sits ON the route, so the old keep-off rule left no cell beside any pin and each
  badge was placed across the water with a long leader. Rows are laid out per COLUMN, from the top clearance down to
  whatever is reserved below that column (the summary card's corner, the stop-by notice), so a blocked column's bottom
  row lands where a full-height badge still clears — one ladder for the whole frame put that row where only a short
  name fitted, and the longest name's badge was pushed out of the block of stops it belongs to. A block shows one kind
  at a time and each kind in the order it was walked — S, 1, 2, 3 … E, then stop-bys, then closed places — trading
  cells only inside the block (two empty cells end it, one does not; rows within `_SAME_ROW_PX` count as one row,
  since per-column rows can differ by a pixel). A long name simply makes a taller badge that hangs below its
  neighbours, their tops aligned. Where the map is empty is measured from the background image itself
  (`_clutter_cost`: local contrast at 1/8 scale, so water and quiet blocks score low) and priced with
  `_CLUTTER_PULL_PX`, kept low (120) because the recap fades its map anyway. There is no
  pull toward the middle of a kind's pins (the old `_KIND_PULL`): on a route split between an island and the mainland
  that middle is open water, and it stranded any stop with no near neighbour of its kind out in it. The background is
  `plain_recap_plate` — the tiles faded `_RECAP_MAP_FADE` toward white with the route redrawn on top at full strength,
  built BEFORE the route goes on (fading the finished plate took the route with it, and holding a band around the
  route out of the fade just restored a ribbon of unfaded sea). Preview a frame without rendering a video:
  `.agents/scratch/recap-layout/shoot.py` (render_mode `recap_frame`, 2D CPU only, ~1 min) — point it at a COPY of a
  project.
- Elevation heatmap in the video: `settings.show_route_heatmap` + `<ele>` in `raw_track.gpx` (`height` in the csv) → `pydeckrecorder/elevation.py`; see CODEMAP. Heatmap legs also show an elevation profile card bottom-left, level with the summary card (`elevation.profile_card`; bump `route2vdo.LEG_ELEVATION_CARD_VERSION` to re-render only those legs). Each leg keeps its previous render in `assets/video/route/.variants/`: switching a setting back restores it instead of rendering again.
- Street photos at turns: `settings.street_photos_at_turns` + the app-wide Mapillary key (`NAVIVI_MAPILLARY_TOKEN`) → `mapfetcher/street_photos.py` adds a pip landmark per `leg_turns()` turn on walking legs (route2vdo.py); photos cached in `.navivi/streetview/` with `index.json` per turn (unchanged route = no requests; ≤2 req/s, limit 10, a 4xx stops that leg's requests), credit stamped on each. No Google Street View backup: removed 2026-10-22 (its terms forbid storing the images and promo videos need approval). Only turns ≥ TURN_DEG (50°), 50 m+ from either stop, one per zigzag, are looked up.
- Street view waypoints (`isStreetView`, also `isStopBy`/not connected so nothing routes them): saved as job_config `street_views` [{id, lat, lng, label, image}], not in `waypoints`, so only `route2vdo` sees them. `street_photos.street_view_landmarks` puts each on the leg passing nearest (≤ `STREET_VIEW_MAX_OFF_ROUTE_M`) as a passing pip card; the n-th `{view}` … `{/view}` in a leg's narration (`view_cue_spans`, via `leg_sequence` `street_view_cues`) pops the n-th card in/out on the voice (`pedestrian` `_voice_from` / `timed_views`), otherwise it shows ~1.2 s at its spot. `{view wait}` (cue `viewwaitN`) also stops the walker there: `pedestrian._wait_view_plan` splits the walk plan so it reaches the spot on the cue and holds until `{/view}`, the piece keeping its length. `{view wait slow}` (cue `viewwaitslowN`, span flag `"slow"`, card `wait_slow`) also eases the walker into the spot: that plan entry gets a 3rd item, `tuning.VIEW_WAIT_SLOW_SECONDS`, used by `routedata.interpolate_route_data` as that stretch's own `arrival_time_fraction` slow-down.
- Leg pace cues `{slow}…{/slow}`, `{fast}…{/fast}`, `{stop}…{/stop}` (unclosed = to the sentence end; script buttons wrap the selection): `narration_step.pace_spans` → leg entry `pace_cues` → `route2vdo` kwarg (only when present, with `tuning.PACE_SLOW_FACTOR` 0.5 / `PACE_FAST_FACTOR` 1.6, per project `settings.pace_slow_factor` / `pace_fast_factor`) → `pedestrian._paced_plan` warps the walk inside each narration piece, every piece still ending where and when it did; `{stop}` repeats the walker's row in `smooth_df` for the hold, so `{view}` photos and HUD keep playing while it stands. Skipped (logged) on a leg with `{view wait}`. `{walk on N}` (cue `walkon:N`, `narration_step.leg_walk_plan`) moves the leg's arrival to N s after the voice ends (replaces `{end}`), so the leg is N s longer with a silent last stretch. Adding/removing them re-renders the leg (`leg_changed_parts`).
- Attraction narration may carry `{next}` cues (one per photo after the first): `audio_step._write_photo_cuts` saves their times beside the audio (`<wav>.photos.json`), `img2vdo.photo_shares` gives each photo the time between cues (equal split otherwise; a cue change only refits from the kept clips), and photo credits follow the same times.
- Project setting `photo_clip_engine` (Project settings > Rendering, "AI photo clips"): `"cpu"` makes every attraction move the CPU 3D photo (`img2vdo._cpu_only` → `_parallax_clip`), ComfyUI never starts; its raw clips get their own key, so switching remakes them. Default `"ai"`. With it off, each photo can still be ticked for ComfyUI on its own: right-click the photo in the stop editor > "AI clip for this photo" (`Waypoint.imageAi`, a bool per photo parallel to `imagePans`, default off, hidden for a "none" preset and while the setting is on). It rides `attraction_step._resolve_attraction_ai` → `process_attraction_video(ai_flags=…)` → `_cpu_only(ai)`, which the photo's own tick wins; `needs_wan` starts ComfyUI only when a ticked photo has a moving preset, and the per-photo `"c3"` cache key means one tick remakes only that clip. The flag reaches the child renderer through the `clip_worker` job dict.
- A stop's own footage (`videos`/`videoSound`) with photos too: **each video takes the place of one photo, from the first** (`user_videos.photos_kept`: 1 video + 3 photos = the footage, then photos 2 and 3), and both go through `process_attraction_video(videos=…)` as one clip - the videos first, each a source beside the kept photos in the same even share split, normalised by `user_videos.normalise_video` into the same `raw_<stem>_<key>.mp4` (keyed by path+size+mtime, so it is normalised once) and fitted, labelled and credited with them. A replaced photo is never animated (`needs_wan`, `render_estimate`) nor credited (`photo_credit.credit_items`, `src/utils/photoCredits.ts`), though it still pops up in the leg. Footage with no photos: still `process_user_videos`. "Keep its sound" writes the same `<clip>.orig.wav` sidecar, silent over the photo slots (`img2vdo._write_kept_sound` → `user_videos.write_original_sound`). `{next}` cues are counted per photo, so a mixed stop ignores them and splits evenly.
- Japanese names in English narration (fast voice only): a dictionary entry with a kana reading is skipped for English lines, but `tts/japanese_names.py` remembers it; the Kokoro client sends `[Kuhonji](ja:くほんじ)` and `kokoro_server.japanese_sounds` turns it into Japanese phonemes the English voice speaks inline (mora by mora from misaki's kana table, not its G2P, which misreads っしょ; English r/sh/j, palatals as consonant+y, っ dropped, long o before n; bump `RULE_VERSION` when the rule changes). A reading written as `/phonemes/` goes to Kokoro English as-is (`[w](/…/)`) and is skipped by every other engine and by Japanese lines. Stress marks were tested and hurt (Whisper accuracy 86% → 62–76%). Qwen/Irodori don't get it.
- Attraction hand-held shake was removed 2026-10-31 (the user preferred the steady camera; it lives in git history). `img2vdo._fit_and_finalize(generated_pan=…)` marks a generated clip (denoise only, never user footage). Editor move "Walk Back" = `walkback`, walk-in's depth keyframes reversed.
- Place-name pills on a leg (`pin_icons.label_offset`) go below, above, right or left of their point, whichever covers the least route line. They also keep off each other and off the markers: `pin_icons.LabelSpace` (one per leg, made in `pedestrian` from the locked camera, seeded with the start/destination pins and the landmark dots - `LabelSpace.pin`, no gap, so a place's own pill still sits against its marker - and passed to `_landmark_layers` and both `_label_pill_layer` calls) holds every box in pixels. A spot that hits one is skipped; with all four taken the pill stacks a row (`LabelSpace.ROWS`) further out, and only a pill with nowhere free overlaps. A free spot beats a near one, which beats covering less route, so a lone pill lands exactly where it always did. `LEG_RENDER_VERSION` 25.
- Rendering: `pydeckrecorder/` (3D, deck.gl in headless Chromium via Playwright → frames → ffmpeg) and
  `spatial_renderer/` (legacy 2D overview/waypoint maps, mixin-composed `SpatialRenderer`). `mapfetcher/` = tiles, geometry, pacing, graphic overlays.
- AI/local servers (auto-started on demand, idle-watchdog stopped): Irodori TTS (`bin/Irodori-TTS-Server`, port 8088), Qwen3-TTS balanced voice (`bin/Qwen3-TTS`, port 8090, own venv) and Kokoro fast voice (`bin/Kokoro-TTS`, port 8089, own venv); the engine switch is in Settings > Voice,
  ComfyUI Wan2.2 image-to-video (`bin/ComfyUI`, port 8189 — not installed on this machine; falls back to
  the depth-parallax clip, `parallax_generator.py`), Ollama (11434). The pipeline stops TTS/ComfyUI between stages to free VRAM (8 GB-class GPU target).
- `bin/` (gitignored) also holds FFmpeg, GPSBabel, and an Ollama build.
- `services/logger/progress.py` — shared `tracker` for the single live "[mm:ss] [n/N] …" status line; use it rather than print().
  `tracker.stage()` = a new top-level stage, `tracker.show()`/`show_item()` = status inside it. `run_full_pipeline`
  must call `stage()` exactly `PIPELINE_STAGES` (7) times on every path — a skipped stage still announces itself
  (`tests/test_pipeline_stages.py`). The frontend's progress ring and stage list depend on it.
- Render log in the app: Rust streams stdout → `render-log`, stderr → `render-error`; both go through
  `src/utils/pipelineLog.ts`, which recreates the terminal's in-place behaviour (counter-only tracker updates fold
  into one row, ffmpeg `-stats` attaches to the current row, main.py's final JSON becomes one error row).
  `PipelineLogPanel.tsx` renders it (Simple / Details). The stage list is sent by Python first (`NAVIVI_STAGES`, `pipeline.STAGES`);
  if you add a stage or change an id, update `useStageLabels` there and the status-pill mapping in RenderOverlay. `.agents/scratch/pipeline-log/run.mts`
  (`node run.mts`) replays a real log through the parser.
- Comment style: tagged notes like `# [NOTE] [TTS] …`, `# [HACK] [Animation] …`, and long "why" docstrings. Match it.

## Gotchas

- **Edit files directly with Edit/Write. Don't write regex "patch_*.py" scripts** — earlier agents did (see
  `archive/`) and it caused encoding corruption and half-applied patches (commits `3b1cc28`, `5cc2943`).
  Mojibake like `running Python worker  Eand` in `lib.rs` comments is leftover damage.
- Files contain Japanese text and em dashes; keep UTF-8 without introducing BOMs.
- `.gitignore` excludes `*.md` (so a new Markdown file isn't committed unless it is in `docs/`, `.agents/` or is the README, or is force-added), most of `.agents/`, `.github`, `data/`, and media under `src-python`.
- The dev server ignores `src-tauri/**` for HMR; Python changes take effect on the next spawn, Rust changes need a rebuild.
  `src-tauri/.taurignore` ignores all of `src-python/**` (plus data/logs), so edits or downloads there never restart `tauri dev`
  mid-render. If a Rust change is needed, restart the app yourself.

## Git

- Remote `origin` = github.com/mzxrq/navivi; `main` is default. Work lands via PRs from `chore/*`, `frontend/*`, `feature/*` branches.
- Commit subjects mostly `feat: …` / `fix: …`. Commit/push only when asked.
- No `Co-Authored-By` / Claude attribution lines in commits or PR descriptions (user request).

## Housekeeping (.agents/)

- `CODEMAP.md` — what each frontend file does and its non-obvious behaviour. The user wants lean source with few
  comments: put explanations there, not in code (a short line only for a real trap). Update it when files change.
- `CLAUDE.md` — this file. `.claude/CLAUDE.md` is a one-line `@../.agents/CLAUDE.md` import so Claude Code auto-loads it without a file in the repository root (it is in git; the rest of `.claude/` is local).
- `TECH_STACK.md` — library list (shared with Antigravity).
- `scratch/` — throwaway scripts/notes for the current task; clean up when done.
  - `scratch/overlay-check/` — reusable visual harness: mounts the real App in headless Chromium with a mocked
    `__TAURI_INTERNALS__` (incl. `window.__emit(event, payload)` for render events), opens RenderOverlay, and
    screenshots/measures it at several window sizes. URL params: `theme=light|dark`, `locale=en|ja`,
    `stops=demo` (6-stop Shirahama route with stop-by, mixed modes, media, via points), `render=0` (don't open the
    overlay). `sidebar.mjs` / `sidebar-states.mjs` capture the sidebar and its menus/edit states. Copy `shoot.mjs` to the repo root to run it (needs
    `@playwright/test` resolution), with a dev server on :1420. The user often already has `npm run tauri dev`
    running on 1420; reuse it instead of starting another Vite.
- Layout facts: TitleBar is `h-10` (`z-100000`, above the `z-99999` dialogs/settings so its menu isn't blurred under them) and StatusBar `h-7` (`z-9999`); the user wants TitleBar to stay on top.
  Full-window overlays should inset `top-10` / `bottom-7` (StatusBar only exists in the editor view).
  `short:` Tailwind variant (App.css) = `max-height: 760px`.
- `archive/old-patch-scripts/` — historical one-off patch scripts from earlier sessions. Reference only; safe to delete.
- Other agent defs: `.github/agents/navivi-version-history.agent.md` (version-history feature brief).
