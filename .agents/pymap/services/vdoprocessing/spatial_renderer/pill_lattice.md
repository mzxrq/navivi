# services/vdoprocessing/spatial_renderer/pill_lattice.py

Notes moved out of `services/vdoprocessing/spatial_renderer/pill_lattice.py`, by the name they explain (first line numbers as of the move).

## PillLattice._ROUTE_CROSS_PENALTY

What a slot costs when the leader to it would be drawn over the route (see
_layout_recap_cards), in the same squared pixels as the distance to its own pin:
worth going this much further to stay clear of the line, no further. Every stop
SITS on the route, so near a junction every direction crosses something and an
absolute rule just exiles the badge to the far side of the frame.

## PillLattice._CLUSTER_ROOM

The clear space kept around a near-pin cluster's badges, in slot pitches, so the
pair reads as a pair and the next stop along doesn't sit flush against it.

## PillLattice._PAIR_DISTANCE_MARKERS

How close two pins must be, in marker widths on the rendered frame, for their
badges to be treated as one group and drawn touching (see _layout_recap_cards).

## PillLattice._CLUTTER_PULL_PX

What the busiest cell on the map costs a badge, as the distance in pixels it is worth
travelling to sit on flat ground instead (squared into the same units as the rest of the
cost). Kept modest because the recap fades its map back anyway: it breaks ties between
cells of similar distance rather than sending a badge across the frame for empty water.

## PillLattice._CLUTTER_REACH_PX

How far from its own pin clear space may move a badge. Past this the map's emptiness
buys nothing, so a badge steps off a busy town but never crosses a bay for open water:
on a loop whose start sits apart from the stops around it, the pull was splitting that
block in two, the start left beside its pin and 1, 2, 3 dragged out over the water.

## PillLattice._BADGE_BESIDE_PIN

How far from its pin a badge still counts as sitting BESIDE it, in badge heights: inside
this radius it may rest on the route line and its leader is never penalised for running
along one. The whole stretch of map it can cover is its own stop's, which the badge names
anyway — what the recap must not lose is the rest of the route.

## PillLattice._ROUTE_COVER_PULL_PX

What burying the route costs a badge, as the distance it is worth travelling to leave one badge
width of line clear (squared like the rest of the cost), capped at _ROUTE_COVER_MAX widths.
260 made a tall badge beside the Kada harbour (every cell there crosses the ferry line) worth a 350 px detour, so
stop 1 went to the island's row instead of beside 2 and 3 (2026-11-24); resting on the line by its stop reads better.

## PillLattice._BADGE_FAR_PX

A badge further than this from its pin no longer reads as its pin's: the pin shows its number
again (see pins.draw_dot) so the two still match up.

## PillLattice._RECAP_BADGE_GAP

Badges are spaced further apart than cards: two sitting flush read as a pair, and
only stops a few metres apart should read that way (see _layout_recap_cards, which
puts a cluster's own badges side by side with the tighter _RECAP_CARD_GAP).

## PillLattice._RECAP_BADGE_TOUCH_GAP

...and with no leader line to thread between them they are flush instead: a block of
badges reads as one strip of the route rather than a scatter of separate labels.

## PillLattice._recap_cards_badge_slots

One pass of the pill-badge lattice: one fixed text size — no scale search — the
narrow width alone is what gives a dense route room for every stop. Spaced out first
(_RECAP_BADGE_GAP, so two unrelated stops never read as a pair), packed tight if the
frame cannot hold them all that way: a badge no one can see is worse than two sitting
close. Returns the roomiest list seen so far.

## PillLattice._recap_cards_pick_slots.foots

Names are shown in full, never truncated — so a pill badge's lattice must be pitched
for the biggest badge among these popups (every cell has to fit the tallest and the
widest that could land in it); a popup with a shorter name just draws a smaller (not
stretched) badge inside its cell, see card_hs in _layout_recap_cards.

## PillLattice._recap_cards_pick_slots.(line 138: `for obstacles in (route_obstacles, None):`)

Second pass drops the keep-off-the-route rule: a map whose route
sprawls across most of the frame would otherwise leave too few
free slots to show every stop, and drawing them over the line
beats silently dropping some.

## PillLattice._recap_cards_reveal_order

Revealed in angular order around the cluster, so consecutive
reveals land next to each other on screen rather than jumping
about the frame.

## PillLattice._recap_cards_geom.geom.card_hs

Each badge's OWN height: its real untruncated name may be shorter
than the lattice's worst-case pitch, and anchoring against the
inflated lattice card_h here would aim some leaders at empty
space below its actual bottom edge.

## PillLattice._recap_cards_cost.cost

Use SQUARED Euclidean distance. This mathematically prevents leader
line crossings even in 1D collinear cases where standard Euclidean
distance would result in a tie and arbitrary assignment.

## PillLattice._recap_cards_cost.clutter_pen

Clear space first: of two cells about as far from the badge's pin, the one over flat
map (open water, a quiet block) beats the one over coastline, roads and place names.

## PillLattice._recap_cards_cost.(line 201: `per_pin[cost > self._CLUTTER_REACH_PX ** 2] = pull`)

`cost` is still pure squared distance here: out of reach, every cell is priced
as if it were the busiest, so being empty is no longer worth the journey.

## PillLattice._recap_cards_cost.near2

[NOTE] [Recap] A stop-by or closed place's badge may bury the route right at its own pin: it
is the one thing it names, and pushing it clear sent 神島's badge sideways, off its pin.

## PillLattice._recap_cards_pin_cover

What each slot costs per pin head it would hide: the route grid only holds a pin's anchor, but
a far badge's pin is drawn as a numbered teardrop (see pins.draw_dot) that must stay in view.

## PillLattice._recap_cards_route_cover

What each slot costs for the route (and pins) it would bury: a cell beside its own pin may
rest on the line (see near_free_r), but of two such cells the one leaving the line clear wins,
and a badge will go out over open water rather than sit on a dense loop.

## PillLattice._recap_cards_route_penalty

A leader that runs along or across the route line is hard to follow
and cuts the route in two. A slot whose line would do that costs
_ROUTE_CROSS_PENALTY — far more than any distance on a 1920x1080
frame, so the matching never picks one while a clear slot is free
anywhere, and only falls back to one if every alternative is taken.

## PillLattice._recap_cards_route_penalty.beside2

Not for a slot the badge is resting against its own pin in: that leader is a stub
on the stop's own spot, and penalising it is what sent the badge across the frame.

## PillLattice._recap_cards_clusters

Every stop is either in a GROUP or ALONE. A stop within
_PAIR_DISTANCE_PX of another joins its group (and through it any
stop near THAT one, so a run of close stops is one group, not a
chain of pairs); everything else stands alone. Measured on the
rendered frame, not on the ground: two stops a kilometre apart on
a city walk are as close on screen as two a hundred metres apart
on a mountain route, and it is the picture that has to read.
Only ever with its own kind: a stop and a stop-by that happen to
sit at the same spot are not a pair, and drawing their badges
touching would say they are.

## PillLattice._recap_cards_claim_cluster

Gives one cluster's badges the slot nearest their shared point and that slot's own
nearest neighbours. Returns (claimed slots, the free slots left, none overlapping a claim).

## PillLattice._recap_cards_claim_cluster.shared_cost.(line 301: `return geom.d2(s, (ax, ay)) + clutter_pen[s] + geo`)

Route cover moves the group's head only: its members keep to the cells beside it,
skipping only a cell that would hide a pin.

## PillLattice._recap_cards_claim_cluster.block

The rest take the lattice cells nearest the head, so a cluster's badges sit side by
side like everything else. They used to get boxes cut off-lattice right beside the
head's, at the tighter card gap: those were checked against the frame and the
summary card but against no box another cluster had already claimed, so two
clusters at one place (a stop and a stop-by are never grouped together, so a busy
corner has several) drew their badges straight over each other.

## PillLattice._recap_cards_claim_cluster.heads

A few nearest heads, judged by the pins their whole block would hide: the head's own cell
can be clear while the row it pulls in lands on a pin.

## PillLattice._recap_cards_lock_clusters

Stops only metres apart share ONE leader line (see _recap_cards_shared_leaders), so
the member that draws none can only be read by what it sits beside: its badge has to
sit with its cluster's. They claim their slots BEFORE the matching, which then works
around them — claiming them afterwards and handing the badge that held one the cluster
member's old far slot exiled it across the frame, away from its own pin.
Returns (the stops locked to a cluster, the free slots left).

## PillLattice._recap_cards_lock_clusters.(line 361: `continue`)

Numbered stops with no shared line: each badge takes the cell nearest its own pin and the run
ordering keeps them S, 1, 2 … Locked as one block the 8 Tomogashima stops only fitted in a row
300 px off 5, 6 and 7 (2026-11-24). Stop-by clusters stay one block.

## PillLattice._recap_cards_lock_clusters.edge

...and the slots right beside them are left empty, so the
cluster reads as its own group: a stop a kilometre up the road
packed flush against it looks like one of the pair. Given up
again if the frame would then run short of slots. Not without
leaders: nothing is then reading a pair off its shared line,
and the empty slot is just a hole in the block.

## PillLattice._recap_cards_match_kinds

Each kind keeps to its own part of the frame: a stop-by's badge sits with the other
stop-bys rather than between two numbered stops, where it reads as one of them. The
kinds are matched one at a time, stops first, so the ones carrying the route's
numbering get their pick, and a run of touching badges is then ordered by kind (see
_recap_cards_order_runs). Each slot used to be scored on its distance to the MIDDLE of
its own kind's pins as well (_KIND_PULL, weighed against the badge's own pin): on a
route whose stops fall in two groups — an island and the mainland — that middle is the
open water between them, and a stop with no near neighbour of its kind was pulled out
to sit in it, a long way from the place it marks. The run ordering does the same job
locally.

## PillLattice._recap_cards_lock_start

The start's badge takes the free cell nearest its own pin before anything else is
matched, and keeps it (returns its row, or None). Matched with the rest, a crowded
corner sent it to a block across the frame: on a loop the start is also where the
route ends, the one place the badge must be found.

## PillLattice._recap_cards_untangle

Safety net. The matching minimises pin-to-card-CENTRE
distance, while a leader actually stops at the card's near edge
(see _anchor_point), so the no-crossing property it guarantees is
very slightly approximate. Any pair that does still cross gets
its slots traded, which shortens both — so this strictly reduces
total leader length and always terminates.

## PillLattice._recap_cards_order_runs

One run of badges, one kind, in the order they were walked: a block of badges sitting
side by side reads S, 1, 2, 3 … E, then its stop-bys, then its closed places — a
stop-by between two numbered stops reads as one of them, and numbers out of sequence
read as nothing at all. Only badges in the same block trade cells, so a badge moves at
most along its own block and never across the frame to join its kind; a single empty
cell does not end the block (the matching leaves one in the middle of a block often
enough, and the stop on the far side of it still belongs to the group), two do.
A badge in `keep` (the start's) stays in its cell while its block is all one kind; in a block
with other kinds it is ordered too, so it never splits a row of stop-bys (it stays in that block).

## PillLattice._recap_cards_order_runs.rows

Rows are laid out per column (see _recap_card_slots), so two columns' rows can sit a
pixel or two apart where what is reserved below them differs; grouped by exact y, one
block would read as two.

## PillLattice._recap_cards_free_spot

The nearest clear (x, y) around `pin` for a cw x ch badge: inside `bounds` (left, top, right, bottom), off every
box in `others` (kept a half card gap apart) and `reserved_boxes`, and off the route and pins in `obstacles`.
Where the route leaves no such spot (a closed island the line loops around: 神島), one on the route but off
every pin in `pins` does: beside its own pin beats across the map.

## PillLattice._recap_cards_pull_in

A badge the lattice left more than _BADGE_FAR_PX from its pin, across the route from it, goes to the nearest clear
spot around that pin, cut to its own height. The lattice cell is as tall as the LONGEST name on the route, so beside a
pin in tight water (a coast, a ferry line) no cell fits, and the closed places, matched last, were sent across the
route to the top of the frame. Badges that merely sit far away stay on the grid. Kept only when it is clearly closer;
a cluster's or the start's badge (`locked`) stays with its group, and a numbered stop's (kind 0) keeps its place in
the S, 1, 2, 3 … run: pulling 9 out of its row read as a random order (2026-11-24).

## PillLattice._recap_cards_shared_leaders

Near-pin clusters (e.g. two stops a few metres apart) share ONE
leader line instead of each drawing its own line to virtually
the same spot — the member whose own slot ended up closest to
the cluster's centroid is the one that draws it (from the
centroid, not just its own pin); the rest draw none. Reuses the
same proximity clustering _layout_beside_popups' own hull-anchor
logic is built on (see _cluster_points_by_distance).
Returns ({rep index: shared pin point}, indices that draw no leader).

## PillLattice._recap_cards_leader_via

render_popup_box's own default elbow (no leader_via set) bends
horizontal-then-vertical — via_h below. Pick whichever of the
two possible 90-degree bends keeps both of its straight
segments off the route line (see _leader_crosses_route);
returns the OTHER bend only when it's the clear one, since the
default already matches via_h.

## PillLattice._recap_cards_leader_via.boxes

Every other badge's box: a leader that runs into one reads as if it belonged
to that badge, and since the badges are drawn over the lines it vanishes
behind one and comes out the far side. Counted first, the route second.

## PillLattice._recap_cards_stamp.(line 639: `LeaderStyle.clear(popup, leader_from=True)`)

Only the LINE starts from the cluster's shared point — the
pin itself stays where it is (Place.pin_x/pin_y is what draws
it, see pins.py's pins.draw).

## PillLattice._layout_recap_cards

Places EVERY pill badge at once and returns them in the order
they should be revealed. `total_points` (the route's) lets each pin wear its badge's color
(_recap_cards_match_pin_colors).

Used instead of _layout_recap_popups' spiral/masonry
search, which packs each card in beside its own pin. That reads
well for a handful of cards but cannot show a real route's full set
together: with nothing like enough free space beside a dense
cluster, its cards spiral far away and their leader lines tangle.
Here the candidate positions are a disjoint lattice of free space
(see _recap_card_slots), so no two cards can overlap however many
there are, and cards are matched to them by MINIMUM TOTAL leader
length via linear_sum_assignment. Minimising the total is what
keeps the lines untangled as well as short: if two leaders crossed,
trading the two cards' slots would shorten both (triangle
inequality), so a minimum-total matching cannot hold a crossing in
the first place.

Each badge's "recap_line_color" is stamped onto the popup here
too, so the per-frame draw never re-derives it — a badge must not
move or change color as later ones join it on screen (see
_render_recap_frame).

The badge is the slim vertical footprint (see
popup_box.pill_badge_footprint) at a FIXED text size — fixed-width
and far narrower than a photo card, so a dense/large route (20+
waypoints) still gets every stop its own slot instead of hitting
the lattice's capacity wall; a longer name only makes its own
badge taller (more name lines), never changes the text size, so
every badge in a recap reads at the same size.

`leaders` False (the recap): no leader line is drawn back to the pin at all — the badge
carries its stop's number and the pin on the map carries the same one, so the line only
added clutter. Nothing then has to be kept clear FOR a line, so the badges pack at the
tight card gap and none of the route-crossing or line-untangling work is done.

## PillLattice._layout_recap_cards.walked

Where each badge sits in the route, so a block of them reads S, 1, 2, 3 … E the way
the trip was walked, not in whatever order their pins happen to fall across the frame.

## PillLattice._recap_cards_match_pin_colors

A badge and its pin wear one color (with no leader line, color and number are all that tie them):
a numbered stop's pin takes its badge's own color (`pin_color`, see pins.label_and_color); a pin whose
color means something (S green, E red, stop-by black, closed red) keeps it and the badge takes it.
`total_points` (the route's) tells which stop is E; without it none is treated as E (the badges alone
cannot say: a loop route's E has no badge of its own, so the last badge is a numbered stop).
