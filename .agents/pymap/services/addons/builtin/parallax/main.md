# services/addons/builtin/parallax/main.py

Notes moved out of `services/addons/builtin/parallax/main.py`, by the name they explain (first line numbers as of the move).

## module

The built-in 3D photo move on the CPU. services/vdoprocessing/clips calls its code directly (it is also the fallback of
the GPU effects), never through the add-on registry; this file is what the add-on list shows. `ctx.settings["move"]` is
the camera move, a saved preset name such as "panright" or "walkin"; an unknown one zooms in.
