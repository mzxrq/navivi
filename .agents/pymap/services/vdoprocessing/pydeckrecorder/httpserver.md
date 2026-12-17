# services/vdoprocessing/pydeckrecorder/httpserver.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/httpserver.py`, by the name they explain (first line numbers as of the move).

## start_local_server

Starts a background web server to serve local 3D assets safely to
Playwright.

`directory` (usually the render's own project/config folder) is served
at '/'. `assets_dir` (the app's bundled assets, usually a
different tree than `directory` — e.g. the project lives under the
user's Documents while the app's assets live under its own install/
source dir) is served at '/assets/'. Python's http.server refuses to
walk '..' out of its document root, so without this split a caller
can't reach both trees through relative paths from a single root.

## start_local_server.Handler.translate_path.(line 39: `if assets_root and (path == "/assets" or path.star`)

[HACK] [IO] Overrides SimpleHTTPRequestHandler's own path
resolution rather than symlinking: '/assets/*' is rerouted to
assets_root while everything else still resolves under
`directory`, letting one server expose two unrelated
directory trees without either being nested inside the other.
