# services/vdoprocessing/pydeckrecorder/elevation.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/elevation.py`, by the name they explain (first line numbers as of the move).

## module

Steepness colouring for the route line in the video.

[NOTE] [Heatmap] Mirrors src/utils/elevation.ts on purpose (same smoothing window, slope span, cap and colour
ramp) so the video's gradient matches the editor's. Pure functions, no I/O: the app writes each track point's
elevation into raw_track.gpx (GPSBabel's csv keeps it as `height`), the pipeline hands a leg's heights in and the
renderer asks for one colour per segment.

## MIN_RELIEF_M

GPSBabel rounds to whole metres; a leg that varies less than this has no elevation worth colouring
(the app writes a constant 35 m when it has none).

## profile_card

The leg's elevation profile as an SVG card (title, "1.2 km · +61 m · −29 m", the curve in the heatmap's
colours over a soft fill, and a marker <g id="elev-marker"> drawn at the start), plus a function from the
share of the leg walked (0..1) to the marker's (x, y) in the card. None without usable elevation.
`colors`: CSS colours for "text", "label", "fill".
