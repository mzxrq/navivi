# services/vdoprocessing/pydeckrecorder/pin_icons.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/pin_icons.py`, by the name they explain (first line numbers as of the move).

## module

Pin, landmark and place-name label icons for the pydeck route pages (overview pins, leg start/destination
pins, stop-by dots), as deck.gl layers or SVG data URLs.

## _landmark_layers

landmarks: [{"lat", "lon", ("label")}, ...] -- small unnumbered brown
dots with a plain label beside them, matching the reference video's
landmark markers (e.g. a named junction/torii passed along the way):
visually distinct from, and smaller than, the numbered orange pins
real stops get. Used both for job_config.json stop-by waypoints
(overview) and a leg's merged-in mid_markers (residential).

## _landmark_layers.(line 66: `layers.extend(`)

Same stadium pill every other place label uses (see
_label_pill_svg_url) rather than a TextLayer's own square background,
so a landmark's name reads as the same kind of thing as a waypoint's.

## line 89: `_TEARDROP_PIN_W, _TEARDROP_PIN_H = 384, 512`

A teardrop map-pin (tip pointing straight down at its anchor point),
colored to match the overview's own numbered waypoint pins (fill
[230, 80, 20], white ring) rather than
its own separate palette -- same flat orange fill, white outline, plus a
soft drop shadow for the raised, "sitting on the map" look a flat
scatterplot dot doesn't have. The inner circle is cut out via
fill-rule="evenodd" (a true hole, not a solid white disc), so the map
shows through it exactly like a standard pin icon's punched-out center.

## _PIN_HOLE_R

Matches draw_marker's own hole_radius = radius * 0.65, against the
192-unit head radius this path is drawn at.

## _bgr_to_hex

tuning.py's pin colors are OpenCV BGR triples (what the overview's
own cv2 drawing takes); SVG needs RGB hex.

## _teardrop_pin_svg_url

One pin icon as an SVG data URL: `fill_hex` teardrop body, white
outline, a SOLID white center disc with `glyph` ("S"/"E"/a visit-order
number) in near-black inside it, plus a drop shadow.

Built per pin rather than as one shared constant because the overview's
pins differ in BOTH color and glyph from stop to stop. The center disc
is deliberately filled (the pin used to punch a real hole through to the
map via fill-rule="evenodd") -- draw_marker fills it so the glyph reads
against the pin's own color instead of against whatever map tile happens
to sit underneath.

## _START_PIN_URL

This leg's departure ("S") and arrival ("E") pins, in the overview's own
start-green / end-red so both videos' pins read as the same system. Used
when the caller doesn't pass the overview's own pin for either end (see
_leg_pin_url).

## _leg_pin_url

The pin icon for one end of a leg: the overview's own glyph and color
for that waypoint ({"glyph": "S"/"3"/"E", "color": BGR}), so a leg reads
as "pin 1 -> pin 2" of the overview; `fallback` when not given.

## NAME_PX

Screen height of every name pill, ends and stop-bys alike. The camera room (`_pin_boxes`, `_NAME_BELOW_PX`) and `_pill_opacity` follow `NAME_PX`; bump
`LEG_RENDER_VERSION` when it changes.

## _LABEL_FONT_SIZE

Place-name label pill geometry, in SVG units (the icon is rendered at
whatever pixel height its layer's get_size asks for, so these only set the
label's own proportions).

## _label_pill_svg_url

A place name on the accent-colored tag -- a rounded rect, less round than the old full-stadium pill --
as an SVG data URL.

Rendered as an ICON rather than a TextLayer `background` because that
background is strictly rectangular -- deck.gl has no corner radius for
it -- and as an icon rather than a DOM overlay because an icon is a real
map layer: it tracks the camera through the intro/outro zooms on its
own, where a DOM overlay would have to be re-projected by hand every
frame.

Its width is ESTIMATED from the text (CJK glyphs are full-width, Latin
roughly half) since the pill has to be sized before the browser ever
measures the string -- a few units of slack in the padding covers the
estimate being a little off either way. Returns (data url, width) --
the caller needs that width for the icon's own descriptor.

## _label_pill_svg_url._glyph_w.(line 190: `return 1.0 if ord(ch) > 0x2E7F else 0.55`)

CJK/kana/full-width punctuation occupy a full em; almost
everything else in a place name (ASCII, spaces) about half.

## LabelSpace

The pills already placed on one frame, in pixels from a fixed point, so the next pill can keep off them.
Shared by every `_label_pill_layer` call of the same render; each only knows the route, not the other pills.

## label_offset

Pixel offset (x right, y down) of a w x h pill's centre from its point: below, above, right or left of it,
whichever covers the least of `path` [(lat, lon)] (ties keep that order). With a `space`, a spot already
holding a pill is skipped and the pill is stacked a row further out instead; the spot taken is recorded.

## label_offset.rows

Row 0 is the four spots touching the point; each further row stacks one pill-height up or down,
for a name that would otherwise sit on one already placed.

## label_offset.nudge

A small nudge off each row-0 spot, same row (it still reads as sitting right against the point) --
tried before stacking a whole row further out, which read as the pill floating away from its pin
for a line it only barely clipped.

## label_offset.taken

A free spot always beats a crowded one; then the nearest row, and only then the least of the route covered,
so a lone pill still lands exactly where it used to.

## _label_pill_layer

One IconLayer of place-name pills. `entries`: [{"lat", "lon",
"text"}, ...]. Without `avoid` each pill hangs just BELOW its own point
rather than covering the pin standing above it. `pixel_offset_y`: the
gap (pixels) between the point and the pill's top edge -- 0 is fine for a teardrop pin, whose own tip already sits
exactly at the point, but a small round marker (e.g. a landmark dot,
which is CENTERED on the point) needs a positive offset or the pill's
top edge cuts straight through the dot instead of sitting below it.
`avoid`: the route [(lat, lon)]; each pill then goes below, above
(`clear_above` px over the point, past the pin) or beside it
(`clear_side` px), wherever it hides the least of the route line.
