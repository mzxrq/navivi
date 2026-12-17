# services/mapfetcher/graphicengine/sprites.py

Notes moved out of `services/mapfetcher/graphicengine/sprites.py`, by the name they explain (first line numbers as of the move).

## _LABEL_CHIP_GAP

Horizontal gap between a marker's own radius and its landmark label
chip — how far the chip's near edge sits from the pin's anchor point.

## _FERRY_SHAPES

The flat ferry pictogram, in the same normalized 0..1 coordinates as icons.py's _draw_ship_icon: a slanted
bow pennant, a two-tier funnel, the deckhouse block and the wider hull trapezoid below it.

## Sprites.prebake_landmark_sprite

Builds just the label chip for a waypoint — draw_marker()
already draws the actual numbered pin at this same anchor point, so
this no longer duplicates it with its own circle. Drawn as a small
rounded, soft-shadowed card (matching the popup cards' look)
instead of a plain hard-edged rectangle. Supports side="right" (chip
to the right of the pin anchor) or side="left" (chip to the left).

## Sprites.prebake_landmark_sprite.font

Bold, not regular — at this small a size on a busy map tile,
Noto Sans's regular weight reads as too thin/hard to make out.

## Sprites.draw_walking_human.sprite

No sprite images loaded via load_walking_sprites() — draw a small
two-pose vector walker (legs alternate) instead of falling back to
a plain marker.

## Sprites._get_walking_sprite

Builds (and caches per walk-cycle phase) a simple stick-figure
walker with alternating leg spread, upright regardless of heading.

## Sprites._get_vehicle_sprite

Builds (and caches) a simple top-down vehicle silhouette pointing
east (angle=0), for draw_transport_icon to rotate to heading. Not
used for "ferry" — see _get_ferry_flat_sprite.

## Sprites._get_vehicle_sprite.(line 231: `cv2.rectangle(`)

Windshield accent so the car silhouette doesn't read as just
a generic rounded rectangle.

## Sprites._get_ferry_flat_sprite

A flat, side-view ferry silhouette that never rotates to heading
— unlike every other vehicle mode. A top-down heading-rotated hull
silhouette (this sprite's old approach) only had a thin sliver of a
profile to work with at actual on-map icon sizes, so it read as a
generic directional arrow rather than a recognizable ship no matter
how much its proportions were tuned. A flat profile pictogram,
shown at a fixed orientation regardless of the ferry's true
heading, stays legible at any size — the same convention transit
maps use for a boat icon on a ferry line.

Traced (not hand-tuned by eye) from a specific reference ferry
glyph the user supplied — same shape and same normalized 0..1
coordinates as icons.py's _draw_ship_icon, just rasterized here via
cv2 instead of PIL: a solid deckhouse block (slanted bow pennant,
four square windows, a stacked two-tier funnel) floating above a
separate, wider hull trapezoid, with a visible gap between the two
pieces.

A themed overview sets `ferry_art` (BGRA), shown instead at the same width.

## Sprites._rotate_sprite.m

atan2(dy, dx) on a y-down image is clockwise-positive; cv2's
rotation angle is counter-clockwise-positive, hence the negation.

## Sprites.transport_icon_sprite

The traveler marker as a small BGRA sprite `target_h` px tall — the same walker,
ferry or vehicle the map shows, shrunk to ride the progress rail. draw_transport_icon
paints straight onto a BGR frame, so it is drawn twice (over black and over white)
and the difference gives the alpha, the way the course overlay recovers its own.

## Sprites.draw_transport_icon

Draws the traveler marker for the current leg's travel mode: an
animated stick-figure walker for walking, a heading-rotated vehicle
silhouette for airplane/car(driving) legs, and a flat (never
rotated) side-view ship pictogram for ferry legs — see
_get_ferry_flat_sprite for why ferry doesn't rotate like the
others. Any other unrecognized mode falls back to a mode-colored
marker with a heading arrow.
