# Map editor redesign (design)

Board 17b "Map editor, version 2" on the planning canvas is the approved picture (2026-12-22: nothing missing, map camera
on arrival now, and the time to make the video must be accurate on every PC). Measurements below come from one full
forced render on 2026-12-22 (5 stops, fast voice, 12 cores, no NVIDIA GPU): **858 s**.

## Why

The team should be able to set up a whole video from the map screen without hunting through a bottom sheet, dialogs and
row menus. Every control the editor has today keeps a place; nothing is removed.

## Goals and limits

- One frame: left panel (Route, Look, Opening, Overview), map, right panel for whatever is selected.
- Selecting a leg works like selecting a stop.
- A map camera move when the walk arrives at a stop.
- An honest, accurate time to make the video.
- Not in this work: live preview of the finished video, free keyframing, per-place overview graphics.
- Existing projects open unchanged and do not render again because of this work.
- The window works from 1000 x 600.

## Build order: five pull requests, each usable alone

1. **Time estimate** (small, no layout change; today's status bar and Create video dialog show it)
2. **Frame, Route tab, Selected panel** (stops and legs)
3. **Map camera on arrival** (renderer, then its control in the More tab)
4. **Look, Opening and Overview tabs**, with a card preview drawn by Python
5. **Menu bar**, and the same frame around the video editor

## 1. Time estimate

### What is wrong today (`services/render_estimate.py`)

For the measured project the app says 393 s; a PC with no history would be told 386 s. The real time was 858 s.

- **Reused work is recorded as speed.** A run that reuses its voice files records "1,054 characters in 4 s". After a few
  such runs the app believes the voice takes seconds.
- **The amount of work is guessed.** The route counts 12 s per leg plus 8 s for the overview (56 s). The real overview was
  65 s long and the legs 50 s. Set leg lengths are ignored.
- **The starting numbers are far off.** The ending is assumed to take 8 s and took about 115 s. The CPU and GPU only pick
  a rough factor.

### Design

- **Record pieces, not stages.** Pieces: voice, upscaled photo, photo clip, intro, overview, leg, ending, outro, export.
  A piece is recorded only when it was really made, with its true size (characters, photos, or seconds of video).
  Reused pieces record nothing. Old history is ignored (a new file), because reused runs polluted it.
- **Keep unlike things apart.** Samples are kept per voice engine and quality, per photo clip engine, and per frame size.
- **Averages add up.** Rate = total seconds / total size over the last samples, not a median: legs differ by a factor of
  two (57 to 106 s for about 12 s of video) and the estimate is their sum.
- **Real lengths.** A leg uses its set length, else its finished voice file, else its script length; the overview the same.
  The sub course counts too.
- **Only what will be made.** Each render leaves the inputs of every piece in the project. A piece whose inputs have not
  changed counts as zero, so after editing one stop the app shows minutes, not the full time.
- **A short speed test on a new PC.** Once, when a project is first open and nothing else is running (10 to 15 s, in the
  background): draw and capture frames the way the route video does, encode a short clip, one processor test. It
  scales the reference costs from the measured run. It repeats if the processor or graphics card changes. If another
  job interrupts it, it runs again later.
- **Say how sure it is.** With no real render of a piece on this PC, the app shows a range. Once every needed
  piece has been measured, it shows one number.
- **Check itself.** Every render logs the estimate beside the real time.

### Done when

On this PC the estimate is within 20 % of the real time for: a full render, a second full render of a longer
project, and a render after editing one stop. The first-render range must contain the real time. Another PC can only be
checked by someone running it there. Other programs using the PC during a render still make it slower than any estimate.

## 2. Frame, Route tab, Selected panel

- Spacing, corners, headers and pills follow `2026-12-17-projects-screen-design.md`.
- **Top bar:** project name and save state; Map / Video switch; undo, redo, Settings, Make video.
- **Route tab:** search, stop rows, leg rows with their line color, Add stop, sub course under the list.
- **Selected, a stop:** name, type, tabs Narration / Photos / Videos / More. The current editors move in unchanged in
  behavior (`stopEditor/*`, `WaypointEditor`). Street view, permit note, on-route switch, custom marker, ending narration
  and outro description, which the board does not draw, go in More (ending ones only on the last stop).
- **Selected, a leg:** travel, path, length in the video, line color, via points, edit path, copy path, retrace.
- **Selected, nothing:** route totals and what is still missing before making the video.
- **Elevation** sits under Selected: the whole route, or the selected leg.
- **Bottom left:** time to make, Versions, Messages.
- **Small windows:** below 1200 px wide the Selected panel slides over the map and closes when nothing is selected.
- Selection stays in `useWorkspace` (`activeWaypointId`) with a sibling for the leg; no parallel state.

## 3. Map camera on arrival

A choice per stop: **Still** (default, today's picture), **Move in**, **Turn**.

- It plays in the time the arrival already has (1 s hold and 1 s slide before the photo; the plain hold when there is no
  photo), so no clip, voice or subtitle changes length.
- **Move in** zooms one level closer on the stop. **Turn** swings the map 20 degrees around the stop. Both ease in and out,
  and are mild on purpose for older viewers.
- The camera ends there. The next leg, or the ending, starts from exactly that view and eases back to north, so no cut
  shows. This means the turn angle joins position, zoom and tilt in the view handed to the next clip.
- Name pills, pins, photo card and its pointer stay on their places while the map is turned.
- Stored as `Waypoint.arrivalCamera` (`"in"` or `"turn"`; absent = Still). Changing it renders again only the leg that
  arrives there and the clip that follows.
- Not offered on the start, on stop-bys, or on stops where no leg arrives.

## 4. Look, Opening, Overview

- Look: theme, leg cards (Solid, Glass, Minimal, Bold), route line, pins, map, with Customize on the right.
- The card over the map is a real one, drawn by a small Python mode with the same code as the video.
- Opening and Overview take over today's `OverviewPanel`, `OverviewNarration` and opening settings. Remaining options from
  `VideoLookSettings` stay in Settings.

## 5. Menu bar and the video editor

- File, Edit, View, Route, Video, Help, built from commands that exist today. Shown when the pointer reaches the top edge
  or Alt is pressed; can be pinned.
- The video editor gets the same top bar, spacing and panels. Its behavior does not change.

## Approaches considered

- **Estimate: show the time left during the render instead.** Useful, but it does not answer "how long will this take?"
  before starting. Not built here.
- **Estimate: a table of known PCs.** Never complete and wrong for loaded or throttled laptops. The speed test measures
  the PC itself.
- **Editor: rebuild in one go.** Long unmergeable branch. The five steps above each leave a working app.
- **Camera: a longer flight on arrival.** Changes every clip's length and the voice timing. Using the existing pause does not.

## Checks

- Unit tests: recording skips reused pieces, rates, unchanged pieces count zero, range or single number, leg selection,
  camera field saved and loaded.
- Python tests: Still renders exactly the frames of today; Move in and Turn keep the frame count; the next leg's first
  frame matches the last one.
- Real renders on this PC for the 20 % target, before and after numbers in the pull request.
- Screens looked at in light and dark, Japanese and English, at 1440 x 900 and 1000 x 600.
