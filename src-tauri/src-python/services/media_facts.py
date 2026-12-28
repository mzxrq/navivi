# Notes: .agents/pymap/services/media_facts.md
"""What was measured of a media file (length, size), kept for the next process while the file stays the same."""

import json
import os
from typing import Any, Callable, Dict

from services.projectfiles import locked, media_facts_path, read_json_object, write_atomic

_KEEP = 4000
_known: Dict[str, list] = {}
_new: Dict[str, list] = {}
_read_from = None


def remembered(what: str, path, measure: Callable[[], Any]) -> Any:
    """`measure()`, asked once for each state of the file; an answer that says nothing is asked again."""
    global _read_from
    try:
        state = os.stat(path)
    except OSError:
        return measure()
    if _read_from != media_facts_path():
        _read_from = media_facts_path()
        _known.update(read_json_object(_read_from))
    key, stamp = f"{what}|{os.path.abspath(path)}", [state.st_mtime_ns, state.st_size]
    kept = _known.get(key)
    if isinstance(kept, list) and len(kept) == 3 and kept[:2] == stamp:
        return kept[2]
    value = measure()
    if value:
        _known[key] = _new[key] = [*stamp, value]
    return value


def save() -> None:
    """Adds what this process measured to what others kept."""
    if not _new:
        return
    path = media_facts_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with locked(path):
            kept = read_json_object(path)
            for key in _new:
                kept.pop(key, None)  # the newest last
            kept.update(_new)
            write_atomic(path, json.dumps(dict(list(kept.items())[-_KEEP:]), ensure_ascii=False))
        _new.clear()
    except OSError:
        pass  # measured again next time
