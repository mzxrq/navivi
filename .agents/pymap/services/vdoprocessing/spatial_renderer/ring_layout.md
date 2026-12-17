# services/vdoprocessing/spatial_renderer/ring_layout.py

Notes moved out of `services/vdoprocessing/spatial_renderer/ring_layout.py`, by the name they explain (first line numbers as of the move).

## RingLayout._layout_ring_cards

The overview's cards, every one the same size: placed freely round their pins with short
leaders (card_spots), or - where no size down to OVERVIEW_CARD_FREE_MIN_SCALE fits that way -
at the nearest free spots (_layout_ring_search). Stamps "beside_box",
"card_scale" and "recap_line_color" and returns the cards placed. Sizing each card on its
own would read as a mistake — one stop's photo bigger than its neighbour's for no reason a
viewer can see.

## RingLayout._free_search

(card scale, [(pin index, x, y)]) of the free layout at the largest size that has one, or None. Every size
is tried from the largest down: a size can fit where a smaller one does not.

## RingLayout._layout_ring_search

(card scale, [(pin index, x, y)]): each card at the nearest free spot around its OWN pin — any
direction — over no route line, no pin, no HUD panel and no card already placed. The size is the largest at
which they ALL fit (from OVERVIEW_CARD_MAX_SCALE down, with no minimum), then smaller while leaders still
pass under a card.

Everything to keep off goes into one occupancy grid (`_RING_CELL_PX` per cell), with
each card stamped into it as it is placed, so a candidate box is one array slice.

## RingLayout._layout_ring_search.order

The most hemmed-in stop picks first: left to last it has nothing but the far side of
the frame, while a stop on its own can take a late spot and still hug its pin.

## RingLayout._layout_ring_search.steps

A card may sit anywhere in the frame (a leader line joins it to its pin): size comes first, then
leaders that pass under no other card (down to OVERVIEW_CARD_CLEAR_LINES_MIN_SHARE of that size).

## RingLayout._ring_find_spot

The nearest (r, x0, y0) around a pin where `free` accepts a cw x ch card. `rules` are handed to
`free` strictest first: a looser one is tried only once nothing anywhere satisfies the one before.

## RingLayout._ring_find_spot.(line 171: `for rule in rules:`)

A card over the route beats no card at all, so each rule is dropped only once
nothing anywhere around the pin fits with it.

## RingLayout._ring_find_spot.reach

Far enough out that the card clears the pin in THIS direction,
so every angle rests against the marker rather than on it.

## RingLayout._ring_find_spot.(line 184: `r += max(0.0, -sa) * self.owner._RING_UP_PX`)

A card above its pin costs _RING_UP_PX more than one below: a crowded harbour then
spreads its cards down the frame instead of piling them up over the route.

## RingLayout._ring_untangle

The same card spots dealt out to the pins again (every card is one size, so any card can take any spot):
fewest leaders passing under another card first, then the shortest leaders. Returns (spots, how many
leader-under-card crossings are left).

## RingLayout._ring_attempt

Every card at this one size, or None if one of them has nowhere to go within `steps` rings.
A card's leader (straight, pin to its nearest point) passes under no other card, and a card covers no
earlier leader, unless nowhere in the frame allows it.
