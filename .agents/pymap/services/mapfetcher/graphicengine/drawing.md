# services/mapfetcher/graphicengine/drawing.py

Notes moved out of `services/mapfetcher/graphicengine/drawing.py`, by the name they explain (first line numbers as of the move).

## _PIN_HEAD_OFFSET_RATIO

Vertical distance from the pin's round head to its tip (cx,cy),
expressed as a multiple of the marker radius so the tail lengthens or
shortens proportionally as marker_radius changes.

## _draw_pin_ground_shadow

Soft dark ellipse under a pin's tip, where it "touches" the map —
a cheap per-frame substitute for a blurred shadow sprite (pins redraw
every frame, so a Gaussian blur here would be too costly); just an
alpha-blended ellipse on the small region around the tip.

## _pin_silhouette

A classic teardrop/balloon-pin outline: the round head plus the two
lines TANGENT to it down to the tip, rather than a separate triangle
drawn from the head's bottom edge — a tangent-line tail meets the
circle smoothly (no visible seam/notch at the neck), reading as one
continuous teardrop shape instead of a circle with a triangle stuck
onto it.

## RouteDrawer._mode_segments.(line 93: `if mode_history and len(mode_history) == len(path_`)

Group consecutive points into same-mode runs so each leg (e.g. a
ferry crossing) can be drawn in its own color, matching the
transport icon shown for that leg.
[NOTE] [Animation] Groups consecutive same-mode points into segments so each leg (e.g. a ferry crossing) draws in its own color.

## RouteDrawer._mode_segments.prev_point

Include the last point of the previous segment so the
drawn line has no gap at the mode boundary.

## RouteDrawer.draw_marker

Draws a classic Google-Maps-style teardrop map-pin marker with
its TIP anchored at (cx, cy) — the actual waypoint coordinate —
and the round head above it: one continuous teardrop silhouette
(round head + tail TANGENT to it, see _pin_silhouette) rather than
a circle with a separate triangle stuck onto it. The head's
center always shows a white circle with `number` (if given —
usually a 1-based visit order, or "S"/"E" for the route's actual
start/end) drawn inside it in dark, readable text. Pass `color`
to override self.engine.marker_color for this pin only (e.g. arrived
waypoints, or one of tuning.py's
START/END/DRAWN/STOPBY_PIN_COLOR).

`split_color`, if given, fills the RIGHT half of the pin body with
this color instead of `color` (the left half) — used for a loop
route's "E" pin, which sits on the exact same spot as "S": half
`color` (the start's green) and half `split_color` (the end's
red) reads as "this one point is both" instead of just showing
one color and losing that it's the same place as the departure.

`scale` sizes the pin about its tip (a pin popping in grows from the
spot it marks); below 0.6 its label is left off - too small to read.

`image`: path of the user's own pin picture (see pinimage.py). It replaces
the teardrop (and its label) for numbered/S/E pins; a stop-by dot, or an
image that cannot be read, keeps the teardrop.

## RouteDrawer._draw_circle_pin

A plain disc pin (a stop-by dot) with a white ring, its right half in `split_color` when given.
Returns (its radius, its centre y).

## RouteDrawer._draw_teardrop_pin.(line 208: `cv2.fillPoly(`)

White halo (slightly larger all round, including a bit past the
tip) so the pin reads against busy map tiles.

## RouteDrawer._draw_teardrop_pin.silhouette

Fill the WHOLE silhouette with the left color first, then
overwrite only the right half (x >= cx) with the split
color — via a mask rather than two separately-clipped
fillPoly calls, so the teardrop's own curved/tapered outline
(not a plain rectangle) is respected on both halves without
having to intersect it with a half-plane by hand.

## RouteDrawer._draw_pin_label

The white centre, with `number` inside it when given, in `text_color` (the pin's own color: a blue
pin's number is blue, a red one's red; tuning.PIN_NUMBER_TEXT_COLOR when none is given).

## RouteDrawer._draw_pin_label.hole_radius

White center — always drawn (not just when there's no number) so
every numbered pin gets the same dark-on-white number. Smaller
than before (0.65 vs 0.8) so more of the pin's own color shows
through around it.
[HACK] [Animation] Hole/font ratios (0.65, radius/26.0) are hand-tuned magic numbers to keep two-digit labels and "S"/"E" from overflowing the white center.

## RouteDrawer._draw_pin_label.font_scale

radius/26 — sized back down to fit the smaller white center
above (was radius/22, tuned for the previous 0.8 hole).

## RouteDrawer._draw_pin_label.(line 258: `if len(label) > 1:`)

Two-plus-character labels ("10", "11", ...) are visibly
wider than a single digit/letter at the same font_scale —
shrinking both a notch keeps them from crowding the white
center's edge the way a single character never does.

## RouteDrawer._draw_pin_label.text_x

Center on the glyph's own visual bounding box (th tall, plus
baseline for any descenders) rather than assuming no
descenders — round() instead of integer-divide keeps this
accurate at small radii too. getTextSize's box alone still
measurably undershoots upward — cv2.LINE_AA's stroke
rendering bleeds the visible ink down by roughly half the
stroke thickness beyond what getTextSize accounts for
(verified empirically across marker sizes 14-44px: without
this the number sits ~1-5px below true center, scaling with
thickness) — so pull it back up by that amount too.

## RouteDrawer.draw_compass

Draws a static north-up compass badge in the top-right corner
— a white circular disc, a red/gray "N"-up needle, and the four
cardinal tick marks. Static (never rotates) because every map
this renders is itself always north-up (pitch=0/bearing=0
throughout this codebase — see pydeck_overview.py's own comment
on why), so there's nothing for it to actually track; it's purely
an orientation cue for the viewer, the same static role a
Google-Maps-style compass plays when north-up lock is on. Drawn
in-place, directly on the background, so it's automatically
present on every frame copied from it afterward — same
convention draw_frame_border uses.

## RouteDrawer._draw_compass_ticks

Cardinal ticks — short lines just inside the disc's own edge at N/E/S/W, N drawn slightly
bolder/longer than the other three so it still reads as "the important one" even though the
needle itself already points there.

## RouteDrawer._draw_compass_needle

The needle itself: a two-tone diamond (red tip pointing north, gray tail pointing south) — the
classic compass-rose needle silhouette, rather than a plain arrow.

## RouteDrawer.draw_frame_border

Draws a solid frame border inset from the image edges — used to
give a zoomed-in residential map a distinct "picture frame" look
rather than bleeding to the video's own edges. Drawn in-place,
directly on the background, so it's automatically present on every
frame copied from it afterward.
