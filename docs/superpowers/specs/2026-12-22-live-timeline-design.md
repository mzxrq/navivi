# Live timeline (design)

Boards 20 (live timeline) and 21 (editing tools) on the planning canvas are the approved pictures. This document covers
board 20 and the large video / full screen part of board 21. The other tools on board 21 (menus, speed, magic cut, audio,
transitions) and keyframes come after this, each with its own plan.

## Why

Today the team waits for a whole render before the video editor shows anything, and a walk is a finished video that can only
be trimmed. A new line color changes nothing until everything is made again. The editor should show the video as it is
now, and only export should make a video.

## Goals

- Open Video as soon as there is a route: every part is on the timeline, with estimated lengths until its voice is ready.
- Walks play live. A new line color shows at once, with no waiting.
- Voices, photo clips, the overview and the ending are made in the background while the user edits.
- Only Export video makes a video, and it makes only what changed, a new line color included.
- The video area can be enlarged, and full screen works without exporting.

## Not in this work

- The overview and the map ending playing live (user's decision, 2026-12-22: background first, live later).
- The corner preview on the map screen (board 20b): it comes with the map editor redesign and uses the same player.
- Editing tools, keyframes, a Layers panel.

## The rule for everything generated (user, 2026-12-22)

**Whatever Navivi generates is its own object, the same kind of object the user can add by hand.** A person must be able to
take over completely: edit every object, and have export only put the objects together.

- Generated and hand-made objects live in the same lists (`overlays`, `texts`, `subtitles`, `sounds`). No second format.
- Navivi adds and updates its own objects. One the user changed or deleted is never overwritten or brought back.
- Nothing that is an object today may be drawn into a clip again, and this work draws nothing new into a clip.

| Already objects | Still drawn into the picture |
|---|---|
| Subtitles, titles, place names, photo credits, stop banners, the walk's info boxes (next stop, distance left, progress, compass), photo board parts | Photo cards during a walk, place-name labels and pins; the overview's cards, title and totals; the map ending's badges |

The right-hand column becomes objects in the step "overview graphics and Layers", which already follows the map editor.
The moving map itself cannot be drawn by FFmpeg: it is recorded once per walk, and FFmpeg lays the objects over it.

## Measurements (this PC, 13 s test walk and 65 s overview)

| | Time |
|---|---|
| Walk made as video | 54 s |
| Walk prepared for live play | 23 s, of which 20 s draws the info boxes' pictures and about 3 s is the walk |
| Overview made as video | 152 s; repainting unchanged photo cards took about half of a profiled minute |
| Live play, built-in AMD graphics | 23.6 of 24 frames a second |

## Approaches

- **A. The same recorder writes a plan instead of pictures (chosen).** The walk's recorder already sends the map page one
  instruction per frame. In live mode it keeps the instructions and takes no pictures; the editor plays them on the same
  page. Preview and export come from one piece of code, so they cannot drift apart. Proven for one walk.
- B. Rewrite the walk in the app. Smoother to extend, but two versions of every camera move and card to keep identical.
- C. Fast low-quality videos of each walk. Simple, but a color change still means waiting, which is the complaint.

## How it works

### Playing a walk

- `services/vdoprocessing/pydeckrecorder/` gains a live mode: same path through `pedestrian.py`, but `FrameSink` writes a
  plan (`fps`, the instructions, which frame each belongs to, where stop-by pauses cut the clip, the ring times that
  `ripple.py` paints today). Output: the map page, its pictures and `plan.json`.
- Plans live in `Documents/Navivi/Cache/live/<project>/`, never in the project folder. The page contains a placeholder where
  the Mapbox key goes; the app fills it in when it loads the page. A shared project can therefore never carry the key.
- The editor shows a walk in an iframe behind the existing overlay, title and subtitle layers. It follows the editor's play
  position (`player.ts`), so voice, music, trims, splits and seeking work as for a video clip.
- At most two walks are loaded: the current one and the next, so the switch has no gap.
- Colors: the project's line color, a mode's line color and one walk's own color are applied to the page directly. No new plan.
- If a PC cannot keep up, frames are skipped and the voice stays in time. Export is unaffected.
- If the page cannot load (no internet, no WebGL), the walk shows its still picture and says why.

### The timeline from the start

- `main.py draft <config>` writes `timeline.json` for every part in play order in a few seconds, without making media. It
  reuses the lengths, order and switches of `render_pieces.py`, so the draft and the time estimate agree.
- A part has `file_path` (where its video will be, so matching with later runs works as today), `duration`, and `state`:
  `estimated`, `ready`, plus `live` when a plan exists.
- Subtitles are drafted from the script's sentences, spread over the estimated length.
- When something is ready, the timeline is merged with today's `mergeRender`: order, trims, deletions and added items stay
  the user's. A clip whose voice came in takes the real length and later clips move along.

### Making things in the background

- The existing pipeline with a `live` switch, not a second pipeline. Everything is still checked for reuse, so a second run
  makes only what changed. Order: draft, walks with estimated lengths, voices, subtitles, walks again with the real
  lengths, photo clips, overview, ending.
- It reports each finished part, and the editor picks it up without waiting for the end.
- It starts by itself the first time Video is opened. **Pause** stops it; Resume goes on with what is missing. The choice is
  remembered per project.
- After an edit it waits 3 seconds with no typing, then lets the part in progress finish and continues with the new content.
- Editing the map or the video stays possible the whole time. One job at a time: Export video waits for the current part,
  then takes over.
- A part that fails shows "Could not generate this" with Try again; the others go on.

### What a part looks like while it is being made

- **Generating:** a still picture (the walk's map, the stop's photo, the overview's last version if there is one) with a small
  "Generating" label. Nothing more (user's decision).
- Its clip on the timeline has a dashed edge until the length is real.

### Making it faster

- Info box pictures are kept by content. Drawing them again for a walk with the same boxes takes no time. Target: a walk
  whose voice changed is ready in under 6 s; the first time stays about 25 s.
- The overview keeps its painted photo cards between frames. Target: at least a third faster, with identical pictures.
- Both also shorten today's renders.

### Export

- **Export video** records the walks that have no current recording, then puts the video together as today. The dialog shows
  the time estimate for exactly that.
- The line color becomes part of what decides whether a walk's recording is current. (Today it is ignored.)
- After an export the walk keeps playing live, so the next color change is instant too.

### Larger video and full screen

- Drag the bar above the timeline to resize; the size is remembered. An icon-only button switches between large and normal.
- A visible full screen button under the video and an entry in its right-click menu. Esc leaves. Space, arrows and M work there.

### Words the user chose

Regenerate (was Make again), Listen (was Hear it), Custom (was the Added lane).

## Existing projects

- They open with the clips they have. A walk switches to live when something about it changes.
- Walks whose info boxes are part of the old video stay that way until they are made again.
- A project whose line color was changed after its walks were made will record those walks at its next export, because the
  video did not show the chosen color.
- Projects without the themed look keep their boxes in the picture, live and exported.

## Build order: four pull requests, each usable alone

1. **Larger video, full screen, faster drawing.** Useful at once; no change to how videos are made.
2. **Live walks.** First, before anything else: prove a walk with a stop-by photo pause, sound in time with the picture, and
   play inside Navivi's own window. If one fails, stop and come back to the user. Then the live mode, the player, line
   colors, and export recording what changed.
3. **The timeline from the start.** Draft, background work with Pause, Generating states, automatic voices.
4. **Export video and lane names.** One big button, the export dialog's time, named lanes, old "generate first" screens removed.

## Done when

- A new project with 5 stops shows its whole timeline within 5 s of opening Video, and the first walk plays within 60 s.
- Changing the line color shows on the playing walk within half a second, and the export has that color.
- A paused frame of a live walk and the same frame of its export look the same, checked at 10 moments per walk.
- Voice and picture stay within 0.1 s of each other over a whole walk.
- An export after changing one stop makes only that stop's parts and the walks next to it.
- The user's own edits survive every background update (tests on `mergeRender` with estimated, live and finished parts).
- Not checkable here: other PCs, and long projects on a weak PC. The user's team tries those.

## New words

| English | Japanese |
|---|---|
| Full screen / Exit full screen | 全画面表示 / 全画面表示を終了 |
| Larger video / Normal size | 動画を大きく表示 / 元の大きさに戻す |
| Drag to resize the video | ドラッグして動画の大きさを変更 |
| Generating | 生成中 |
| Waiting | 待機中 |
| Generating voices: {done} of {total} | 音声を生成中（{done}/{total}） |
| Generating walks: {done} of {total} | 歩く区間を生成中（{done}/{total}） |
| Generating photo clips: {done} of {total} | 写真クリップを生成中（{done}/{total}） |
| Generating the overview | 全体マップを生成中 |
| Generating the ending | エンディングを生成中 |
| Everything is ready | すべて準備できました |
| Pause / Resume | 一時停止 / 再開 |
| Paused | 一時停止中 |
| The length is an estimate until the voice is ready. | 音声ができるまでは、おおよその長さです。 |
| Could not generate this | 生成できませんでした |
| Try again | もう一度試す |
| The live map could not be shown. Check the internet connection. | 地図を表示できませんでした。インターネット接続を確認してください。 |
| Regenerate | 再生成 |
| Lanes: Subtitles, Titles, Custom, Cards, Video, Voice, Music | 字幕、タイトル、カスタム、カード、動画、音声、音楽 |
| Exporting this video takes about {time} | この動画の書き出しには約{time}かかります |
