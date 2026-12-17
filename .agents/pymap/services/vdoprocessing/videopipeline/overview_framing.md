# services/vdoprocessing/videopipeline/overview_framing.py

Notes moved out of `services/vdoprocessing/videopipeline/overview_framing.py`, by the name they explain (first line numbers as of the move).

## module

The overview map's framing: padding by route size, the bands kept clear for captions, the bounding box,
map images dropped when the map language changes, and the course overview's extra config.

## _crowd_padding

Widens `padding` for a route with many stops: each one wants a card
or a pill badge in clear space, and the span alone doesn't know how many
there are (see tuning.OVERVIEW_PADDING_CROWD_STOPS).

## _adaptive_overview_padding

Picks the overview map's padding_factor from the route's own
bounding-box diagonal distance (km) — see tuning.OVERVIEW_PADDING_BY_SPAN_KM —
then widens it for the number of stops that need room on screen.
Falls back to the old flat 10% if the span can't be computed (e.g. a
single-point route).

## _reserve_overview_bands

Grows `bbox` to the frame's aspect (Web Mercator) so the route fits between
a top band of `top_px` and a bottom band of `bottom_px`, centered in that gap.

## _widen

`bbox` scaled by `factor` about its centre in Web Mercator, so the old box is the middle of the new
frame (the course video's opening zoom crops back to it).

## purge_map_images_on_language_change

Deletes the project's map pictures (overview and each leg's tile) when the map
language they were made for is not the current one; they are fetched again right
after. The language is remembered in a small file beside them. True when purged.

## overview_bounding_box

The overview map's box: the route padded by its span; in the "course"
style also clear of the headline above, and both styles clear of the subtitles below.

## _course_config

The overview type, plus what the "course" overview needs from the route:
the stats card's numbers (the same the script speaks).
