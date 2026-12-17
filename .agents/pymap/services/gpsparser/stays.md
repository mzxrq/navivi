# services/gpsparser/stays.py

Notes moved out of `services/gpsparser/stays.py`, by the name they explain (first line numbers as of the move).

## module

Stays (stays.py)
---------------------------------------------------------------------------
Reads any GPS file GPSBabel understands (GPX, NMEA, FIT, TCX, KML, ...) for
the import dialog, and finds the places the track stayed at: runs of points
that keep within `radius_m` of their centre for at least `min_stay_sec`.
---------------------------------------------------------------------------

## detect_stays

Stays as {lat, lon, start_index, end_index, start_sec, end_sec}. start_sec/end_sec are each
point's time span (a point the GPS sat on spans its whole dwell). Uses the median point so
jitter spikes don't drag the centre; two stays at the same place split by a short wander merge.
