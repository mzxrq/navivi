"""The built-in GPS file reader (GPX, KML, NMEA, FIT, TCX through GPSBabel). The app calls services/gpsparser directly,
never through the add-on registry; this file is what the add-on list shows."""

from pathlib import Path

from services.addon_sdk import Track
from services.gpsparser.gpsparser import GPSParser
from services.gpsparser.stays import read_file


class GpsImporter:
    extensions = tuple(GPSParser.EXTENSION_TO_FORMAT)

    def read(self, path: Path, ctx) -> Track:
        gpsbabel = ctx.tool("gpsbabel")
        if gpsbabel is None:
            raise FileNotFoundError("GPSBabel is not installed")
        route, waypoints, has_time = read_file(str(path), gpsbabel)
        height = next((route[c] for c in ("height", "altitude") if c in route.columns), [None] * len(route))
        times = [t.isoformat() for t in route["timestamp"]] if has_time else [None] * len(route)
        points = [(float(la), float(lo), None if e is None or e != e else float(e), t)  # e != e: NaN
                  for la, lo, e, t in zip(route["latitude"], route["longitude"], height, times)]
        return Track(points, waypoints)
