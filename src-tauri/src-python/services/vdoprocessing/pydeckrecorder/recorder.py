# Notes: .agents/pymap/services/vdoprocessing/pydeckrecorder/recorder.md
"""Route-line GeoJSON features of the leg renderer (pedestrian.py)."""


def _route_linestring_feature(coords_lonlat: list, line_color: list) -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": coords_lonlat},
                "properties": {"line_color": line_color},
            }
        ],
    }


def _route_gradient_feature(coords_lonlat: list, segment_colors: list) -> dict:
    n = len(coords_lonlat)
    if n < 2 or not segment_colors:
        return {"type": "FeatureCollection", "features": []}
    colors = [segment_colors[min(i, len(segment_colors) - 1)] for i in range(n - 1)]
    features = []
    start = 0
    for i in range(1, n):
        if i == n - 1 or colors[i] != colors[start]:
            features.append({
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": coords_lonlat[start:i + 1]},
                "properties": {"line_color": colors[start]},
            })
            start = i
    return {"type": "FeatureCollection", "features": features}
