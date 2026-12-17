# services/gpsparser/gpsparser.py

Notes moved out of `services/gpsparser/gpsparser.py`, by the name they explain (first line numbers as of the move).

## module

GPS Parser (gpsparser.py)
---------------------------------------------------------------------------
Cleans GPS data, detects stops/landmarks, and exports to JSON.
Unified class handling GPSBabel conversion, data cleaning, and math analysis.
---------------------------------------------------------------------------

## GPSParser._config_anchors

Directories a RELATIVE path in job_config.json is resolved
against, most authoritative first: the folder holding
job_config.json itself, then the project's own recorded
directory_path, then the process working directory.

The config file's own folder leads because it's the one anchor
that is always correct and always available — a project folder
that was renamed or moved still resolves, whereas directory_path
is a value written at save time that can be stale (and the CWD is
wherever the command happened to be run from, which for
`py main.py <config>` is not the project at all).

## GPSParser.resolve_config_path

Resolves a path read out of job_config.json, accepting either an
absolute path or one relative to the project (see _config_anchors).

job_config.json is written with absolute paths, but it is also a
file people hand-edit and move between machines, where absolute
paths from another user's Documents folder are worse than useless
— a relative "raw_track.gpx" beside the config is the portable
spelling and now works. A relative value used to be resolved
against the process CWD, which is why running the renderer from
src-python looked for the track in src-python.

Returns the first candidate that exists; with none existing,
returns the first candidate anyway so the caller's error names the
path it actually expected rather than the bare relative string.

## GPSParser._gps_output_directory

Where the converted track goes (the project's gpsdata folder).

Same relative-or-absolute treatment as the input file: a project
that records a relative (or no) directory_path writes its
gpsdata/ beside its own job_config.json, not into whatever
directory the command was launched from.

## GPSParser._read_points.dataframe.columns

[NOTE] [GPS] GPSBabel output column names vary by source device/format, so aliases are normalized here.
Normalize columns and map coordinate aliases

## GPSParser._synthetic_timestamps

[HACK] [GPS] Timestamps & Time-by-Distance Fallbacks: when a GPS log has no usable timestamps,
a synthetic timeline is derived from point-to-point distance and a fixed walking speed.

## GPSParser._repair_time_deltas

[HACK] [GPS] Some devices log duplicate/out-of-order timestamps producing zero or negative deltas;
those gaps are patched using an average speed derived from the rest of the valid samples.

## GPSParser._fill_timestamps.route_df

Stable: the CSV's whole-second times tie for nearby points, and an
unstable sort reordered them differently for each sub-second start time.

## GPSParser._collapse_stops

The route with consecutive points at one spot collapsed into one, long stops marked as landmarks.

[NOTE] [GPS] Detect Stops and Landmarks: coordinates are rounded to a fixed precision so that
consecutive points at effectively the same spot collapse into one "stop block" for duration checks.
