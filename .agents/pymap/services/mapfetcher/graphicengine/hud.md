# services/mapfetcher/graphicengine/hud.py

Notes moved out of `services/mapfetcher/graphicengine/hud.py`, by the name they explain (first line numbers as of the move).

## rail_left

Where the progress rail starts: None (the margin) with no notice up, else NOTICE_RAIL_GAP right of the last
one. `notices` is (right edge, opacity) left to right; the rail eases over as each fades in or out.

## HudPainter._stopby_notice_layout

Fonts, wrapped body lines and every box of the stop-by notice for
a w x h frame: (scale, title_font, body_font, lines, ribbon box,
body box). Shared by the drawing and by `stopby_notice_box`.

## HudPainter._stopby_notice_layout.notice

As wide as its longest line (so the given line breaks hold), within
a sensible range; anything longer still wraps.

## HudPainter.stopby_notice_box

(x0, y0, x1, y1) the notice covers, so cards can be kept off it. `x_offset` slides
it right of the bottom-left corner, for a second notice beside the first; `y_offset`
moves it down (negative: up), for a themed layout that places the banners elsewhere.

## HudPainter.render_stopby_notice

Bottom-left notice for the round stop-by markers: a ribbon with
tuning.STOPBY_NOTICE_TITLE over a white rounded card with the marker
itself and tuning.STOPBY_NOTICE_BODY (they are optional extras).
`alpha` fades it as one unit. Colors are BGR, like the frame.

## HudPainter._stopby_notice_layer

The notice's RGBA layer (soft shadow, body card with its text, titled ribbon) and where its marker goes:
(layer, marker x, marker y, marker icon diameter, layout scale).

## HudPainter._rail_geometry

(rail height, cap diameter, bar top, bar height, left x, right x) of the bottom rail,
shared by the track drawn per frame and the sprite of ticks and caps drawn once.
`left` is where the rail starts (default: the margin).

## HudPainter.render_route_progress_rail

The whole route as one line across the foot of the frame: a tick per stop at its
own share of the distance, the first and last behind their pin's glyph, and the
trace's progress filled in from the left. `marks` is (fraction, glyph, BGR colour)
per stop, in route order. The track and fill are drawn straight onto the frame (they
change every frame); only the ticks and end caps are a cached sprite. `left` starts the
rail further right (the course recap shrinks it beside the notices).

## HudPainter.render_route_progress_rail.(line 231: `if mode and end > x0:`)

The traveler rides the head of the fill, shrunk to the rail: the same walker,
ferry or vehicle as on the map, so the two read as one journey.

## HudPainter._progress_rail_sprite.last_right

Two stops a few metres apart put their ticks all but on top of each other, so a
number that would land on the one before it slides right until it clears: the tick
stays at its true distance, only the number moves.

## HudPainter._top_banner_card.(line 322: `draw.text((pad_x - bbox[0], pad_y - bbox[1]), text`)

Same ground as the leg HUD's #hud-banner: pill_bg is the accent color itself now, so the text
is the theme's pill_text (white), not tuning.ACCENT_COLOR -- that would be invisible on itself.

## HudPainter.render_top_banner

A dark rounded-pill caption centered near the top of the frame —
the OpenCV/PIL equivalent of pydeckrecorder.pedestrian's own CSS HUD
banner (same dark pill + bold white text), for the 2D
spatial_renderer overview's dynamic "next stop" caption. Sized to
fit `text` exactly (plus padding) rather than a fixed card_size,
since the destination label's length varies waypoint to waypoint.
`alpha` fades the whole pill (not just its own soft edges) the same
way composite_card_on_frame's own `alpha` does for popup/summary
cards, for a consistent fade in/out. `align="left"` docks it `left_margin` px from the left edge.

## HudPainter._HUD_PANEL_CACHE_MAX

The persistent corner panels of the 2D overview, the same in every style:
the project's title on the left; what is left of the route over the whole
route on the right. Accent ground / white text, the same pill as
render_top_banner, so the HUD reads as part of the video's palette rather
than a neutral card. Drawn on every frame, so finished panels are
memoized on their own text (which only changes a few times a second).

## HudPainter.overview_hud_panels

(left, right) panels of the top bar, None where there is nothing to say. A title too long for
OVERVIEW_HUD_TITLE_MAX_WIDTH of the frame is cut short with an ellipsis.

## HudPainter._composite_pill

Shared alpha-composite of a finished RGBA PIL pill onto `frame`,
anchored by whichever edge margin the caller gives (render_top_banner
duplicates this inline for its own center/left anchoring; this is
the edge-anchored case the new HUD chips share).
