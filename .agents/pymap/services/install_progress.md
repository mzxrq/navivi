# services/install_progress.py

Notes moved out of `services/install_progress.py`, by the name they explain (first line numbers as of the move).

## module

Progress lines for the engine installers.

The installers run as one Python call, so the app only sees what they print on stderr. Each step prints
`[progress] <done>/<total>|<label>`; Rust forwards stderr lines as `blueprint-log` events and the install
toast/button read these lines (src/services/installs.ts parses the same format).
