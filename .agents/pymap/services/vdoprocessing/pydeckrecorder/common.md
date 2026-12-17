# services/vdoprocessing/pydeckrecorder/common.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/common.py`, by the name they explain (first line numbers as of the move).

## module

Shared setup for the pydeckrecorder package: path bootstrap, logger, Mapbox key.

Kept dependency-free (no sibling imports) so every other module in this
package — recorder.py, routedata.py, renderer.py — can import from here
without risking a circular import.

## project_root

[NOTE] [IO] Walk up from this file until we hit the `src-python/` dir
(this file lives 3 levels under it:
src-python/services/vdoprocessing/pydeckrecorder/). A fixed `.parent.parent`
here previously landed one level short, on `src-python/services/` instead
-- which silently broke both the '/assets/' 3D model URLs (recorder.py
serves them from project_root/assets) and the .env lookup below
(MAPBOX_API_KEY never loaded, models 404'd as a result). Walking up by
name instead of a fixed depth survives future re-nesting.

## line 38: `load_dotenv(project_root / ".env")`

Load src-python/.env AND the frontend's repo-root .env (VITE_MAPBOX_TOKEN)
into the process environment. Explicit paths rather than dotenv's
auto-search, since the CWD this runs from (launched by the Tauri sidecar)
isn't guaranteed to be src-python -- same reasoning as
mapfetcher/maptile.py's load_dotenv call. Root .env loaded second so it
doesn't override an explicit src-python/.env value already set
(load_dotenv default: override=False), only fills in what's still missing.

## MAPBOX_API_KEY

The token the desktop app hands over (NAVIVI_MAPBOX_TOKEN) wins, then the old
src-python/.env (MAPBOX_API_KEY) and repo-root .env (VITE_MAPBOX_TOKEN) names;
see services/mapbox_token.py. Callers with a job's settings use
resolve_mapbox_token(settings) first and fall back to this.
