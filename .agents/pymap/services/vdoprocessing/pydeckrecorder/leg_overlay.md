# services/vdoprocessing/pydeckrecorder/leg_overlay.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/leg_overlay.py`, by the name they explain (first line numbers as of the move).

## banner_of.items

[NOTE] [HUD] One banner: numbered places and the stop-bys between them, in walk order
(a stop-by is [name, index of the chain place it comes before, lat, lon]). Items are
(text, badge, is_stopby). The banner shows one stretch at a time: from the last stop-by passed
(else the start) to the next one (else the end), switched in `_draw_walker_frame`.
