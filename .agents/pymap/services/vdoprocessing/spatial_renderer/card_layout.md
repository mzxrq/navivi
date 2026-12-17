# services/vdoprocessing/spatial_renderer/card_layout.py

Notes moved out of `services/vdoprocessing/spatial_renderer/card_layout.py`, by the name they explain (first line numbers as of the move).

## CardLayout._attach_stopby_groups

Works out which stop-by waypoints are shown as part of which
stop, stamping "stopby_group" on each host and "stopby_host" on
each stop-by it owns.

A whole run of consecutive stop-bys — connected or not
(job_config's `connectToRoute`, reaching us as
data["connect_to_route"] — see render_step.py) — plays as ONE
continuous stop: the video stays frozen, showing each stop-by's
own card in turn (see _play_stopby_batch), all the way through
the run and not resuming the traveling animation again until it
reaches the next REAL (non-stop-by) waypoint.

WHERE that stop freezes depends on whether the run has a
connected member:

* If the run's FIRST stop-by is connected, the route genuinely
  runs through it — so the traveling animation continues up to
  THAT point (not stopping short at the real waypoint before it),
  and it becomes the host every other stop-by in the run (later
  connected ones included) attaches to. Several connected stops
  in a row don't each get their own separate freeze/resume —
  only the first one triggers the stop; the rest just join its
  group like any other member.
* Otherwise (the run starts with an unconnected stop-by), there's
  no real path point to travel to yet, so it's shown during the
  previous NORMAL waypoint's stop instead, same as every other
  member behind it.

This also covers the route's own start pin (index 0): a stop-by
right at the beginning of the trip is played as its own little
stop before the traveler sets off, same as any other waypoint's
batch — see _animate_overview_frames' own dedicated call for the
start pin's group, made once up front rather than through the
main per-frame trigger loop (index 0 never "arrives" there the
way every other waypoint does).

A stop-by with no preceding real waypoint at all (nothing to host
it) is left ungrouped, and keeps the old pop-on-proximity
behaviour — never shown at all would be worse.

`pass_by` (walk and map overviews): no batches at all — every stop-by (connected or not) and
closed place pops up on its own as the walker passes it (_is_loose_stopby).

## CardLayout._attach_stopby_groups.first_stopby_of_run

True only for the very next stop-by right after a real waypoint
(or at the very start of active_popups) — i.e. "is `ap` the
FIRST stop-by of a fresh run". Only that first one ever gets a
chance to promote itself to host; every later stop-by in the
same run (connected or not) just joins whatever host the run
already settled on. Cleared the instant any stop-by is seen,
and set again only by the next real waypoint.

## CardLayout._attach_stopby_groups.(line 113: `continue`)

Skipped in video export: pops up on its own as the walker
passes (see _is_loose_stopby), never part of a batch.

## CardLayout._attach_stopby_groups.host

The first stop-by since the last real waypoint, and it's
connected: the traveling animation genuinely runs all
the way here, so it becomes the new host for the rest
of the run instead of everything sitting back at the
real waypoint before it.

## CardLayout._wants_recap_card

Gets a card on the walk and a badge in the recap: anything with a
photo, and every stop-by/closed place even without one — its name
belongs in a badge like the rest, not drawn bare on the map.

## CardLayout._recap_popup_set

The popups the recap lays out: one badge per PLACE. A return stop ("Add return stop") is a
second visit to a place already on the map — same spot, same photo, and since v54 the same
number — so its badge would sit beside the first visit's saying the same thing twice. A loop
route's "E" is the same case, the same real-world place as "S". Both are dropped here, the
place showing through its first visit's own badge.

## CardLayout._is_loose_stopby

True for a stop-by that still pops on its own, on proximity,
        exempt from the sequential-arrival gate — i.e. an UNCONNECTED one
        with no host waypoint to be batched at (see _attach_stopby_groups,
        which only leaves a stop-by hostless when nothing precedes it).

A connected stop-by is loose as well: the walker passes every
        stop-by, so it pops up where it sits instead of arriving in
        sequence like an ordinary stop.

## CardLayout._nearest_lattice_slot

The free lattice slot closest to (pin_x, pin_y), or None if the
lattice is full. Last-resort placement for a card whose own
near-pin search came up empty (see _layout_beside_popups) — the
same disjoint grid the recap lays every card out on, so whatever
it returns cannot overlap another card, only sit further from its
own pin than the near-pin search would have liked.

`route_obstacles` is honoured here as well as by the near-pin
search: without it the fallback would happily plant a card on the
route line or on a pin, which is exactly what the near-pin search
had just refused to do — the card would end up further from its pin
AND covering the map.

The lattice for a given frame/card size is the same every frame, so
it's built once and cached: this is called per un-placed card per
frame, and rebuilding it each time would be pure waste.

## CardLayout._nearest_lattice_slot.obstacle_key

reserved_boxes is part of the key, not just the frame/card size:
the slots it excludes differ per caller (the summary card's own
corner is reserved for the recap but not during the animation), so
keying without it would hand back a lattice that still contains
slots this caller had asked to keep clear.

## CardLayout._layout_beside_popups

For waypoints flowing through without a freeze, their popup cards
ride along the frame instead of holding it — small thumbnail cards
with a leader line back to their own pin (see render_popup_box's
non-HUD-corner branch).

A cluster of close-together waypoints can trigger within seconds of
each other, so several cards are often on screen at once. Rather
than forcing them into a fixed column grid (which reads as a rigid
wall of cards, and still overlaps once a column runs out of room),
each card starts at a short leader-line's distance beside its own
pin and, if that spot is already taken (by another card, OR by the
route line itself — see `route_obstacles`), spirals outward —
checking against every previously placed card's actual rectangle,
not just ones in the same column/row — until it lands somewhere on
the frame that's genuinely free. Cards end up scattered near their
own waypoint rather than lined up, and never overlap another
visible card or sit on top of the path they're next to.

The spiral is capped to a fairly tight radius: if a card can't find
room reasonably close to its own pin (a big cluster with many
concurrent cards), it's simply left undrawn for this frame instead
of drifting off into an empty, unrelated corner of the map — it
gets another chance to appear on a later frame once other cards
nearby have expired and freed up space.

Beyond not overlapping, a candidate spot's leader line is also
checked against every other already-placed card's box AND every
other already-placed card's own leader line (via
_leader_crosses_placed) — a busy
cluster of nearby waypoints used to produce tangled, crossing
leader lines even though no two CARDS actually overlapped, which
read as genuinely ambiguous about which card belonged to which
pin. The spiral prefers a spot with no crossing at all, falling
back to the first merely-non-overlapping spot only if nothing
crossing-free turns up within `max_radius` — a transient card
showing with an imperfect line for one busy frame beats it
disappearing entirely because avoidance was too strict. "Crossing"
also covers the candidate leader line passing close to the route
line itself (_leader_crosses_route), not just other cards' boxes/
lines — previously only the card's own BOX was checked against
the route, so a line could still visibly cut across it.

Also used (via _render_recap_frame, with a much larger max_radius
so the spiral effectively covers the whole frame instead of
giving up nearby) for the end-of-video recap, where every card
needs a spot at once rather than just the ones that fit within a
tight radius of their own pin.

## CardLayout._layout_beside_popups.(line 303: `footprint_w, footprint_h = self.graphics.cards.bes`)

Matches render_popup_box's actual drawn card size exactly
(see beside_card_footprint) — a mismatch here is what let
concurrently-visible cards visually overlap despite this
layout step believing they didn't.

## CardLayout._layout_beside_popups.lock_frames

Trigger order, not screen position — so a cluster's cards fill in
the order the traveler actually reaches them.

## CardLayout._layout_beside_popups.existing_box

Already-positioned and still within its lock window — keep
the existing spot instead of recomputing (see
tuning.POPUP_POSITION_LOCK_SECONDS). Still reserved so a card
processed after this one (lower priority order) can't be given
the same spot, and its settled, visible line can't be crossed.

## CardLayout._layout_beside_popups.spot

The card's leader line actually anchors on pin_x/pin_y when
set (render_popup_box's own preference — see its docstring)
— searching for a spot relative to the true x/y instead
would start the search from a different point than where
the line will actually connect, for any waypoint whose pin
got fanned out by pins.declutter.

## CardLayout._layout_beside_popups.spot

The near-pin spiral found nothing within max_radius —
a real dense cluster, where the room beside every pin is
already taken. Rather than let the card sit this frame
out (it would keep sitting out for as long as the cluster
is on screen, so a waypoint the traveler genuinely
reached could go unshown for seconds or never), fall back
to the nearest slot on the frame-wide lattice: disjoint
by construction, so the card is placed with a guaranteed
non-overlapping spot at the cost of a longer leader line.

## CardLayout._layout_beside_popups.(line 362: `CardSpot.clear(popup, beside_box=True)`)

Clear any position from a previous frame — don't let it
keep rendering at a now-stale spot that may itself have
since become occupied by another card.

## CardLayout._place_cards_above_pins

Moves each card to sit straight above its own pin, centred on it,
with its bottom edge just over the pin's head (a pin is drawn upward
from its coordinate, ~2.5 radii tall - see pins.obstacle_points).
A card keeps its current spot when there is no room above the pin
(a pin near the top edge) or when the spot above would overlap a
card already placed here.

## CardLayout._layout_recap_popups

End-of-video recap layout: a pin in the frame's left third
always gets its card placed on the left, a pin in the right third
always on the right — a card never crosses the frame to the
opposite side from its own pin, which is disorienting regardless
of how clean the packing looks otherwise. A pin in the middle
third isn't tied to either side and picks whichever currently has
more free room. Within its required side, a card still starts as
close as possible to its own pin (mirrors _layout_beside_popups's
own near-pin start) and packs like masonry tiles against already-
placed neighbors' edges — tight, with no big empty holes — but
the leader line is free to stretch as long or short as necessary
to stay in bounds; it never wins by crossing sides.

Pins packed within `marker_radius * 3.0` px of 2 or more other
pins (e.g. several attractions on one small island) route their
leader line via the nearest point on a shared padded convex-hull
boundary around the whole cluster (see _padded_boundary) instead
of anchoring straight at the pin — measured to cut total leader-
line crossings on a real dense cluster from 6 to 4, since
straight-line anchoring guarantees a crossing whenever two of the
cluster's cards land on opposite sides of it.

Processed in ANGULAR order around the whole recap cluster's
centroid — not trigger order — so pins that are geographically
next to each other get their cards placed one after another too;
processing them in an unrelated order is what let two nearby
pins' lines end up crossing even though nothing forced them to.

## CardLayout._layout_recap_popups.locked_ids

EVERY settled card (one that already has a beside_box keeps it for
the rest of its display) is reserved up front, before a single free
placement runs — not as its turn comes round in angular order. A
card placed earlier in the ring has to treat a settled one as an
obstacle: reserving in-order let it land on top of a settled card
not yet reached, and the two then stayed stacked.

## CardLayout._RECAP_CARD_GAP

Breathing room between neighbouring cards. Generous on purpose: at a
tight 10px, cards placed near each other read as one solid slab and
the leader lines threading between them had no visible channel to run
through, so an individual line was hard to follow back to its pin.

## CardLayout._RECAP_CARD_OBSTACLE_PAD

Clearance kept between a card and the route line/pins it must not
cover — the map underneath is the whole point of the recap frame.

## CardLayout._clutter_cost

How busy the map is under each candidate slot, 0 (flat: open water, a plain field, a
quiet block of town) to 1 (coastline, roads, place names). The route line and the pins
are already kept clear by `slot_ok`; this is about what the badge would BURY. Measured
on the background itself, so each project's own empty space is found rather than any
corner being assumed free.

Local contrast at 1/8 scale: flat ground reads the same as its neighbours, detail does
not. An integral image makes the per-slot mean a constant-time lookup.

## CardLayout.walk_card_hud

A copy of `popup` as the walk draws it: the full pop up card, at its one spot and size ("stay_box" /
"stay_scale", see _ov_layout_stay_cards) when it has them, with no badge styling. `big`: the Route map's
arriving card, which keeps its own size and spot (and slides to the leg card) until it closes.

## CardLayout.walk_card_hud.(line 585: `video, fps, frame_w, frame_h = self._spot_ctx`)

The walk's spotlight, the course's rule: every card gets a turn, one at a time, and is not drawn until it.
A card reached while another is up waits and takes a shorter turn, so a crowd runs less far behind.
