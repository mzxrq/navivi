# services/vdoprocessing/spatial_renderer/spotlight.py

Notes moved out of `services/vdoprocessing/spatial_renderer/spotlight.py`, by the name they explain (first line numbers as of the move).

## module

The spotlight, shared by the course overview and the walk / map overviews: as a stop's card pops up it grows from
its small card to a big one with the name inside its photo (a phone shows the small cards' photos but cannot read a
name at their size), rests in a free spot clear of the banners, notices, pins and route, then settles back.

## phase

0..1 through a spotlight that runs from `start` to `end` seconds (SPOTLIGHT_SECONDS long by default): up over
the ease, held at 1, down over the ease.

## pick_center

Where a `size` card rests: of every spot in the frame that is clear of the `banned` boxes (banners, notices),
one off the pins, then off the route line, then off other cards, and then the nearest to `origin` (its small card's
centre). Pins come first: with the banners up, a wide card can have room off the route only on top of pins.
