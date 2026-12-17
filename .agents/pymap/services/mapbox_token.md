# services/mapbox_token.py

Notes moved out of `services/mapbox_token.py`, by the name they explain (first line numbers as of the move).

## module

Where the Mapbox access token comes from.

The token is an app-wide setting: the desktop app hands it to every Python process as `NAVIVI_MAPBOX_TOKEN`, so it is
never part of a project file. The older sources stay as fallbacks so a CLI run and projects saved by earlier versions
(which still carry `settings.mapbox_api_key`) keep working.

Kept dependency-free so any module can import it. It does not load `.env` files; the modules that already do
(`maptile.py`, `pydeckrecorder/common.py`) have filled `os.environ` by the time a token is asked for.
