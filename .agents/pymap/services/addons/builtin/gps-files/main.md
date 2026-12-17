# services/addons/builtin/gps-files/main.py

Notes moved out of `services/addons/builtin/gps-files/main.py`, by the name they explain (first line numbers as of the move).

## module

The built-in GPS file reader (GPX, KML, NMEA, FIT, TCX through GPSBabel). The app calls services/gpsparser directly,
never through the add-on registry; this file is what the add-on list shows.
