# services/mapfetcher/webtiles.py

Notes moved out of `services/mapfetcher/webtiles.py`, by the name they explain (first line numbers as of the move).

## fetch_mosaic

(RGBA image, (min_x, max_x, min_y, max_y) in mercator metres) of the whole tiles covering the lon/lat box.

`provider` is a dict with a "url" template; its other entries fill the template's fields.
