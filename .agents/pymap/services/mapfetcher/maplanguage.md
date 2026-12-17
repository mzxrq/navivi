# services/mapfetcher/maplanguage.py

Notes moved out of `services/mapfetcher/maplanguage.py`, by the name they explain (first line numbers as of the move).

## resolve_map_style

The Mapbox style a render step draws on. `default_id` ("mapbox/outdoors-v12") is what that step used
before the setting existed, so a project without `mapbox_style_id` renders as it always did.
Raster tiles (`raster=True`) return "owner/id" and honor a per-language Studio style; the GL steps
return "mapbox://styles/owner/id" and use the base id only (the page's own script relabels them).

## map_style_inputs

What decides the map look, for the render checkpoint. Empty when the project sets nothing, so a project
from before these settings existed hashes as it did.
