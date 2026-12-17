# services/config/job_config.py

Notes moved out of `services/config/job_config.py`, by the name they explain (first line numbers as of the move).

## module

Job Configuration Manager (job_config.py)
----------------------------------------------------------------------------
This module provides a singleton class for managing job configuration JSON files.
It loads and reads configurations; the app is the one that writes job_config.json.
The JobConfigManager is designed to be used across different services, ensuring consistent
access to configuration data.
----------------------------------------------------------------------------

## JobConfigManager

An OOP singleton class to load and read job configuration JSON files (the app writes them).

## JobConfigManager.__init__.(line 59: `if getattr(self, "_initialized", False) and not co`)

[NOTE] [Config] Because __new__ always returns the same singleton instance, __init__ runs on
every JobConfigManager(...) call too — this guard skips re-initializing (and re-loading) an
already-initialized instance unless a new config_path is explicitly passed in.

## JobConfigManager.load

Load the JSON configuration file into memory.

## JobConfigManager._PATH_KEYS_TOP

Keys whose values are file paths, resolved on load so everything
downstream can keep treating them as plain absolute paths.

## JobConfigManager._resolve_relative_paths

Rewrites every relative path in the loaded config to an absolute
one, anchored at the folder holding job_config.json itself.

The app writes absolute paths, but the config is also a file people
hand-edit, copy between machines and move with the project folder —
and absolute paths from someone else's Documents folder are worse
than useless there, while a relative "raw_track.gpx" or
"assets/image/x.jpg" beside the config travels with it. Before
this, a relative value was resolved against the process working
directory, so `py main.py <config>` looked for the track next to
main.py and failed.

In memory only: the file on disk is untouched, so a project that
deliberately keeps relative paths stays that way. An absolute
value is left exactly as it is, so nothing changes for a config
the app wrote.

## JobConfigManager._resolve_relative_paths.directory_path

directory_path anchors the project's own output (video/, cache/,
gpsdata/ ...). Missing entirely — as in a hand-written config —
means "the folder this config lives in", which is the only
sensible reading and beats every downstream default of the
working directory.

## JobConfigManager.get

Get a top-level configuration property.

## JobConfigManager.get_settings

Retrieve project settings (fps, duration, etc.).

## JobConfigManager.to_dict

Convert the JobConfigManager instance to a dictionary representation.
