# services/addons/builtin/still/main.py

Notes moved out of `services/addons/builtin/still/main.py`, by the name they explain (first line numbers as of the move).

## module

The built-in still photo (the preset "none"). services/vdoprocessing/clips calls its code directly, never through the
add-on registry, so no user folder can take it over; this file is what the add-on list shows.
