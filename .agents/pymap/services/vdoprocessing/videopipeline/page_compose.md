# services/vdoprocessing/videopipeline/page_compose.py

Notes moved out of `services/vdoprocessing/videopipeline/page_compose.py`, by the name they explain (first line numbers as of the move).

## module

Puts the leg video and the stop's pictures side by side (docs/superpowers/plans/2026-12-09-page-layout.md, phase 3).

`layout.sections` (services/page_layout.py) say where each kind of clip sits on the frame. The video is still a row of
clips one after another; a leg clip goes into its section and every other section holds a still: the last frame of the
latest clip of that kind before it, else the first frame of the next one, else black. The composed clip has the same
length, sound, narration, captions and texts, so the timeline treats it as the clip it replaces. Only legs ("route") and
attraction clips take part; the intro, overview, finale and outro stay full frame.
shortcut: stills are held, not played; a section that plays its own clip at the same time as another would need the
timeline to carry two video lanes.

## _leg_banners

The user-made banners a leg wrote beside its clip (themed_leg.write_banners) with the seconds into the leg this
file starts at (a leg cut at a stop-by is several files), or None.
A clean leg (a `<first clip stem>.cards.json` beside its clips, ThemedLegHud) gets None: its cards are timeline layers,
so page_compose neither draws them nor composes the leg for them. A baked leg (no card file) keeps its banners.

## _banner_list

The concat list of a banner's pictures, one entry per run of frames showing the same one: the figure follows
the walked share at that moment of the leg.

## compose

`clips` with each leg and attraction clip replaced by its side-by-side version when the project has sections.
A clip that cannot be composed (ffmpeg missing or failing) stays as it was, with a warning.
