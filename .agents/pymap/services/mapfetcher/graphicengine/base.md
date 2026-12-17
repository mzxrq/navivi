# services/mapfetcher/graphicengine/base.py

Notes moved out of `services/mapfetcher/graphicengine/base.py`, by the name they explain (first line numbers as of the move).

## module

Shared setup for GraphicsEngine: __init__, font/image loading, shared constants.

[REFACTOR NOTE — carried over from the original single-file graphicengine.py]
This module previously could not be imported successfully as written:
`write_fade_clip` / `play_fullscreen_video` type-hinted a parameter as
`video_out: VideoExporter` with no `VideoExporter` import anywhere in the
file, and no `from __future__ import annotations` to defer evaluation —
Python evaluates function annotations eagerly at `def`-time, so this was
a guaranteed `NameError` the moment the class body executed. Likewise
`_load_font`'s `-> FreeTypeFont | Any` return hint uses PEP 604 syntax
that also needs eager evaluation deferred on pre-3.10 interpreters.
`read_image_safe`'s except-block also called `logger.warning(...)` with
no `logger` ever defined in this file — a second latent NameError on the
(fairly common) "image failed to decode" path.

Fixes applied below:
  1. `from __future__ import annotations` (PEP 563) — defers ALL
     annotation evaluation to strings, eliminating both NameErrors above
     without needing an eager, possibly-circular import of VideoExporter.
  2. A real `logger` via the shared `setup_logger` factory, consistent
     with every other service module in this codebase.
  3. `_load_font` is memoized (`self._font_cache`) — it was previously
     doing real filesystem I/O (TrueType file open + glyph table parse) on
     EVERY call to `render_popup_box`, which itself is invoked once per
     rendered frame for as long as a "baked" HUD popup is on screen. That
     turned an O(1)-amortizable cost into O(N) redundant disk I/O across
     an N-frame popup hold.

## _BUNDLED_FONTS_DIR

Bundled in the repo (services/mapfetcher/graphicengine/ -> up to src-python/
-> assets/fonts/) rather than relied on as a system font — Kosugi Maru
isn't preinstalled on Windows the way meiryo/msgothic are, so a bare
filename candidate would silently fall through to those instead unless
it's actually findable on disk.

## _GraphicsEngineBase.FONT_CANDIDATES_REGULAR

LINE Seed JP first — it's bundled (see _BUNDLED_FONTS_DIR above), so
it's the one candidate guaranteed to actually be found on disk,
rather than depending on whatever CJK font (if any) happens to be
installed on the machine this renders on. Unlike the previous
Kosugi Maru default, LINE Seed JP ships real separate weights, so
regular/bold each point at their own bundled file instead of both
falling back to the same one. _load_font falls through the rest of
each list only if the bundled file is somehow missing.

## _GraphicsEngineBase.FONT_CANDIDATES_EXTRABOLD

Heaviest bundled weight — for spots that want extra emphasis (e.g. a
title/badge) beyond plain bold. Falls back to the regular bold list's
candidates since only LINE Seed JP itself ships this weight.

## _GraphicsEngineBase.FONT_CANDIDATES_THIN

Lightest bundled weight — for secondary/caption text that should read
as lower emphasis than the regular weight (e.g. the outro card's
subtitle line). Falls back to the regular list's candidates since
only LINE Seed JP itself ships this weight.

## _GraphicsEngineBase.__init__.(line 135: `if mode_line_colors:`)

Per-mode route-line colors, merged OVER the class-level defaults
(see MODE_COLORS below) rather than replacing them, so a caller
naming one mode doesn't silently drop the rest. The pipeline
passes {"walking": line_color} here whenever a project chose its
own Route Line color in the map-appearance panel: the ordinary
leg then draws in the color the project actually picked, while
ferry/car/airplane keep their distinct accents, which is what
makes a crossing still readable as a crossing. Left as None,
every mode keeps its tuning.py default.

## _GraphicsEngineBase.__init__.self.line_thickness

Clamp to a sane minimum: a sub-pixel radius/thickness (e.g. a
stray 0.25 from a malformed settings file) would otherwise
render the marker/path as an invisible sliver. The pin needs
enough room for its teardrop shape AND a legible number inside —
6px reads as a bare dot, so the marker floor is higher than the
line-thickness floor.

## _GraphicsEngineBase.__init__.self.arrived_marker_color

Color a pin switches to once its waypoint has been reached, so
visited stops read differently from ones still ahead.

## _GraphicsEngineBase.__init__.self.card_border_color

Popup/summary card outline — configurable via job_config.json's
settings.card_border_color (BGR) / settings.card_border_thickness.

## _GraphicsEngineBase.__init__.self.summary_card_style

Which summary-card template render_summary_card renders (see
cards.py) — configurable via job_config.json's
settings.summary_card_style ("glass" default, or "taskbar" for
the new notification-flyout-style template).

## _GraphicsEngineBase.__init__.self.summary_card_labels

Every summary-card display string — bundled defaults from
assets/config/labels_ja.json, layered with this project's own
job_config.json settings.summary_card_labels override (any
subset of keys) — see .cards.merge_summary_card_labels.

## _GraphicsEngineBase.__init__.self._font_cache

See _load_font below — every popup card, summary card, and
landmark label chip loads a font on every frame it's drawn, so
without this a multi-second held card re-opens and re-parses
the same TrueType file from disk dozens of times over.

## _GraphicsEngineBase.__init__.self._image_cache

See read_image_safe below — a popup's own photo is re-read and
re-decoded from disk on every single frame it's held on screen
otherwise (render_popup_box calls this fresh each frame to
support its alpha fade), for however many frames that hold
lasts. Keyed by path only (render output files aren't touched
mid-render, so no mtime check needed) and always returns a copy
(see below) so a caller that draws directly onto its own result
— background map frames, unlike popup thumbnails, commonly do —
can't corrupt the cached array for the next read.
Only the last few: one engine draws the whole route, and keeping every stop's full-size photo
held hundreds of MB to the end of the render; a frame only reuses its background and current card.

## _GraphicsEngineBase.MODE_COLORS

Per-travel-mode line colors (BGR). Modes without an entry fall back to
self.line_color (the existing single-color behavior). Also used by
the summary card (cards.py) so each mode's stat column matches its
own route-line color. Values live in services/tuning.py.

## _GraphicsEngineBase.HUD_CORNERS

Supported fixed corners for popup/HUD cards. Order is the default
fallback preference when picking a corner automatically. Shared by
both CardPainter and FullscreenPopup, so it lives here rather
than in either leaf mixin.

## _GraphicsEngineBase._HUD_CORNER_MARGIN

Fixed screen-edge inset for a corner-anchored HUD card (popup or
summary card) — keeps it off the very edge of the frame.

## _GraphicsEngineBase._card_font

UI text font (pills, notices, pop-up labels); the dark theme
draws every line in Bold. Summary cards use _load_font directly.

## _GraphicsEngineBase._load_font.key

Memoized — without this, every popup card / summary card /
landmark label chip re-opens and re-parses the same TrueType
file from disk on every single frame it's drawn, for however
many frames that card is held on screen.
