# services/vdoprocessing/spatial_renderer/pins.py

Notes moved out of `services/vdoprocessing/spatial_renderer/pins.py`, by the name they explain (first line numbers as of the move).

## PinPainter.color

Arrived waypoints get GraphicsEngine.arrived_marker_color; ones
still ahead keep the default marker_color (return None so
draw_marker falls back to it). "arrived" (set the instant the
traveler reaches the pin) rather than "triggered" (which only
flips once this popup's card clears the overview's min-trigger-gap
cooldown — see overview_animation.py) so the pin's own color
change never lags behind the real arrival.

## PinPainter.obstacle_points

A grid of points covering each pin's DRAWN silhouette, for use as
popup-layout obstacles (see CardLayout._layout_beside_popups, which
rejects any candidate card box containing an obstacle point).

Passing the route line alone isn't enough to keep a card off the
map's content. A pin is drawn from its anchor UPWARD — the teardrop's
tip sits on the coordinate and its head is ~2.5 radii above it (see
drawing.py's _PIN_HEAD_OFFSET_RATIO) — so a card placed just above a
waypoint lands squarely on the pin it belongs to, or on a
neighbour's. Sampled as a grid rather than one point for that same
reason: a single point at the anchor would only ever protect the tip.

## PinPainter._PIN_DECLUTTER_MAX_SHIFT_RATIO

How far a pin may be nudged from its true position to stop it
hiding (or being hidden by) a neighbour, as a multiple of
marker_radius. Deliberately small: the reason decluttering was
switched off entirely once before is that fanning a cluster onto a
circle around its shared centre moved pins clear off the route line
they sit on, reading as "this stop isn't really on the path". Within
~1.5 marker radii a pin still visibly belongs to the line it was
drawn on, which is enough to separate two dots that would otherwise
be exactly on top of each other.

## PinPainter._PIN_SAME_PLACE_PX

Below this separation (in pixels, measured on the pins' TRUE
positions) two pins are treated as one and the same place — see the
loop-route "S"/"E" case in the pair loop below.

## PinPainter._half_width

Half the width of this waypoint's DRAWN pin, matching
drawing.py's draw_marker: a stop-by renders as a small dot
(0.65 * marker_radius) inside a 3px white ring, everything else as
a teardrop whose head is marker_radius plus a 4px white halo.

## PinPainter.declutter

Nudges pins apart by the MINIMUM amount needed so no pin is
drawn completely underneath another, storing the result as
"pin_x"/"pin_y" (separate from the real "x"/"y", which trigger
detection, popup placement and leader-line anchoring all keep
using).

Two waypoints only a few dozen metres apart — four stop-by
landmarks around one small town, say — land on the same pixel at
a whole-route zoom, and the one painted last hides the others
outright: four stops in the data, three dots on screen.

This is a pairwise relaxation, not the fan-out-onto-a-circle pass
this function used to do. That version moved every member of a
cluster a fixed radius away from their shared centre, which
pushed pins clear off the route line they sit on (the reason it
was disabled outright), and it moved pins that were merely close
as readily as ones that genuinely overlapped. Here a pair is only
touched when their drawn silhouettes actually collide, each is
pushed out by half the penetration, and every pin's total shift
from its true position is capped at
_PIN_DECLUTTER_MAX_SHIFT_RATIO * marker_radius — so pins stay on
their line, and a cluster too tight to fully separate within that
cap ends up slightly offset (all of them visible) rather than
perfectly spaced somewhere off-route.

`route` (the drawn route's pixel points): a pin whose stop sits on it is slid back onto the line after each sweep,
so it moves ALONG the route and never off it (a pin pushed up to 1.5 radii sideways looked unconnected to the line,
worse once the course video zoomed in). A stop-by off the route is nudged freely as before.

## PinPainter.declutter.(line 177: `continue`)

Two pins on (essentially) the same pixel are the
same real-world place, not a cluster that needs
separating — a loop route's "E" sits exactly on
its "S" by definition, and label_and_color
already handles that deliberately with a single
half-green/half-red pin. Pushing them apart
would replace that one honest marker with two
markers for one place.

## PinPainter.declutter.(line 189: `for k, (wp, stays_on_line) in enumerate(zip(active`)

Re-clamp every pin back inside its own shift budget after
each sweep — applied here rather than inside the pair loop
so one pair's push can't be undone mid-sweep by a clamp
that a later pair would have relieved anyway.

## PinPainter.pop_scale

Size of a pin that popped in at wp["pop_frame"] (the video frame the
walker reached it), `now_frame` frames into the video: grows from
nothing with a slight overshoot (ease-out-back) over
tuning.PIN_POP_SECONDS, then stays at 1. 1 for a pin with no pop.

## PinPainter.draw

Draws one waypoint's pin at its real position (wp["x"]/wp["y"]
— "pin_x"/"pin_y" is the same point now, see declutter).

Label/color precedence matches the map editor's own MapArea.tsx
exactly: a stop-by waypoint (wp["data"]["is_stopby"]) ALWAYS renders
with its "+N" (data["stopby_label"], else "・") in stopby_color — even if it happens to be the
route's literal first/last point — since the frontend's isStopBy
branch is checked before start/end labeling and returns
unconditionally. Otherwise the very first/last points of the route
(the trip's actual start/end) are labeled "S"/"E"; every other pin
shows its precomputed visit order (wp["order"] — assigned once in
overview.py's active_popups setup, skipping stop-by waypoints in the
count the same way MapArea.tsx's normalIndex does).

## PinPainter.draw.is_circle

A closed place is a circle, not a teardrop: it is not a stop on the
walk, and the recap marks every stop it did make with a dot.

## PinPainter.draw_dot_color

Plain color dot, no number and no teardrop tail — the recap
family's marker shape (see draw_dot) for a caller that
already has its own color/position rather than a waypoint dict
(e.g. the ending highlight's own S/E marker, transitions.py).

## PinPainter.draw_dot

Plain color dot for the recap screen's "pill badge" style — no
number, no teardrop tail. The number now lives in the badge card
itself (see _render_pill_badge), so the pin only needs to carry
its color; a numbered circle there would just repeat the badge.
Unless the badge sat far from it (`badge_far`, see _layout_recap_cards): then the number
on both is what ties them together.

## PinPainter.label_and_color

Factored out of draw so other frame elements (e.g. the
end-of-video recap's leader lines, see _render_recap_frame) can be
colored to match a waypoint's own pin without duplicating its
S/E/stop-by precedence rules. Returns (label, color, split_color)
— split_color is None for every pin except a loop route's "E".

## PinPainter.label_and_color.(line 290: `if wp.get("order") == 1:`)

A short route where the route's literal last point is ALSO
its first real numbered stop (order 1 — e.g. start -> one
stop with no separate end popup) keeps showing "1" instead
of being overwritten to "E"; the number is more useful here
than a redundant end marker.

## PinPainter.label_and_color.(line 297: `if self._is_loop_route():`)

A loop route's "E" sits on the exact same real-world spot as
"S" — a plain solid red pin there loses that it's also the
departure point. Half green (start)/half red (end) says
"you're back where you started" at a glance, on the one pin
that actually represents both.
