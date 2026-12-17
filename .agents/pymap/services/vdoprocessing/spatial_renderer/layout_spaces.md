# services/vdoprocessing/spatial_renderer/layout_spaces.py

Notes moved out of `services/vdoprocessing/spatial_renderer/layout_spaces.py`, by the name they explain (first line numbers as of the move).

## _RecapPopupsSpace

The state and spot search behind CardLayout._layout_recap_popups:
the frame, the card size, every box already placed and every placed
card's own leader line.

## _RecapPopupsSpace.CARD_GAP

Wider than the flow-through popups' own gap (14px) — the recap
shows every card at once, so a tight 14px pack read as one solid,
cramped block. Was 34px, brought down to 26: 34px let cards run out
of nearby packed spots sooner, forcing the spiral search to travel
much further out (longest line 929px, only 8 of a dense cluster's
cards fitting); 26px gives longest 646px and 11 shown, at the cost
of more total crossings (7 vs 4) — shorter/more-cards was the priority.

## _RecapPopupsSpace.__init__.self.placed_lines

Every already-placed popup's OWN leader line (pin -> its card's
nearest edge, same anchor formula render_popup_box draws with),
checked alongside `placed` so a candidate can't cut across a line
that isn't touching any box directly.

## _RecapPopupsSpace.side_for.(line 121: `return "left" if (x - self.margin) >= (self.w - se`)

A middle-third pin isn't tied to either side of its own map
position — pick whichever side of the FRAME currently has more
untouched room, so a center cluster spreads into whichever
direction actually has space instead of always defaulting to one.

## _RecapPopupsSpace.vside_for.(line 127: `if y < self.top_zone:`)

Same thirds rule as side_for, on the vertical axis — a pin near
the top or bottom of the frame gets the same above/below lock a
left/right-zone pin gets horizontally.

## _RecapPopupsSpace.quadrant_ok.horiz_ok

Hard rule: a card must sit entirely on its required side of ITS
OWN pin on BOTH axes — never past it horizontally OR vertically.
The leader line's length is unconstrained, only its direction.

## _RecapPopupsSpace.near_spot

The spot round (ox, oy) with the shortest leader line: rings of
candidates (tuning.POPUP_NEAR_DIRECTIONS directions, out to
tuning.POPUP_NEAR_MAX_LEADER_PX), each card placed so the edge
nearest the pin faces it. A card may not overlap another card or
the route, cover its own pin, or cut across another card's line;
one on the far side of its pin from its frame side costs a
little more (tuning.POPUP_NEAR_OFF_SIDE_PX). None when nothing
fits that close.

## _RecapPopupsSpace._start_point

Anchor gap scales with how much genuinely open room this pin's
required side actually has, rather than a flat 50px — a pin well
into a spacious empty region used to anchor its card right up
against itself, leaving the open space unused. Capped so it doesn't
stretch absurdly far on a huge frame.

## _RecapPopupsSpace._masonry_candidates

A uniform grid made every card across the frame snap onto the
same rows/columns (unrelated clusters ended up ruler-straight with
each other), so pack like masonry tiles instead: the pin's own near
spot plus snapping against the edges of cards already placed — a
new card butts up against a real neighbor's organic, pin-derived
position, keeping the pack tight without looking like a table.
Every candidate is filtered by quadrant_ok: packing against a
neighbor on the WRONG side of this pin is exactly the "left pin's
card popped up on the right" bug.

## _RecapPopupsSpace.free_spot.(line 262: `ox, oy = origin if origin is not None else (x, y)`)

`origin` overrides WHERE THE SEARCH STARTS (a cluster's pin uses
its outward-pushed hull anchor, so cards ring the cluster's
outside) — `x, y` (the true pin) still governs side_for /
vside_for / quadrant_ok, so the "never cross to the wrong side of
your OWN pin" guarantee doesn't depend on where the search starts.

## _RecapPopupsSpace.free_spot.near

Nearest first: a card as close round its own pin as it fits (any
side - the side rules are only a preference here), so the leader
line stays short. The searches below, which keep to the pin's
side of the frame, are the fallback for a pin with nothing free
close by.

## _RecapPopupsSpace.free_spot.fallback

Two passes: first only accept a spot whose own leader line
doesn't cut across another card. `fallback` (the closest
merely-non-overlapping spot) is NOT returned yet — giving up on
crossing-avoidance the moment the small masonry set runs dry
would skip the far larger spiral search, which routinely finds a
crossing-free spot the masonry set never considered. Both passes
share one fallback, used only once NEITHER finds a crossing-free spot.

## _RecapPopupsSpace.free_spot.(line 296: `for bx, by in self._spiral_spots(start_x, start_y)`)

Still confined to the required quadrant (violators are skipped,
not deprioritized — the leader grows as long as it needs to
rather than cross to the wrong side), still preferring a
non-crossing spot over the masonry pass's own fallback.

## _RecapPopupsSpace.free_spot.(line 312: `for bx, by in self._spiral_spots(start_x, start_y)`)

A pin so close to the frame's edge that there's no room for a
full card in its required quadrant — showing the card
off-quadrant beats not showing it at all, so this last resort
drops quadrant_ok (no overlap still applies).

## _BesideSpace

What `_layout_beside_popups` searches against: every card and leader line already
placed (threaded across the whole call, so a card still searching this frame cannot
cross one that is settled and visible), the route and the pins' silhouettes.

## _BesideSpace.__init__.self.lead_offset

Leader-line length: how far the card starts from its pin before any avoidance
kicks in — tied to the pin's own drawn size (rather than a flat pixel constant)
so the card starts right at its edge plus a small gap, long enough that a route
line passing close to the pin (very common, it just arrived there) doesn't get
planted on immediately, but no longer than that.

## _BesideSpace.__init__.self.pin_pts

Every pin's drawn silhouette (overview.py sets it), kept apart from the route line
so "straight above the pin" can ignore the line but never cover another pin.

## _BesideSpace.__init__.self.own_head

own_head (2.5*radius + 4 ≈ 54px) is the gap between card bottom and pin centre so
the card clears the pin's drawn head.

## _BesideSpace.crosses_route.(line 400: `ax, ay = _anchor_point(x, y, bx, by, self.card_w, `)

Route-avoidance on top of `crosses` — kept as a separate check (not folded into
`crosses` itself) so the straight-above shortcut can keep ignoring the route: that
short stretch always sits close to the pin's own line anyway.

## _BesideSpace.free_spot

Seed the search directly above the pin (centered on it) rather than beside it — a
card beside the pin routinely sat right on top of the route line leading into/out of
that same pin, since the route passes close by on either side of where it just
arrived. A pin near the top of the frame (where "above" would run off-screen) seeds
below instead.

## _BesideSpace.free_spot.fallback

Two passes: prefer a spot whose leader line crosses nothing, but track the first
merely-non-overlapping spot as a fallback in case nothing crossing-free turns up
before the spiral runs out.

## _BesideSpace.free_spot.(line 444: `if start_y < y and self.above_is_clear(bx, by, x, `)

The photo belongs on top of its pin: straight above wins even when it lies over the
route line, as long as it covers no other card and no OTHER pin (its own pin's head
sits just below it).
