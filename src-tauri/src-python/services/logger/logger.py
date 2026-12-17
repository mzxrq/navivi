# Notes: .agents/pymap/services/logger/logger.md

import sys
import logging
import os
from pathlib import Path




# [Utility] Setup a logger with both file and console handlers
def setup_logger(name: str):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)

    if not logger.handlers:
        log_dir = Path(__file__).resolve().parent
        log_path = Path(os.environ.get("NAVIVI_LOG_FILE") or log_dir / "app.log")
        # [HACK] [Core] An installed app can sit in a folder it cannot write to; a failed log file must not stop every mode at import.
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            # Kept to two files of ~5 MB, moved aside at process start (another process may hold it open later).
            if log_path.exists() and log_path.stat().st_size > 5_000_000:
                try:
                    os.replace(log_path, log_path.with_suffix(".log.1"))
                except OSError:
                    pass
            file_handler = logging.FileHandler(log_path, encoding="utf-8")
        except OSError:
            file_handler = None
        if file_handler:
            file_handler.setLevel(logging.INFO)
            file_formatter = logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
            )
            file_handler.setFormatter(file_formatter)
            logger.addHandler(file_handler)

        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setLevel(logging.ERROR)
        console_formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
        )
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)

    return logger