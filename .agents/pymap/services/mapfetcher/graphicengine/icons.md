# services/mapfetcher/graphicengine/icons.py

Notes moved out of `services/mapfetcher/graphicengine/icons.py`, by the name they explain (first line numbers as of the move).

## _ICON_DIR

The walking/ferry/car pictograms' own source files (the user's assets,
not hand-drawn like the other mode icons below) — see _load_svg_icon_polygons.

## _SvgPathParser._move.self.cmd

A bare coordinate pair right after M/m (no new command
letter) is an implicit LINETO, per the SVG path grammar.

## _parse_svg_path_polygons

A `<path d="...">` string (M/L/H/V/C/Z, absolute or relative, with the
implicit-lineto-after-moveto repeat SVG's grammar allows — everything
potrace itself emits) flattened into closed polygons: each cubic Bezier
is sampled into straight segments, since PIL's ImageDraw can't stroke or
fill a curve directly.

## _normalized_polygons.off_x

Centered within the longer axis's own span, so the shorter axis sits
in the middle of the square it's about to be scaled into instead of
hugging one edge.

## _load_svg_icon_polygons

One SVG file's own <path> outlines, in normalized 0..1 coordinates
(its own aspect ratio kept, longest side spanning 0..1, centered on the
shorter one) so a _draw_*_icon method can scale/center them into any
(cx, cy, size) box the same way _draw_ship_icon's hand-traced polygons
do. Handles both a potrace-style file (a <g transform="translate(...)
scale(...)"> wrapping several bare M/l/c/z paths — walking.svg) and a
plain single-path file with no group transform at all (ferry.svg).
Parsed once per file (an SVG icon never changes at runtime) rather than
on every frame's icon draw, keyed by path so different icons don't
collide in the cache.

`filled_only` skips <path>s with no fill of their own (e.g. the
invisible 24x24 frame SVG Repo files wrap their icons in).

## _load_svg_icon_polygons.(line 202: `polygons.append([(x * sx + tx, y * sy + ty) for x,`)

The group's own transform (potrace's usual "translate(0,H)
scale(0.1,-0.1)": shrink 10x and flip the y axis it traced
bottom-up in) is applied to the raw path coordinates before
anything downstream ever sees them — same order SVG itself
composes transform="translate(...) scale(...)" in (scale
first, then translate). A file with no <g transform> at all
(ferry.svg) leaves tx=ty=0, sx=sy=1 - a no-op.

## _signed_area

The polygon's own signed area (shoelace formula): its sign is the
winding direction. A multi-subpath SVG fill (nonzero rule) draws a hole
as a subpath wound the OPPOSITE way from the shape it cuts into — e.g.
ferry.svg's three porthole circles are wound backwards from its hull —
so comparing signs (not sizes: a walking figure's separate head and body
are both solid despite being very different sizes) tells a real hole
apart from just another solid piece of the same icon.

## ModeIcons._draw_svg_icon

Fills polygons (normalized 0..1, from _load_svg_icon_polygons)
scaled/centered into a size x size box at (cx, cy). A polygon wound
the opposite way from the icon's main shape (see _signed_area) is a
hole (e.g. ferry.svg's portholes) — filled white instead of `color`,
the same trick _draw_ship_icon_fallback's windows already use,
rather than actually punched transparent (these icons only ever sit
on the light card backgrounds this file draws them onto). Returns
False (drawing nothing) when there were no polygons to draw, so a
caller can fall back to its own hand-drawn shape.

## ModeIcons._draw_svg_icon.(line 255: `for poly in polygons:`)

Every filled (main-sign) polygon first, then the holes on top —
not the file's own subpath order, which can (and does, in
ferry.svg) put a hole BEFORE the shape it's meant to cut into,
where a same-order draw would immediately paint over it.

## ModeIcons._draw_walking_icon

The user's own walking pictogram (assets/image/icon/walking.svg —
the same file pydeckrecorder.pedestrian embeds as CSS/HTML for the
residential HUD), traced into filled polygons here so the OpenCV/PIL
summary-card path draws the identical silhouette instead of the
older hand-tuned stick figure below.

## ModeIcons._draw_walking_stick_figure

The original hand-drawn stick figure — kept as a fallback for
_draw_walking_icon if walking.svg is ever missing/unreadable.

## ModeIcons._draw_walking_stick_figure.(line 305: `draw.line(`)

Trailing arm, swung back opposite the forward leg — without it
the silhouette read as a scarecrow standing still rather than a
mid-stride walking figure at these small icon sizes.

## ModeIcons._draw_total_icon

The 合計 (total) icon: route.svg's start/end dots joined by a
route band, all filled solid. Falls back to the ruler if the file
is missing.

## ModeIcons._draw_ruler_icon.tick_half

Tick length/thickness scale with the icon itself — a fixed pixel
offset (as before) shrank to near-invisible hairlines once the
base bar got long enough to need scale to stay legible.

## ModeIcons._draw_ruler_icon.(line 343: `dx, dy = p2[0] - p1[0], p2[1] - p1[1]`)

Perpendicular to the bar (dx, dy) -> (-dy, dx), normalized — each
tick used to be drawn PARALLEL to the bar itself (same (dx, dy)
direction as the offset), which at this width/length just laid a
short stripe next to the main line instead of a crossing hash
mark, reading as a jagged zigzag rather than a ruler.

## ModeIcons._draw_ship_icon

The user's own ferry pictogram (assets/image/icon/ferry.svg),
traced into filled polygons the same way _draw_walking_icon uses
walking.svg. Falls back to the hand-traced glyph below if the file
is ever missing/unreadable.

## ModeIcons._draw_ship_icon_fallback.(line 380: `left, top = cx - size / 2, cy - size / 2`)

Traced (not hand-tuned by eye like the other icons in this file)
from a specific reference ferry glyph the user supplied: a solid
deckhouse block — slanted bow pennant, four square windows, a
stacked (not side-by-side) two-tier funnel — floating above a
separate, wider hull trapezoid, with a visible gap between the
two pieces. Coordinates are normalized 0..1 over the glyph's own
square canvas, scaled by `size` here, so they reproduce its exact
proportions rather than approximating them.

## ModeIcons._draw_car_icon

The user's own car pictogram (assets/image/icon/car.svg), traced
the same way _draw_walking_icon/_draw_ship_icon use theirs. Falls
back to the hand-drawn shape below if the file is ever missing/
unreadable.
