# services/vdoprocessing/overview_style.py

Notes moved out of `services/vdoprocessing/overview_style.py`, by the name they explain (first line numbers as of the move).

## module

What an overview style is, and the registry the renderer picks one from.

This is an internal interface, not part of services/addon_sdk: a style renders with the app's own objects
(WalkOverview, _OverviewJob, the storyboard), and the SDK may import nothing from the app. The three built-in styles are
thin wrappers that call the renderers that were always there; a style's look and timing stay data in its storyboard
(addons/builtin/<id>/storyboard.json). Third-party styles are not loaded (no security design yet), so the registry holds built-ins only.

`style_for(config)` keeps the old rule: a storyboard with `traced_route` is rendered by the course renderer, any other by
the walk one (map is the walk renderer with its storyboard's leg cards), so a "storyboard" add-on that overrides a
built-in id still renders the way its own file says.
