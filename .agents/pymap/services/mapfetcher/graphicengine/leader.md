# services/mapfetcher/graphicengine/leader.py

Notes moved out of `services/mapfetcher/graphicengine/leader.py`, by the name they explain (first line numbers as of the move).

## draw_leader_line.leader

Anchor to the pin's actual on-screen position — when
waypoints cluster, pins.declutter fans the drawn
marker out to "pin_x"/"pin_y", separate from the
waypoint's true "x"/"y". Anchoring here to the raw
x/y points the leader line at empty space instead of
the pin it's meant to connect to. "leader_from"
overrides both: a point this ONE line should start
from instead of its own pin (the recap's shared
line for a cluster of near pins — see
_layout_recap_cards), without moving the pin itself.

## draw_leader_line.line_color

Defaults to the card's own pin color (same as its
shadow tint below) rather than a flat neutral gray,
so the line, pin and card read as one color family;
a caller with several lines on screen at once (e.g.
the end-of-video recap) still passes its own
"leader_line_color" to tell cards apart.

## draw_leader_line.line_width

Callers showing many lines at once (the end-of-video
recap) thicken theirs — a 2px hairline gets lost
against a busy map once there are a dozen-plus cards.

## draw_leader_line.via

"leader_via" (set by _layout_recap_popups for a pin
that's part of a tight cluster — see its own
_padded_boundary docstring) routes the line through
an extra point on the cluster's shared outer
boundary first: pin -> via -> card, instead of a
single straight pin -> card line that would cut
through the cluster's interior. The FINAL segment's
anchor is computed from the via point (whichever
edge of the box is nearest to where the line is
actually arriving FROM), not the pin, so that last
stretch still reads as "coming from the cluster's
edge", not from the pin itself.

## draw_leader_line.r

The overview's cards: one straight line from the pin to the nearest point of the card, which is
what the layout keeps clear of every other card (RingLayout._ring_attempt).
On the ROUNDED card: stopping at the square corner left a gap there. Ends 2 px inside, under it.

## draw_leader_line.anchor_x

Connects the card back to the waypoint's own pin
— pick whichever edge (or corner) of the box is
actually nearest the pin, then route through one
elbow bend (horizontal, then vertical) rather
than a raw diagonal: the common editorial-map
leader-line convention, and it reads as drafted
rather than a stray line cutting across the map.
Skipped when the pin and card already share an
axis (anchor equals the pin on one coordinate) —
a straight segment there is just as tidy.
