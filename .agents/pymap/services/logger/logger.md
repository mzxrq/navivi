# services/logger/logger.py

Notes moved out of `services/logger/logger.py`, by the name they explain (first line numbers as of the move).

## module

Logging Service (logger.py)
---------------------------------------------------------------------------
This module provides a standardized logging setup for the application, ensuring
that logs are consistently formatted and directed
---------------------------------------------------------------------------

## setup_logger.log_dir

Resolved against THIS file's own location, not the process's CWD —
a relative "services/logger" path here used to write app.log
wherever the process happened to be launched from (the Tauri
sidecar never sets a working directory, and every entry point
relies on relative "src-python/main.py" args, so CWD is whatever
directory Tauri itself started in). That scattered app.log copies
across src-tauri/, the repo root, and even nested cwd's like
services/model/ — none of them the one actually being checked at
src-python/services/logger/app.log, which sat empty/stale while
logging silently landed elsewhere.

## setup_logger.log_path

NAVIVI_LOG_FILE redirects it (the test suite does, so fake test
values never land in the real app.log).

## setup_logger.console_handler

[NOTE] [Core] Console only surfaces ERROR+ (stderr feeds Tauri's error stream/stdout JSON parsing),
while the file handler above keeps the full INFO+ history.
