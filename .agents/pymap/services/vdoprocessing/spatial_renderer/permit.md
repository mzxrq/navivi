# services/vdoprocessing/spatial_renderer/permit.py

Notes moved out of `services/vdoprocessing/spatial_renderer/permit.py`, by the name they explain (first line numbers as of the move).

## module

The course overview's permit warning ({permit}, a stop's `permitNote`): the map dims around the places that need
one and a banner beside them says what to get.

## banner_sprite

The warning banner (BGRA), drawn like the stop-by notices: an amber titled ribbon over a card with a double
amber frame, a warning sign and the note. `s` is the frame height / 1080.

## banner_spot

The spot for a `size` banner nearest `pin`, `edge` px or more inside the frame, that covers the least of
`taken` (none, where there is room) and, among those, the least of the route.
