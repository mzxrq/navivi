# Notes: .agents/pymap/services/ffconcat.md
"""One line of an FFmpeg concat-demuxer list file."""

import os


def concat_entry(path: str) -> str:
    safe = os.path.abspath(path).replace("\\", "/").replace("'", "'\\''")
    return f"file '{safe}'\n"
