# New project window: design

Agreed on the planning canvas (boards 14, 15, 16; notes q13, q14) and in chat on 2026-12-21.

## Why

Today's window ("Create New Route") is small, offers Ferry and Fly and "Fast render mode" that the team rarely uses,
and none of the choices that shape a video. The team wants the Projects screen's look and the main video choices up
front.

## What the user decided

- Title "New project", button "Create project", "Cancel"; the Projects screen's panel, tile and pill style, 16/12
  spacing, the app accent.
- Left: Name and Starting point in one row; Start from (Blank map, GPS file); then pill switches:
  - **Travel between stops**: Walk / Drive / Set per stop. Ferry and Fly leave this window (they stay in the map
    editor's per-stop menu). **Set per stop**: a new stop takes the travel mode of the stop before it.
  - **Look**: Classic / Dark / Light, and under it (not for Classic) the card look from board 16:
    Solid / Glass / Minimal / Bold, starting from the saved "my look", else Solid.
  - **Overview**: Walk the route / Whole route first / Route map.
  - **Opening**: Slideshow / Cinematic / Documentary.
  - **Narration**: Automatic / 日本語 / English.
  - **Title card** switch with title and subtitle fields (as today).
- Right: a live preview: the map at the starting point and the title card in the chosen look, updating while typing.
- Footer hint: "You can change all of this later in Settings."
- Fast render mode ("Quick draft") is removed.
- Brochure is not in this window (the assistant handles brochures).

## Settings each choice writes (all existing, except one)

| Choice | Setting |
|---|---|
| Travel Walk / Drive | `default_route_mode` "walking" / "driving" |
| Travel Set per stop | new `route_mode_per_stop: true` (+ `default_route_mode` "walking" for the first stop) |
| Look Classic | no `hud` (the classic look) |
| Look Dark / Light | `hud: { theme: "light", cards }` and `theme` "dark" / "light" |
| Card look | `hud.cards` (`CardLook`, src/features/editor/cardLook.ts) |
| Overview | `overview_style` walk / course / map |
| Opening | `intro_style` slideshow / cinematic / documentary |
| Narration | `narration_language` auto / ja / en |

## Approved wording (new)

| English | Japanese |
|---|---|
| Travel between stops | 地点間の移動 |
| Set per stop | 地点ごとに設定 |
| Look | 見た目 |
| Classic | クラシック |
| Automatic | 自動 |
| cards and colors | カードと色 |
| how the video shows the whole route | 動画でルート全体を見せる方法 |
| the intro before the walk | 歩き出す前のイントロ |
| language of the voice | 音声の言語 |
| Ferry and flying stay available per stop on the map | フェリーと飛行機は地図で地点ごとに選べます |
| You can change all of this later in Settings. | どれも後で設定から変更できます。 |

Already in the catalogs: New project, Create project, Starting point, Title card, Dark, Light, Overview, Opening,
Narration, Walk the route, Whole route first, Route map, Slideshow, Cinematic, Documentary, card look names.

## My calls

1. Defaults keep today's behavior where the board did not decide: Opening Slideshow, Overview Walk the route,
   Narration Automatic, Look Light (a new project is themed light today). Travel defaults to Walk (the board's pick).
2. The preview's title card is drawn in the app (CSS), labelled "Preview"; it approximates the video's card.

## Approaches

- **A. Rebuild NewProject.tsx in place, with a pure `newProjectSettings(choices)` mapping (chosen).** One window, one
  tested mapping, the existing search and file-picking code kept.
- B. A new component next to the old one: two windows to keep until the old is deleted.
