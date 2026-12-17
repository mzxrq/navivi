# services/vdoprocessing/pydeckrecorder/routedata.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/routedata.py`, by the name they explain (first line numbers as of the move).

## arrival_time_fraction

When (as a fraction of a walk lasting `seconds`) the walker reaches
`frac` of its distance, if it walks at full speed and then slows down
evenly to `end_speed` of it over the last `slow_seconds` (at most half the
walk). It still arrives at 1.0: only the pace inside the walk changes.

## interpolate_route_data

`segment_plan`: [(last raw point index of a segment, seconds it takes)]
in route order, covering the whole leg. Each segment then takes exactly its
own time (constant speed inside it), so a leg cut at stop-bys can give every
piece its own length. None: one constant speed over the whole leg.
`arrival_slow_seconds`: the walker slows down over this long before each
stop (see arrival_time_fraction); 0 keeps a constant speed.

## interpolate_route_data.(line 49: `if segment_plan and total_leg_km > 0:`)

[NOTE] [Animation] Each raw route point gets a timestamp proportional
to its cumulative distance along the leg (not evenly spaced in time),
so a constant-speed vehicle really does move at constant speed once
resampled below -- dense stretches of raw points don't slow the
animation down relative to sparse ones.

## interpolate_route_data.df_raw

[NOTE] [Animation] interp1d requires strictly distinct x-values;
duplicate lon/lat points (stationary GPS samples, or two points close
enough to round to the same time_sec) would otherwise raise.

## interpolate_route_data.interp_lon

Resample onto a fixed number of evenly-spaced-in-TIME frames --
this is what actually turns the raw route polyline into per-frame
positions for the animation loop.

## patch_pydeck_html.content

[HACK] [Map] pydeck's generated HTML keeps its Deck instance in a
local const/let, unreachable from outside the inline script -- string
patching the generated variable declaration is the only hook available
to expose it as window.deckgl, which renderer.py's page.evaluate calls
depend on for every frame. Three alternate patterns are covered since
pydeck's own template has changed which one it emits across versions.

## patch_pydeck_html.content

pydeck's bundled createDeck() JS doesn't expose an attributionControl
option to turn off from here, so the "© Mapbox © OpenStreetMap Improve
this map" strip it always adds is hidden via CSS instead -- it has no
place in a rendered video frame.
