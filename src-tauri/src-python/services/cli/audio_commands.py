"""clean_audio: the editor's noise reduction."""

import traceback
from pathlib import Path
from typing import Any, Dict

AUDIO_ACTIONS = ("clean_audio",)


def clean_audio(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{project, sources} -> the cleaned copy of each, relative to the project, or why there is none."""
    from services.vdoprocessing.clean_audio import cleaned

    project = Path(payload["project"])
    files, errors = {}, {}
    for source in payload["sources"]:
        try:
            files[source] = cleaned(project, source).relative_to(project).as_posix()
        except Exception as error:  # the others are still made
            errors[source] = str(error)
    return {"success": True, "files": files, "errors": errors}


def run_audio_action(action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return {"clean_audio": clean_audio}[action](payload)
    except Exception as error:  # the app parses one JSON object, whatever went wrong
        return {"success": False, "error": str(error), "traceback": traceback.format_exc()}
