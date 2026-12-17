# services/vdoprocessing/spatial_renderer/course.py

Notes moved out of `services/vdoprocessing/spatial_renderer/course.py`, by the name they explain (first line numbers as of the move).

## module

The "course" overview (settings.overview_style "course"): the whole route is
shown at once, then traced from the start while each stop's photo card pops in
beside it and stays, a stats card slides in with the totals, and the stop-bys
appear last. Timed by the course script's cues: {start} (the trace starts),
{n} (stop n reached; with {go} cues, only {go} stops are timed, at their {go}),
{end} (trace done, stats card) and {extras} (stop-bys).

## CourseOverview._render_course_overview

Renders the course overview video; with `preview_only`, just its last frame (laid out exactly as the video
is) to a PNG beside `overview_path`, no GL captures and no video, for a quick look at the badges.

## CourseOverview._render_course_overview.dense

The drawn path resampled every few px: a ferry leg is one long segment whose raw points are
only its ends, so a badge or card on the middle of it counted as covering no route.

## CourseOverview._render_course_overview.themed

The stop-by / closed notices are callouts on the map now (notice_callouts.py), not banners at the foot: their
old places are given back to the cards.

## CourseOverview._course_modes

Travel mode along the drawn path: each stop pinned to its own place on it, the raw route's mode read in
between (by share of the whole route; the island walk showed the boat until the return).

## CourseOverview._course_panels

Everything fixed on the frame, and `reserved`: the boxes the cards are laid out clear of (the
top bar, the stats card, the progress rail and the stop-by notices).

## CourseOverview._course_panels.themed

The discs-and-chips template unless the theme names a design: the corners already hold the top bar's
panels, and a third accent panel there was one too many (summary_card_style is the walk's).

## CourseOverview._reserve_notices

Adds the stop-by notice (bottom left) and the closed-place one beside it to `reserved`;
returns the closed notice's x offset.

## CourseOverview._course_cards

(laid_out, cards by index): one card per place with a photo, at its one spot and size for the whole video
("stay_box" / "stay_scale", laid out as the walk's: _layout_ring_cards), clear of the headline, the stats card
and the stop-by notice. A stop-by's card pops in with its pin at {extras}.

## CourseOverview._course_extra_labels

(sprites, positions) of the names beside the stop-by pins. A name goes beside the pin only where
no card names it, on the first side clear of the cards, pins and earlier labels.

## CourseOverview._course_plate_state

What is on the cards-and-pins layer at `t`; the layer is only rebuilt when this changes.
A card fades in when the trace reaches its place and stays. With "Cards stay up" off it closes when the next
one pops, and every card is back at its spot from `back_at` (the trace is done).
From `extras_at` the walked stops' cards fade back to _BADGE_DIM.

## CourseOverview._spot_schedule

(index, from, to) of every spotlight, one at a time: a card's turn starts at its voice cue, or when the one
before it has finished (its card stays hidden until then). Every card gets a turn; a crowd shortens the turns.

## CourseOverview._course_overlay

Cards and pins as their own layer: drawn over black and over white,
whose difference is each pixel's opacity. Blended over the traced
route, so the trace shows through their soft shadows (pasting every
changed pixel used to bring back the untraced line around each card).

## CourseOverview._course_frame

One frame: the map layer, then the panels. At a zoomed `view`, `zoomed` (view, GL map, scene, plate
state) redraws the map layer on the real map there; without it the whole-map layer is cropped to `view`.

## CourseOverview._course_rail_left

Where the rail starts at `t`: the margin, until the stop-by / closed notices come up at the
bottom left; then it shrinks, as each fades in, to the room right of the last one.
