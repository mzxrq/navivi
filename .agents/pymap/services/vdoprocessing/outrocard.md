# services/vdoprocessing/outrocard.py

Notes moved out of `services/vdoprocessing/outrocard.py`, by the name they explain (first line numbers as of the move).

## module

Outro/end-card clip generator: the project title plus a numbered card for
every waypoint that has a popup image, as the video's closing clip. Two
styles (tuning.DEFAULT_OUTRO_STYLE / settings.outro_style):

- "scroll": cards three to a row in a centred column that slowly scrolls up,
  credits-style, under the pinned title until every card has faded out, then
  the logos alone, centred.
- "grid": one composited frame, every card squeezed onto a single screen,
  held for a fixed duration.
- "scrapbook": the stops' photos drop onto paper as polaroids, then a round
  stamp with the title, distance and travel time; then the logo end card.

Standalone (PIL-only compositing + a plain ffmpeg `-loop 1` hold), reusing
the same bundled Japanese-capable fonts as graphicengine/base.py rather
than duplicating font-candidate lists.

## _name_lines

A card's name on one line, else two split at a space or bracket, else between words, shrinking toward
`min_size` until a split fits; else three lines wrapped at those breaks; at `min_size` it splits where the line
fills and cuts the rest with "…".

## _rounded_thumbnail

Loads image_path, center-crops to size's aspect ratio, resizes, and
applies rounded corners via an alpha mask. Returns None if the image
can't be read.

## _rounded_thumbnail.(line 148: `try:`)

[NOTE] [Animation] Center-crop to the target aspect first, then resize, so
thumbnails fill their cell without letterboxing or distortion.

## trimmed_logo

The logo cropped to its ink (near-white margins dropped) and scaled to
`height`; None when it can't be read or is blank.

## _logo_plate

Every logo in LOGO_DIR, trimmed and scaled to one height, side by side,
together on one rounded plate if OUTRO_LOGO_PLATE_COLOR is set; None when
there are none. Scaled down as a whole when wider than `max_width`.

## _build_frame.cols

[NOTE] [Map] Column count grows with card count (capped at OUTRO_GRID_COLS_MAX);
cell size is then derived to fill the fixed canvas rather than a fixed cell grid.

## _draw_scroll_card.text

A long name first shrinks (down to OUTRO_SCROLL_LABEL_MIN_FONT_SIZE)
to fit the card's width, and is only cut with "…" past that.

## _build_scroll_page

One tall page `size[0]` wide: the title block on top, then EVERY card
(no OUTRO_MAX_CARDS cap - scrolling is what makes a long list fit),
tuning.OUTRO_SCROLL_COLS to a row inside a centred container
(OUTRO_SCROLL_SIDE_PADDING either side), each a rounded thumbnail with
its number badge and bold name underneath. One empty screen follows the
content, so scrolling to the page's bottom carries every card off the
top.

With a route `brief` (route_brief.build_brief) that has legs, the page is
the route timeline instead (see _build_route_page).

Drawn at the finished video's own size (tuning's px values are for the
704-high canvas and scale with it): an outro drawn small and stretched
up by the export has soft text that judders as it moves.

## header_height_1080

The pinned box's height without a custom one, in 1080-line px: what _build_scroll_page /
_build_route_page give `page.info["header_h"]` at a 1080-high frame.

## _header_box

(pinned header height px, its fill colour) for the outro's title box. `heading["header_height"]`
(settings.outro_header_height, in 1080-line units like the text sizes) replaces `natural`, but never
goes under `minimum` (the title would be cut off) or over 80% of the frame (some card has to show); `heading["header_color"]` is a colour
(settings.outro_header_color) or None for the page's own background.

## _heading_lines

(text, TextStyle, size px) for the kicker, title and subtitle, styled like
the intro's (settings.intro_*_style over its defaults). Intro sizes are in
1080-line units.

## route_cards

The route page's cards as (badge, leg index): S for the start (None), then each leg's destination 1, 2 ...
with the last E. A leg back to a place already reached (a return stop) gets none, so a trip that ends where
it began shows S only.

## _route_rows.rows

Leg cards OUTRO_ROUTE_COLS to a row; after the last one, a title and
every stop-by in route order (the start pin's first) as shorter cards.

## _RouteCardPainter

Draws the route page's leg cards: the destination's photo, its name and where the leg started,
and the travel mode, distance and time on the right.

## _build_route_page

The route page: the title, the trip summary, then one card per leg,
OUTRO_ROUTE_COLS to a row (the destination's photo, its name and where the
leg started, and the travel mode, distance and time on the right). The
page ends just below the last row.

## _draw_summary

A row of stat tiles (distance, time, places, longest leg), then, on a
trip with more than one travel mode, each mode's distance, time and share.

## _scroll_offsets

The page's top offset for every frame: a hold on the first screen, a
scroll that moves the SAME whole number of pixels every frame (with a
short whole-step ease in and out), then a short hold at the end.

A whole, constant step is what keeps moving text readable: a speed that
isn't a whole number of px per frame alternates short and long steps
(5, 6, 5, 6 ...), and the eye reads that uneven motion as judder.
`scale` is the page's size relative to the 704-high canvas the tuning
speed is given for. No scroll at all - one OUTRO_DURATION_SECONDS hold -
when there is nothing to scroll.

## _scroll_offsets.step

A page too long for OUTRO_SCROLL_MAX_SECONDS at this pace takes bigger
(still constant) steps instead.

## _scroll_offsets.n

Ease: whole steps growing evenly up to the cruising step, over at most
half a second (1, 2, 3, 4 for a step of 5).

## _scroll_offsets.(line 1138: `steps.insert(len(ramp) + cruise, rest)`)

The leftover (< one step) as one small step where the ease-out
begins, where a shorter step reads as part of the slowdown.

## _end_card

The logos under a small "Powered by" title, centred on the background
(the outro's plain colour unless given); None without logos.

## _scroll_frame_maker.fade

Per-row blend weight toward the background: 1 at the box / bottom edge,
0 once OUTRO_SCROLL_EDGE_FADE_PX in.

## _scroll_frame_maker.frame_at.(line 1206: `if pinned:`)

The fade grows in over the first `fade` px of scrolling, so nothing
is dimmed while the page sits on its first screen.

## _write_scroll_clip

Crops the tall page frame by frame at each _scroll_offsets offset, with
the title (the page's top `header_h` rows) pinned in a box that the cards
fade out under (no box when the page is not `pinned`), and pipes the raw frames straight into ffmpeg. Once every
card is gone the title fades into the logo end card.

## _write_scroll_clip.pinned

Not pinned: the title is a timeline text item whose box covers these same top rows. They are kept
plain background, so nothing shows there once that box ends, and the scroll ends when the cards are under it.

## scrapbook_layout

(card width, [(cx, cy, degrees)] per card, (cx, cy, radius) of the stamp): a loose grid below `top`
(px kept for the heading), rows snaking left-right-left with the cell after the last card kept for the stamp, columns chosen so the cards
come out as big as possible. `position`: where the cards sit in the room left below `top`, 0 = top, 1 = bottom.

## _foot

One right footprint, toes up, like the 👣 icon: the front of the foot leaning out, the heel apart below it.
Drawn at 4x and shrunk, so its edges stay smooth.

## _footsteps

(image, left, top) of each footprint walking from a to b along a gentle curve (the bend is a share of its
length, sideways), in walking order, left and right in turn, each turned the way it walks; none in the last `trim` px.

## decor_spots

x of the sun, the torii and the pine sprig's centre: at 20 / 30 / 80% of the width, pushed outward (to the
frame's edge at most) when a long heading (English) would reach them; the seal widens the heading's right side.

## _heading_decor

What sits behind and around the scrapbook's heading: soft mountain ridges fading out above the cards, a red
sun, a small torii on the ridge, a pine sprig, and a red seal beside the heading's biggest line (seal_text).
`lines`: (text, font, centre y) of each heading line. Drawn at 2x and shrunk, so the edges stay smooth.

## _scrapbook_heading

(heading lines to burn into the video, the band's height, the decor's heading lines, the sizes).

The title and subtitle across the top: a text-track item the editor can restyle (outro_step), or burned
in (burn_text) when the caller wants them in the video. Either way the cards keep below their band.

## _scrapbook_base

(the page with its heading band, the band without the title or None).

The band without the title is what the editor's preview covers the burned title with, to draw the live one.

## _scrapbook_timeline

The journey's timing: footprints walk from each card's spot to the next, and the card pops up when they get
there; after the last one they walk on to the stamp. Returns (when each card pops, (time, footprint) as the
walk reaches it, when the stamp lands, the clip's end).

## _write_scrapbook_clip

Footprints walk the route across the paper and each stop's polaroid (S, 1, 2 … E) pops up as they reach it, then a round stamp with the title,
distance and travel time lands in the bottom-right cell; then the logo end card, as after the scroll.

## _scrapbook_land

Paints the footprints reached and the polaroids that have finished popping by `t` onto the trail and the
pile; (footprints painted, cards landed, whether anything changed).

## _route_badges

The route's stops (stop-bys only when connected) as (S / 1 / 2 … / E, waypoint), numbered as the overview
pins are (route_inputs.stop_is_numbered): a stop-by shows its "+N" (counted over every stop-by of the route,
listed here or not), a closed place "×", a return stop the number of the stop it comes back to.

## _leg_detail_card

The route map pop-up's other side: from → to, the leg's distance and time big, then its modes (icon, name,
distance) and its climb. Drawn to fill the pop-up's photo area.

## generate_outro_clip

`themed` (theme, screens: outro_themed.py) draws the scroll as one screen per described place; if that
fails, today's scroll is drawn instead.
`settings` (the project's) give the scrapbook and map styles their pin and route colours and summary cards.
Builds the outro in `style` ("scroll" or "grid" - see the module
docstring) as an mp4; duration_sec is the grid's hold (the scroll's own
length follows the page). `size` is the finished video's frame size,
which the scroll is drawn at (default: the 1280x704 canvas). `brief`
(route_brief.build_brief) adds the per-leg route and trip summary, under
`heading` (intro_step.intro_heading: kicker, title, subtitle and their
styles, the intro's).
Returns the output path, or None (logged,
never raises) on any failure — an outro is a nice-to-have, not something
that should hard-fail a pipeline run.

## scrapbook_pieces

Every picture of the scrapbook clip, so `_write_scrapbook_clip` and `photoboard.spec.board_spec` draw from one place.
`walks[i]` leads into card i+1, the last into the stamp (as many walks as cards). `scrapbook_walk_seconds` is the one
rule for a walk's length (6 s in all past 10 stops); `board_spec` copies it into the layer defaults the user hasn't set.
