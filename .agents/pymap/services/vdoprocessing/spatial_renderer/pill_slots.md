# services/vdoprocessing/spatial_renderer/pill_slots.py

Notes moved out of `services/vdoprocessing/spatial_renderer/pill_slots.py`, by the name they explain (first line numbers as of the move).

## PillSlots._recap_card_slots

Candidate card positions on a disjoint lattice covering the WHOLE
frame — not just its border — minus any that would cover the route
line, a pin, or `reserved_boxes` (the summary card's own corner,
composited over the recap afterwards).

`near_free_r` (with `centers`) is how far from a pin the keep-off-
the-route rule is waived. Every stop SITS on the route, so that rule
leaves no slot at all beside a pin on a route that hugs a coast or a
street: each badge is then placed in the nearest open space, which
is across the water, and the frame fills with long crossing leader
lines. A badge resting against its own stop, over a few pixels of
line, reads better than a line chasing it across the map.

Spanning the interior is what lets a card sit in open space near
its own pin instead of being pushed out to the frame edge: a route
with a big empty region in the middle (open water, say) has plenty
of room there, and leaving it unused both wastes the frame and
makes every leader line longer than it needs to be. The lattice
pitch is the card's own size plus a gap, so two slots can never
overlap however many cards end up placed, and it is centred in the
leftover space so the arrangement doesn't bias to one side.

## PillSlots._recap_card_slots.band_top

Rows are laid out in the band slot_ok actually allows — below the top clearance, above
the caption band — not across the whole frame height. Measured over the frame, the last
row came out just below the caption band and every cell in it was then thrown away: a
tall badge (the lattice is pitched for the longest NAME) lost a whole row of the frame
to nine pixels, and the stops down there had no cell within reach of their pins.

And per COLUMN, against whatever is reserved below it (the summary card's corner, the
stop-by notice): those columns' rows stop above it, so their bottom row lands where a
full-height badge still clears. One row for the whole frame instead put that row where
only a short name fitted, and the longest name on the route — the one whose badge is
tallest — was pushed out of the block of stops it belongs to and left on its own.

## PillSlots._slots_column_rows

Row origins for the column at `x`.

A reserved box over the TOP of the band (the course style's headline, as wide as
its longest line) shortens the column from above; one below it from below. Cutting
the bottom back to a top box's own top edge left those columns with no rows at
all, and the headline spans half the frame: every badge was crowded into the
right-hand columns, a long way from its own pin.

## PillSlots._slots_slide_bands

Columns sharing one band (the same reserved boxes above and below) move their rows together within the
band's spare height: up, centred or down, whichever leaves the most cells clear of the route and pins (centred
on a tie), so the rows stay aligned. Centred only, the course style's one row under its headline sat on the
closed places and the ferry line right of Tomogashima, and 9, 10, 11 had no cell beside the island.

## PillSlots._slots_by_pin

Every slot still comes off the one frame-wide lattice, so badges
line up in columns and rows however they are matched; what
`centers` changes is WHICH cells are offered: the cell each pin
sits in and the ring around it, nearest pin first. A cell beside
its own pin may cover the route (near_free_r) — that is the
point of asking for it.
