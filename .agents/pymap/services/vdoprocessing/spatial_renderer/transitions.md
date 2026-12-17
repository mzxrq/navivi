# services/vdoprocessing/spatial_renderer/transitions.py

Notes moved out of `services/vdoprocessing/spatial_renderer/transitions.py`, by the name they explain (first line numbers as of the move).

## module

Cut/fade and blur-out transition primitives, plus the end-of-video recap,
summary card, and higher-zoom "callback to where the journey began" highlight.

## _MAX_ENDING_HIGHLIGHT_HOLD_SECONDS

The ending highlight's final hold stretches for leftover narration (see
_render_ending_highlight's remaining_audio_seconds), but never past this.

## Ending.__init__.self.renderer

The renderer, for the state the ending shares with the overview: the last frame written, the tail length,
the recap plate and where the summary card sits.

## Ending._BLUR_KSIZE_DIVISOR

Divisor/floor used to size _blur_out's max Gaussian kernel radius
relative to the frame's short edge (see the comment at its call site).

## Ending._DEFAULT_FREEZE_SECONDS

Default hold time (seconds) used when a popup's own "freeze_seconds"
is absent from its data.

## Ending._SAME_POINT_RADIUS_MULTIPLIER

Multiplier on marker_radius used to decide whether a nearby waypoint
pin would land close enough to the featured pin to be treated as
"the same point" and skipped in _draw_nearby_waypoints.

## Ending._ROUTE_LINE_MARGIN_MULTIPLIER

Multiplier on max(w, h) used to bound the off-screen margin route
points get clamped to in _draw_route_line_on_extent.

## Ending._ken_burns_hold

Slow, continuous zoom-in on `frame` itself while it's held on
screen (the classic Ken Burns photo effect), toward (zoom_cx,
zoom_cy), instead of holding one static frame. No second image
involved and no cut/fade to build or align — `frame` is already
the genuinely higher-zoom, freshly fetched tile, so this is just
motion added to what's already on screen. Kept to a modest zoom
range (well under 2x) so the source stays crisp — it's magnifying
pixels that are already there, so a large zoom would soften
visibly, but this range doesn't. Returns the final (most-zoomed)
frame written, so a later hold can continue the zoom from there.

## Ending._blur_out

Writes a progressive out-of-focus blur of `frame` (increasing
Gaussian blur radius each frame) as a soft closing beat, and
returns the final, most-blurred frame. Used as the video's actual
last frames instead of a hard cut or fade-to-black — a bare cut
would jump straight into whatever plays next, and this reads
smoothly even when the next clip opens on this exact picture.

## Ending._render_recap_and_summary

Builds the end-of-video recap and fades the summary stat card in
on top of it, returning how long (seconds) the caller should hold
on the result before moving on. Updates self.renderer.last_frame; does not
write that final hold itself, since the highlight
(_render_ending_highlight) may still need to run first.

The recap shows EVERY waypoint's card at once, fading in together
from the clean map in a single crossfade rather than trickling in a
few at a time. The whole set is laid out up front into the frame's
free space (see _layout_recap_cards) — disjoint slots, so no two
cards can overlap, matched to pins by minimum total leader length,
which leaves the lines both short and uncrossed — and every pin is
already visible on `outro_frame` regardless. All of this is written
directly here (not left to the caller's own trailing hold loop), so
the returned outro_hold_sec covers only the summary card's own hold
on top of the fully-revealed recap.

## Ending._render_recap_and_summary.base_plate

Clean plate (see pre_popup_frame's own comment above) rather
than self.renderer.last_frame, which can still have a not-yet-finished
popup fade-out baked into it. Preferably the walk's PIN-FREE
plate (_recap_plate, stashed by _animate_overview_frames):
the recap marks each stop with its own plain dot instead
(_render_recap_frame), and a dot drawn over the teardrop pin
the walk left behind would leave that pin sticking out
around it. The fullscreen photo comes later, in
_render_ending_highlight after the zoom — never here.

## Ending._render_recap_and_summary.(line 212: `if summary_card is not None:`)

The summary card is composited onto the SAME target frame the
recap cards fade into, and both cross-fade in together below —
it used to fade in on its own, after the recap cards had already
settled and held, which read as two separate reveals.

## Ending._render_recap_and_summary.fade_sec

The beat where every stop's card is still up, before they all
become badges, is written by the walk itself (see
_animate_overview_frames' own RECAP_CARD_HOLD_SECONDS tail) —
there the cards are still live, so one that popped as the walk
ended finishes fading in instead of freezing half-drawn.

## Ending._ENDING_HIGHLIGHT_WAIT_SECONDS

How long to hold the higher-zoom map (with its marker + leader-lined
popup) before handing off to the fullscreen photo transition — the
"switch to higher map, then wait a bit" beat.
Timing/zoom values below live in services/tuning.py — the shared home
for hand-tunable constants across spatial_renderer + graphicengine.

## Ending._BIG_MAP_ZOOM_LEAD_SECONDS

How long to push in on the CURRENT wide map (before cutting to the
freshly fetched close-up tile) so the highlight beat reads as
"zooming FROM the big map INTO the start point" rather than a
close-up simply appearing. Longer duration = smaller per-frame zoom
step at the same fps = a smoother push, less of a "skip" feel right
up to the cut.

## Ending._BIG_MAP_ZOOM_TARGET

How far that lead-in push zooms in, before the cut — pushed further
in than before (1.9x) so the map is already close to the residential
sequence's own zoom level by the time it cuts, rather than stopping
at a middling zoom and leaving a second, more noticeable jump for the
residential clip that follows this video.

## Ending._draw_route_line_on_extent

Redraws the route line on a freshly fetched close-up tile — the
ending highlight's own extent is a genuinely different (much more
zoomed-in) map than the main overview render, so the pixel-space
path drawn there doesn't carry over; this reprojects the lat/lon
route (stashed by render_overview as stage._route_latlon_path) onto
THIS frame's extent instead. Drawn before pins/markers so it sits
underneath them, matching the main overview's own draw order. A
no-op when there's no stashed route (e.g. render_overview wasn't
given an extent to reproject from in the first place).

## Ending._draw_route_line_on_extent.margin

Generous but bounded margin — keeps genuinely nearby off-screen
stretches connecting properly across the frame edge without
letting a wildly out-of-view point blow up into huge coordinates.

## Ending._draw_nearby_waypoints

Draws a marker (_draw_ending_pin: a dot, or a teardrop per the
storyboard) for every OTHER job_config waypoint that happens to fall
inside this freshly fetched close-up tile — the featured waypoint
(at exclude_px/exclude_py) gets its own dedicated marker drawn
separately by the caller, so it's skipped here. Uses the same
S/E/stop-by/number precedence as everywhere else (via
pins.label_and_color), computed from each waypoint's real
position in job_config's own waypoints list.

## Ending._draw_nearby_waypoints.total_wp

job_config's own "waypoints" array holds only the INTERMEDIATE
stops — the true start/end live in separate "start_point"/
"end_point" keys (see _render_ending_highlight's own zoom_point
lookup) — so index 0 / len-1 here are just the first/last
intermediate stop, NOT the route's real S/E. Without the +1/+2
offset, pins.label_and_color's own index==0 / index==total-1
checks (written assuming the FULL route's points array, where
those positions genuinely ARE S/E) mislabeled those two
intermediate waypoints as "S"/green and "E"/red.

## Ending._draw_nearby_waypoints.(line 336: `from services.vdoprocessing.route_inputs import sa`)

A project whose list ALSO holds its start (and end) as the first (last) waypoint: those are S/E
themselves, so the numbers start after them, as in the overview (they were one too high).

## Ending._draw_nearby_waypoints.(line 364: `if self.renderer._is_loop_route and pos == total_w`)

A loop route's job_config waypoints list ends with a
synthetic "(Return)" entry at the SAME coordinates as the
route's own start/end — the real S/E pin already covers
that point (see _is_loop_route's half-green/half-red pin
elsewhere). The exclude_px/exclude_py check below is meant
to filter this out too (same coords as the featured point),
but at this highlight's high zoom, a tiny lat/lng rounding
difference between this entry and the true end_point can
put it just outside that pixel radius — showing up as an
extra, oddly-numbered pin sitting right next to S/E (e.g.
"12" for a 10-stop route). Skipped outright here instead of
relying on the distance check to catch it.

## Ending._draw_nearby_waypoints.wp

"arrived": True — this only ever runs at the very end of
the video, once the whole route (every waypoint) has
genuinely been visited, so every pin here should show its
own arrived_marker_color, same as it does for the rest of
the video, rather than falling back to the DEFAULT
(not-yet-visited) marker_color — visibly wrong whenever a
project has customized the two to different colors.

## Ending._draw_ending_pin

One place's marker in the ending zoom, in the shape the storyboard names (ending_pin_shape): a
teardrop with the pin's own label and color, else a dot in `dot_color` (default: the pin's color).

## Ending._ending_adjacent_latlon

The neighbouring stop that biases the highlight's framing (choose_route_focus_view's
next_lat/next_lon), so the shot shows the way the route leads. On the START that is the
first waypoint (the leg heading away); on the END fallback it is the last waypoint
(the leg arriving into it).

## Ending._ending_must_fit_latlon

Every waypoint (stops and stop-bys, which often sit just off the route and get
cropped) worth keeping in shot; choose_route_focus_view treats it as a reward only.

## Ending._ending_pip_hold_seconds

The pip picture is held briefly (tuning), stretching to cover narration still left
once the lead-in + wait have played, capped so a bad audio length can't run away.

## Ending._fresh_highlight_popup

A copy of the featured popup placed fresh on the close-up as a full leader-lined
pop up card (the one the fullscreen transition grows out of, not a pill badge).

## Ending._fresh_highlight_popup.(line 451: `for _stale_key in ("pin_x", "pin_y", *_STALE_RECAP`)

[NOTE] [Popup] featured_popup is the same dict the recap just stamped with its own
shrunk card_scale, a wide-frame beside_box and pill flags, and pin_x/pin_y is a
declutter position in the overview's pixel space; left in, the card would draw at
the recap's size and the leader line would anchor on a stale spot.

## Ending._fresh_highlight_popup.(line 457: `self.renderer.layout._layout_recap_popups([{"popup`)

Short-leader placement (starts ~55px from the pin); render_popup_box's own fallback
is meant for corner-avoidance and can land the card far across the frame.

## Ending._capture_ending_zoom_frames

Real re-rendered deck.gl frames for the lead-in + wait push, or None if the capture
raised (the caller then falls back to the static-tile path).

## Ending._capture_ending_zoom_frames.route_latlon

The route this video drew (stashed by render_overview), so the push settles
on a view that keeps the line through this point in shot.

## Ending._play_dynamic_ending

Writes the whole highlight beat (lead-in + wait + pip hold) from the captured GL
frames, with the card popping in once the zoom settles. Returns the highlight popup.

## Ending._play_dynamic_ending.(line 566: `frame_px, frame_py = RouteGeometryProcessor.projec`)

[NOTE] [Popup] Re-projected against THIS frame's extent: with route_latlon the push
interpolates toward choose_route_focus_view's end view, which doesn't keep the
point on one pixel (the last frame's projection left the marker over open water).

## Ending._play_static_ending

Static-tile path: a lead-in push on the wide map, a hard cut to a freshly fetched
higher-zoom tile, then a continuous Ken Burns zoom while held. Returns the highlight
popup, or None when there is no tile to show.

## Ending._play_static_ending.self.renderer.last_frame

Zoom toward the stop at px/py in the highlight image's own pixels (featured_popup's
x/y are overview-map pixels, a different image).

## Ending._play_ending_fullscreen

The narration has ended by now: the photo grows to fullscreen, holds briefly and
blurs out. True when it played (the video's hard ending).

## Ending._play_ending_fullscreen.self.renderer.last_frame

Blur out rather than cutting on the photo, which would jump straight into the next
clip even when it opens on this same picture.

## Ending._render_ending_highlight

End-of-video highlight: a hard cut (no transition) from the
recap straight to a freshly fetched, genuinely higher-zoom map
centered on the trip's START point — with its own marker and a
leader-lined popup, featuring the start waypoint's own photo —
then, while it's held, a slow continuous Ken Burns zoom-in on that
same image (rather than a static freeze), before handing off to a
fullscreen photo transition (if that waypoint's
image_display is "fullscreen") or just hold on the pip card. A
"callback to where the journey began" reveal to close the video,
rather than repeating the end waypoint's own photo (already shown
in the recap). Falls back to the end waypoint/point if there's no
start one available.

The highlight beat itself opens with a lead-in push toward the same
point on `clean_map_frame` — a plain map+route+pins plate with no
popup cards or the summary stat card baked in (pass the recap's own
pre-popup-card frame here; falls back to self.renderer.last_frame, cards and
all, if not given) — before the hard cut to the freshly fetched
close-up tile. Zooming on the clean plate rather than self.renderer.last_frame
(which by this point has every waypoint's leader-lined photo card
AND the summary card composited on top) keeps that lead-in a plain
map push instead of dragging a screenful of cards along with it.

When `bounding_box` is given AND settings.overview_background is
"pydeck", the lead-in push and the cut-to-a-second-static-tile
above are BOTH replaced by one continuous sequence of genuinely
re-rendered deck.gl frames (mapfetcher.pydeck_overview.
capture_pydeck_zoom_sequence) — the map itself gets visibly
sharper terrain/street/building detail as it zooms in, rather
than a digital crop of one already-fetched image. Falls back to
the static-tile path automatically on any capture failure.

Returns True if the fullscreen photo transition played and the
caller should treat this as the video's hard ending (write nothing
further) — the fullscreen photo, once reached, is meant to be the
last thing the video shows, not fade back down to the map for a
trailing pause. Returns False otherwise (pip hold, or this highlight
didn't run at all — no point to zoom to, or the image fetch
failed — never worth losing an otherwise-finished render over), in
which case the caller's normal trailing pause still applies.

`remaining_audio_seconds`, when given, is how much narration is
still left to play once this highlight starts — its own final hold
stretches to cover that (never shrinks below the tuning default),
so the highlight stays up until the closing line (distance/stats)
finishes, rather than the caller's own fixed floor cutting it off
early with narration still playing over a frozen last frame.

## Ending._render_ending_highlight.(line 740: `logger.info(`)

Diagnostic: a False use_dynamic_pydeck, or a capture that returns nothing without
raising, otherwise leaves no trace of why the static-tile path ran.

## Ending._render_ending_highlight.lead_in_n

[NOTE] [Animation] The camera moves only through lead-in + wait (zoom_n real
frames); the pip hold reuses that final frame, a real hold that also skips
browser round-trips for identical frames.
