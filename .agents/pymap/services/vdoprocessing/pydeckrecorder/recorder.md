# services/vdoprocessing/pydeckrecorder/recorder.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/recorder.py`, by the name they explain (first line numbers as of the move).

## _route_linestring_feature

A single-feature GeoJSON FeatureCollection wrapping `coords_lonlat`
(already [lon, lat] pairs, matching GeoJSON's own axis order) as a
LineString -- the shape pdk.Layer("GeoJsonLayer", ...) expects for its
`data`. `line_color` rides along in "properties" rather than as a
layer-level constant so get_line_color can read it per-feature the way
GeoJsonLayer is designed to be driven.

## _route_gradient_feature

Like `_route_linestring_feature`, but one colour per segment (`segment_colors[i]` colours point i -> i+1):
runs of equal colour become one LineString feature, neighbours sharing their joint vertex so the line stays
unbroken. Fewer segment colours than segments reuse the last one (a trail's partial tail segment).
