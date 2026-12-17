# services/addons/builtin/legs/main.py

Notes moved out of `services/addons/builtin/legs/main.py`, by the name they explain (first line numbers as of the move).

## module

The built-in Legs scene: every leg's walking, driving or ferry clip. The pipeline loads it through the add-on registry
(`scenes.builtin_scene("legs")`); the code stays in videopipeline/scenes.py until it is moved here (docs/ADDON_PLAN.md).
