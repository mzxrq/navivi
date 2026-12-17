# services/mapfetcher/street_photos.py

Notes moved out of `services/mapfetcher/street_photos.py`, by the name they explain (first line numbers as of the move).

## _download

Saved as a CARD_ASPECT image: the photo filling the top, the credit in a dark strip under it,
so the card shows all of it (no cover crop cutting the credit off) and nothing covers the photo.

## _photo_turns

The turns worth a photo (and its API calls): one per run of turns less than ZIGZAG_M apart (a zigzag
is one photo), the sharpest of the run, and only a real turn (TURN_DEG, read as 曲がって, not a bend
read as 寄って) that is not at either stop, whose own photo is on screen there.

## turn_photos

[{"lat", "lon", "popup_image"}] for each photo-worthy turn of the leg [[lat, lon], ...] that has coverage.

index.json remembers each turn's answer (a file name, or None for no coverage), so an unchanged
route makes no requests at all; failed requests are not remembered and retry on the next run.

## clear_of

The automatic turn photos that are not within `meters` of a street view the user placed (that corner
already has its photo).

## street_view_landmarks

The project's street view waypoints (job_config `street_views`) as pop-up photo cards, per leg: each goes to the
one leg whose track passes nearest, within tuning.STREET_VIEW_MAX_OFF_ROUTE_M. On a leg they are in the order the
walker passes them; the n-th takes the leg's n-th {view} cue (`cues[leg]`: [(piece, show s, hide s)]) and pops in
and out on the voice, the rest pop in at their spot for the turn-photo time.

## attach_cue_spans

A named span ({view:X}, 5th item X) takes the card whose name is or contains X; the other spans go to the other
cards in walk order. Span: (piece, show, hide[, wait[, name]]). Cards with no span keep their spot.

## view_cue_spans

[(piece, show, hide)] from one narration's measured cue times (view1/viewend1, …; kind "turn": turn1/…), in
order: kept to STREET_VIEW_MIN … MAX seconds, and never running into the next card's show time. A {view wait}
(viewwait1, …) adds a 4th item, True: the walker waits at the card's spot.
