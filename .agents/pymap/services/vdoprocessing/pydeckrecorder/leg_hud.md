# services/vdoprocessing/pydeckrecorder/leg_hud.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/leg_hud.py`, by the name they explain (first line numbers as of the move).

## _MODE_ICON_SVG

Per-mode distance-card icon: a plain black line-drawing SVG (currentColor
stroke, no fill) instead of a platform emoji -- emoji glyphs are
multicolor bitmaps that ignore CSS `color`, which is what "colored icon"
meant here; a stroked SVG reads as a clean black/white pictogram matching
the rest of the card's plain black-on-white styling regardless of the
host's emoji font.

## line 124: `"walking": (`

Traced from assets/image/icon/walking.svg (potrace output) rather than
hand-drawn like the other modes below -- a solid walking-pictogram
silhouette instead of a thin line icon.

## _JA

Per-mode HUD chrome: the reference video swaps both the banner's leading
icon/suffix and the distance card's icon/time-label depending on how this
leg is being traveled (walking vs. a ferry crossing was the confirmed
case; driving/airplane are extrapolated the same way). "en_route_suffix" is appended to the
non-arriving banner text for modes where the traveler is a passenger
rather than on foot (e.g. "〜へ 乗船中" for a ferry) -- walking has none.

## _BANNER_ICON_SVG

The banner's own leading icon reuses the exact same per-mode SVG as the distance card's icon (above),
just recolored via currentColor instead of its hardcoded dark fill -- not a new vector, the one already
drawn for the card, now also standing in for the emoji/unicode glyph this banner used to show.

## _localized_hud

mode_hud with the time label and en-route suffix in the project's on-video language
(the table above holds the Japanese ones).

## _COMPASS_SVG

120x120 viewBox, dial+pointer centered at (60, 60): the pointer's tip sits 58 units from that
center, so the center needs 58 units of clearance on every side (118 clipped it on rotations
toward the edges - e.g. due west/east ran the tip past x=0/120 on the old 100-wide, off-center
box). The pointer is fixed (it marks "forward") -- the letter in the dial is the current heading,
both as an exact rotation (rotate(deg, 60, 60), clockwise from up) and as the letter/degree text,
updated per frame.

## compass_svg.(line 226: `return _COMPASS_SVG.format(px_size=round(size * 1.`)

Scaled 120/100 along with the viewBox so the dial keeps its old on-screen size - only the
extra clearance around it (previously clipping the pointer) grows.

## _walk_headings

Per-frame compass heading (degrees clockwise from north) of the
path, measured between the points `window_m` behind and ahead along it.
Frames where the walker is standing still keep the heading around them.

## _remaining_minutes

Minutes-left for the HUD card, floored to 1 so a leg that's still
actually in progress never displays "0 分" -- except when the distance
itself has already rounded down to "0 m" on the card, where a floored
"1 分" would contradict the distance sitting right next to it.

## _hud_text

Returns (banner_text, distance_text) for one frame's remaining
distance -- split out from the render loop so the arrival-threshold,
mode-suffix, and unit-formatting logic can be exercised by a plain unit
test without spinning up a browser.
