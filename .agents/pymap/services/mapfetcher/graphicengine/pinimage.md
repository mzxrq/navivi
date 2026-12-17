# services/mapfetcher/graphicengine/pinimage.py

Notes moved out of `services/mapfetcher/graphicengine/pinimage.py`, by the name they explain (first line numbers as of the move).

## module

The user's own image as a map pin (settings.routeMarker / waypoint customMarker).

Shared by the 2D renderer (cv2 frames) and the pydeck leg clips (IconLayer data URLs).
A marker value is "" (the built-in teardrop), "/defaults/markers/*.svg" (the editor's
bundled presets: the video keeps its teardrop for those) or a path to the user's file.
Anything missing or unreadable resolves to None, so the caller falls back to the teardrop.

## DECK_CANVAS

The pydeck pins are 384x512 images (pedestrian.py's teardrop); an image pin is
composited onto the same canvas so the layer's size and anchor code stay as they are.

## _prepare

Trim a transparent icon to its content and give it a white halo; crop an
opaque picture to a circle with a white ring (a photo pin).

## _rasterize_svgs

SVG files as BGRA, drawn by one headless Chromium (the renderer already needs it); a failed one is left out.
Runs in its own thread so it works with or without an asyncio loop on the caller.

## load_pin

The sprite for a marker file (cached by path, size and modified time), or None.
`drawn` is an SVG already rasterized (preload_pins).

## deck_icon

A pydeck IconLayer icon for a marker file: the pin on a transparent
384x512 canvas, tip at the bottom centre, as a PNG data URL.

## blit_pin

Alpha-blend the sprite onto a BGR(A) frame with its bottom centre at (cx, cy)
(the spot the pin marks), scaled to fit box_w x box_h; clipped at the frame edges.

## marker_inputs_hash

A short hash of the pin pictures a render would use (path, size, mtime), or None when
there are none, so a project without custom pins keeps the checkpoint it already has.
