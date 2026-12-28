# services/vdoprocessing/pydeckrecorder/browser.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/browser.py`, by the name they explain (first line numbers as of the move).

## open_page

Serves `html_dir`, opens `html_path` at `output_size` and lets the map settle. Yields (page, server port);
the browser and the server are closed on the way out, error or not.

## SteppedPage

The browser draws only when it is asked to (`HeadlessExperimental.beginFrame`). An ordinary headless page draws all the time, and a
picture waits for the next drawing twice. Traps:
- No frame may be asked for while the page navigates: the call never returns. Load first, then draw.
- After a camera move the map still answers "loaded" for the view before, until a frame was drawn: `wait_for_map` draws first.
- `device_scale_factor` of the page is ignored in such a picture; `--force-device-scale-factor` is not.
- `screenshotData` is missing when nothing changed since the last picture: the last one is given again.

## open_quick_page

Falls back to `open_page` where the stepped browser cannot start, so a plan or a zoom never depends on it.
