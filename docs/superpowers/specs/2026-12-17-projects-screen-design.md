# Projects screen redesign (design)

Approved on the planning canvas, board 13 "Projects screen, version 1 refined (team's pick)", 2026-12-17.
First screen of the whole-app redesign; the rest of the app follows its spacing and accent rules later.

## Why

The team found the title screen cramped and generic. They like the style of Lyrica (OUTLOUD's lyric-video editor):
floating rounded panels, one bold accent, pill controls. Navivi keeps its own identity (map thumbnails, route, navi blue)
and copies no layout or colors from Lyrica. The team asked for precise, pleasing spacing and a customizable accent.

## Layout (1440 x 900 reference; scales with the window)

One CSS grid, `padding 16`, `gap 12`, columns `64px | 312px | 1fr | 304px`, rows `48px | 1fr | 40px`.

- **Rail** (col 1, rows 1-2): rounded 20 panel. Top: the Navivi mark in an accent circle; it opens About (`AboutPanel`).
  Then the Projects icon (active). Bottom: the accent picker (one dot per accent theme, the current one ringed) and the
  Settings gear (opens app settings).
- **Top bar** (cols 2-4, row 1): left, a pill switch of Projects / Templates (Templates = today's template and demo list).
  Right: "Open project…" (dark pill) and "+ New video" (accent pill), 48 px tall.
- **New video panel** (col 2): header row; the assistant box (only when AI is ready, `useAiReady`); a 2x2 grid of
  start tiles, 64 px tall: Draw on a map, GPS file, Photos, Brochure (Brochure needs AI: greyed with "needs AI
  (Settings)" when AI is off). Each tile starts the existing flow it names; a tile with no existing flow is left out.
  Below: Templates (today's templates).
- **Your projects panel** (col 3): header row with the count; a search field and the existing grid/table toggle; a
  3-column grid of cards (16:9 thumbnail, name, one meta line). Click selects; double-click or Enter opens. The
  right-click menu stays.
- **Selected panel** (col 4): header row; 16:9 thumbnail; name; a details table of what the app already knows
  (stops, folder size, last opened); a full-width accent "Open"; a 2x2 grid of secondary pills for the most used menu
  actions (Create video = Quick Render, Language version, Export for sharing, Show folder). The first project is
  selected by default; with no projects, the panel invites "New video".
- **Status line** (cols 1-4, row 3): a 40 px pill showing the app version (a running render when the app already
  knows one). Guide and What's new come later with the guide work.

## Visual rules

- Spacing: 16 outer, 12 between panels, bars and cards, 16 inside panels, 8 inside tile and button groups.
- Every panel header is the same 24 px row (8 px accent dot + 14 px semibold label), so headers line up across columns.
  The dot appears only on panel headers.
- Corners: panels 20, cards 14, tiles 12, buttons and fields fully round.
- Colors from tokens only (`App.css`), in dark and light themes; no gradients. Panel = one surface step above the
  frame, tiles and cards one more step.
- Text on the accent switches to dark or light by the accent's luminance so it stays readable (pink needs dark).
- Typography: sentence case, no uppercase, no tracking-widest, no font-mono (user preference).
- Icons from `components/ui/icons.tsx` only (never lucide directly); icon-only buttons get a `Tip`.

## Accent

Add a sixth accent theme `pink` = `#FFABDF` to `App.css` (same token set as the others) and to the `AccentTheme` type,
the Appearance tab swatches and the rail picker. Default stays navi blue. The rail picker and the Appearance tab
set the same `accentTheme` (one source).

## Data: show only what exists

Shown: thumbnail, name, stops and folder size (`useProjectStats`), last opened. Not shown until the app records them:
per-project status chips (Ready / Exported / Creating %), video length, distance, the "Look" row. No fake values.

## Out of scope

The editor screens, the guide, What's new, any new project data.

## Checks

Typecheck, vitest, Lingui extract + compile with Japanese for every new string (carry Japanese over when a msgid
changes), screenshots in the harness (`.agents/scratch/overlay-check`, `view=title`) in en/ja, dark/light, AI on/off,
at 1440x900 and at the app's minimum window size.
