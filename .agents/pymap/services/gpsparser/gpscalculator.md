# services/gpsparser/gpscalculator.py

Notes moved out of `services/gpsparser/gpscalculator.py`, by the name they explain (first line numbers as of the move).

## module

GPS Calculator
-------------------------------------------
This module provides a utility class for calculating distances and bearings between GPS coordinates.
It includes methods for calculating the distance between two points using the Haversine formula and for calculating
bearings between points.
--------------------------------------------

## GPSMath.compute_route_summary.(line 72: `return {`)

[NOTE] [GPS] Distance is summed pairwise over consecutive points (last point's shift(-1) is NaN,
so np.nansum silently drops that trailing leg instead of erroring).
