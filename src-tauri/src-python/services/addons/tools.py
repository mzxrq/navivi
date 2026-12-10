"""The shipped programs an add-on may ask for by name (`ImportContext.tool`). A fixed list, never a path from the add-on."""

from pathlib import Path
from typing import Optional

from services import runtime_paths

_TOOLS = {"gpsbabel": runtime_paths.gpsbabel_exe}


def tool(name: str) -> Optional[Path]:
    path = _TOOLS[name]() if name in _TOOLS else None
    return path if path and path.is_file() else None
