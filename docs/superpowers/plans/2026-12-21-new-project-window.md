# New Project Window Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the New project window as board 15: the Projects screen's style, the video-shaping choices up front (travel, look + card look, overview, opening, narration, title card), a live preview, and "Set per stop" travel.

**Architecture:** A pure mapping `newProjectSettings(choices)` turns the window's choices into project settings; the window (NewProject.tsx, rebuilt in place) only holds choice state and calls it on Create. "Set per stop" is one helper the map editor calls wherever it makes a stop.

**Tech Stack:** React 19 + TS, Tailwind v4, Lingui (en/ja), react-map-gl; Vitest.

**Spec:** `docs/superpowers/specs/2026-12-21-new-project-window-design.md`

## Global Constraints

- Wording: only the spec's approved table plus strings already in the catalogs; Japanese exactly as the spec. No other new UI text.
- Card look values come from `src/features/editor/cardLook.ts` (`CardLook`, `FACTORY_LOOK`, `newProjectLook()`); do not duplicate them.
- Look Classic writes no `hud`; Dark/Light write `hud: { theme: "light", cards }` and top-level `theme` "dark"/"light".
- Defaults: Travel Walk, Look Light, card look = `newProjectLook()`, Overview walk, Opening slideshow, Narration auto, Title card on.
- Ferry/Fly and "Fast render mode" leave this window; nothing else about them changes (the map editor's per-stop menu keeps them; `skip_rich_media` stays a setting, just not offered here).
- Opening an existing project never changes its settings.
- UI rules: read `docs/agents/frontend-ui.md` first; the Projects screen (board 13 style, `src/components/ui/` Projects screen components from PR #110) is the visual reference: 16 px outer, 12 px gaps, 16 px panel padding, pill switches, accent `bg-navi`; icons only via `src/components/ui/icons.tsx`; no `font-mono`/`uppercase`/`tracking-widest`; American English; lean comments, explanations in `.agents/CODEMAP.md`; Edit/Write only, UTF-8 no BOM.
- After strings: `npm run extract && npm run compile`; changing an existing msgid drops its ja translation, so reuse msgids exactly.
- Commits: plain subjects, no Co-Authored-By or Claude attribution.

## Review Focus

1. A project created with Look Classic has no `hud` at all (the classic look), and Dark gives `theme: "dark"` with a themed `hud`.
2. "Set per stop": a stop inserted between two stops, or added first, gets a sensible mode (the previous stop's; the first stop "walking"), in every place the map editor creates stops.
3. Projects opened from disk keep their `default_route_mode` behavior when `route_mode_per_stop` is absent.
4. The window still works with no network (place search fails): Create stays possible with the default starting point.
5. A GPS-file start keeps today's import behavior (the chosen choices are still applied).

---

### Task 1: "Set per stop" travel

**Files:**
- Modify: `src/types/index.ts` (ProjectSettings gains `route_mode_per_stop?: boolean` with a one-line comment)
- Create: `src/utils/newStopMode.ts`
- Modify: `src/features/map/components/MapArea.tsx` (the 4 places using `settings.default_route_mode || "walking"`, ~lines 331, 372, 410, 441)
- Test: `tests/utils/newStopMode.test.ts`

**Interfaces:**
- Produces: `newStopMode(settings: ProjectSettings, waypoints: Waypoint[], index: number): RouteMode` — the mode for a stop about to be placed at `index` in `waypoints`.

- [ ] **Step 1: Write the failing tests**

```ts
it("uses the project's default when not per stop", () => {
  expect(newStopMode({ default_route_mode: "driving" } as ProjectSettings, wps(["walking"]), 1)).toBe("driving");
  expect(newStopMode({} as ProjectSettings, wps([]), 0)).toBe("walking");
});
it("copies the stop before it when per stop", () => {
  const s = { route_mode_per_stop: true, default_route_mode: "walking" } as ProjectSettings;
  expect(newStopMode(s, wps(["walking", "ferry"]), 2)).toBe("ferry");
  expect(newStopMode(s, wps(["walking", "ferry", "driving"]), 1)).toBe("walking"); // inserted after stop 0
  expect(newStopMode(s, wps([]), 0)).toBe("walking");
});
```
(`wps(modes)` builds minimal waypoints with those `routeMode`s.)

- [ ] **Step 2: Run, expect FAIL** — `npx vitest run tests/utils/newStopMode.test.ts`.
- [ ] **Step 3: Implement** `newStopMode`; replace the 4 MapArea expressions with it, passing the index each place inserts at (read each call site; an append is `waypoints.length`).
- [ ] **Step 4: Run, expect PASS; `npx tsc --noEmit` clean.**
- [ ] **Step 5: CODEMAP line; commit** `feat: set per stop: a new stop takes the travel mode of the one before it`.

---

### Task 2: Choices to settings

**Files:**
- Create: `src/components/ui/newProjectSettings.ts`
- Test: `tests/components/newProjectSettings.test.ts`

**Interfaces:**
- Consumes: `CardLook` from `src/features/editor/cardLook.ts`.
- Produces:
  - `type NewProjectChoices = { travel: "walking" | "driving" | "per_stop"; look: "classic" | "dark" | "light"; cards: CardLook; overview: "walk" | "course" | "map"; opening: "slideshow" | "cinematic" | "documentary"; narration: "auto" | "ja" | "en" }`.
  - `DEFAULT_CHOICES: Omit<NewProjectChoices, "cards">` per Global Constraints.
  - `newProjectSettings(c: NewProjectChoices): Partial<ProjectSettings>`.

- [ ] **Step 1: Write the failing tests:**
  - classic → result has `hud: undefined` explicitly (so a spread over defaults removes it) and no `theme`; dark → `hud: { theme: "light", cards }` and `theme: "dark"`; light → same with `theme: "light"`.
  - travel walking/driving → `default_route_mode` and `route_mode_per_stop: false`; per_stop → `route_mode_per_stop: true`, `default_route_mode: "walking"`.
  - overview/opening/narration map to `overview_style`, `intro_style`, `narration_language` unchanged.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run, expect PASS; tsc clean.**
- [ ] **Step 5: Commit** `feat: the new project choices as settings`.

---

### Task 3: The window

**Files:**
- Modify: `src/components/ui/NewProject.tsx` (rebuilt in place; keep its place search, GPS file pick, title card fields and create flow)
- Modify: `src/locales/{en,ja}/messages.po` (extract + the spec's Japanese)
- Test: `tests/components/NewProject.test.tsx` (create or extend the existing NewProject test if there is one)

**Interfaces:**
- Consumes: Task 2's `NewProjectChoices`, `DEFAULT_CHOICES`, `newProjectSettings`; `newProjectLook()`; existing `resetWorkspace` / `updateSettings` create flow in NewProject.

- [ ] **Step 1: Write the failing tests:**
  - The window shows "New project", "Create project", and the switches Travel between stops (Walk, Drive, Set per stop), Look (Classic, Dark, Light), Overview, Opening, Narration; no "Ferry", "Fly" or "Fast render mode".
  - The card look row (Solid, Glass, Minimal, Bold) shows for Light and Dark, not for Classic.
  - Picking Dark, Glass, Set per stop, Route map, Cinematic, English and Create calls `updateSettings` with what `newProjectSettings` returns for those choices (merged with the window's own fields: start coords, fps, title card).
  - The footer shows "You can change all of this later in Settings."
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** board 15's layout: two columns (choices left, preview right), header row with the dot title and Close, footer with hint, Cancel and Create project. Preview: a non-interactive map at the starting point (reuse an existing map piece, e.g. react-map-gl as MapArea uses, or `useMapThumbnail` if it fits; no new dependency), with the title card drawn in CSS in the chosen look and card look, labelled with the existing "Preview" string if present (else leave the label out). Strings exactly as the spec; then `npm run extract`, fill ja from the spec, `npm run compile`.
- [ ] **Step 4: Run, expect PASS; `npx tsc --noEmit`, full `npx vitest run`, and `npm run e2e` if the e2e suite touches the new project window (grep tests/e2e for "New project").**
- [ ] **Step 5: CODEMAP entry; commit** `feat: new project window in the projects screen style with the video choices up front`.

---

### Task 4: Place search that understands what people type

User report (2026-12-21): the starting-point search "doesn't accurately understand" what is typed. Tested live with the user's
example and variants (controller, 2026-12-21). OpenStreetMap (Nominatim) finds 三段壁, 白浜駅, 三段壁 駐車場 correctly; Mapbox
v5 and v6 miss them or answer 高知県's 白浜, so Mapbox is NOT used for these searches. What fails today:

| Typed | Today |
|---|---|
| 白浜の三段壁 | nothing (the particle の) |
| 三段壁洞窟 | nothing (a descriptive word glued on) |
| 白浜 三 (still typing) | 白浜 in 高知, 長野, 愛媛: no bias to the area |
| 南紀白浜 | places in China: no country bias |

NewProject.tsx and LocationSearch.tsx each call Nominatim directly with the raw text, label results by the first address part, and
(NewProject) have no country or area bias.

**Files:**
- Modify: `src/services/geocode.ts` — add `findPlaces` (below); `searchPlaces` stays unchanged for the AI planner.
- Modify: `src/components/ui/NewProject.tsx` and `src/components/ui/LocationSearch.tsx` — both use `findPlaces`; drop their own fetch code; keep LocationSearch's coordinate parsing and give NewProject the same; keep the debounce; abort a stale request when typing continues (AbortController); no search under 2 characters.
- Test: `tests/services/geocode.test.ts` (extend or create), `tests/components/NewProject.test.tsx`

**Interfaces:**
- Produces: `findPlaces(query: string, opts: { near?: GeoPoint; language?: string; signal?: AbortSignal }): Promise<FoundPlace[]>`, `type FoundPlace = { name: string; region: string; lat: number; lng: number }`; `relaxedQueries(query: string): string[]` (exported for tests).

Rules `findPlaces` follows:
- Nominatim only, through the existing `nominatimTurn` gap; `format=json&addressdetails=1&limit=8&accept-language=<language>`.
- Country: `countrycodes=jp` when `near` lies in Japan (lat 20–46, lng 122–154); otherwise none.
- Area bias: a soft `viewbox` of ±1° around `near` (not bounded), then results sorted nearest first.
- `name` = the hit's own name (`namedetails`/`name`, else the first `display_name` part); `region` = municipality + prefecture (or city + state) from `address`, e.g. "白浜町, 和歌山県".
- When a query finds nothing, try `relaxedQueries(query)` in order, stopping at the first that finds something, at most 2 extra requests:
  1. "の" between words becomes a space (白浜の三段壁 → 白浜 三段壁);
  2. a trailing generic word is dropped: 洞窟, 周辺, 付近, 近く, あたり, エリア, 観光, スポット, 公園 is NOT dropped (it is part of names);
  3. the longest single word of a multi-word query.

- [ ] **Step 1: Write the failing tests** (fetch mocked): `relaxedQueries("白浜の三段壁")` starts with "白浜 三段壁"; `relaxedQueries("三段壁洞窟")` contains "三段壁"; `findPlaces` with `near` in Wakayama sends `countrycodes=jp`, a viewbox, `addressdetails=1`, and `accept-language`; results come back nearest first with `region` from the address; an empty first answer triggers the relaxed query and its results are returned; NewProject typing "白浜" calls `findPlaces` with `near` = the current starting point and lists name + region per result; typing "33.68, 135.34" offers that coordinate without a request.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** No new UI strings.
- [ ] **Step 4: Run, expect PASS; tsc clean; full vitest.**
- [ ] **Step 5: Live check** (not a test): run `findPlaces` against Nominatim for 白浜の三段壁, 三段壁洞窟, 白浜 三, 南紀白浜, 三段壁 with near = 白浜 (33.68, 135.35); each must give a 和歌山県 白浜町 place first (南紀白浜 may give 白浜町 or 南紀白浜空港). Put the output in the report.
- [ ] **Step 6: CODEMAP lines; commit** `fix: place search finds what people type, near the map, with the area shown`.

---

### After the last task

Take a headless screenshot of the window (light and dark app theme) with the e2e harness or the screenshot harness in `docs/agents/frontend-ui.md`, and put it on canvas board 15 beside the mockup for the user.
