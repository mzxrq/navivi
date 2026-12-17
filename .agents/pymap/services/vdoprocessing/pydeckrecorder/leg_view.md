# services/vdoprocessing/pydeckrecorder/leg_view.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/leg_view.py`, by the name they explain (first line numbers as of the move).

## _glide_view

The (lon, lat, zoom) a share `t` of the way from view `start` to view `end`. The centre moves in step with
the map's scale, so a point seen in both stays on screen all the way: moved evenly, it left the frame while the
camera was still zoomed in.

## _prior_trail_opacity

How visible the leg before's line is on glide frame `frame` (0-based) of `frames`: whole while the camera
sets off, then fading out over the glide's last LEG_PRIOR_TRAIL_FADE_SHARE, gone on its last frame.

## _pill_opacity

How visible `pill` may be beside `other` (each a _label_pill_layer data entry) under camera `view`
(lon, lat, zoom, pitch): gone where their boxes touch, whole from 4 px apart (placed pills keep 6).

## _opening_marker_px

Where the opening photo card's leader points: the start pin under the leg before's last camera, or None (the
frame's centre) for a leg that opens centred on its start.

## _intro_frames

The opening's pull-in, in frames. It opens on a true top-down shot (pitch 0, north-up, zoomed out, centred on
the walker's start marker) and eases into the locked whole-leg framing before the walker starts moving; the
camera then STAYS there for the whole walk. A leg that carries on from the one before glides instead.

## _topdown_zoom

The establishing shot's zoom, floored well above a country/region scale: locked_zoom is a per-leg
fit-to-path zoom (often much lower than the old fixed follow_zoom=19 the delta was tuned against), so
subtracting the full delta unclamped could push a short leg's shot out to a whole-Japan view.
