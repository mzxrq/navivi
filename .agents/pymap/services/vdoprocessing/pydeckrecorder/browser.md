# services/vdoprocessing/pydeckrecorder/browser.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/browser.py`, by the name they explain (first line numbers as of the move).

## open_page

Serves `html_dir`, opens `html_path` at `output_size` and lets the map settle. Yields (page, server port);
the browser and the server are closed on the way out, error or not.
