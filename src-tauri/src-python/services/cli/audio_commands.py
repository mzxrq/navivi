"""clean_audio: the editor's noise reduction. silences: where Magic cut finds the pauses of a recording."""

import re
import subprocess
import traceback
from pathlib import Path
from typing import Any, Dict

AUDIO_ACTIONS = ("clean_audio", "silences")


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


def silences(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{path, longer} -> its quiet parts of at least `longer` seconds, in seconds of the file."""
    from services import tuning
    from services.vdoprocessing.vdoexporter import VideoExporter

    result = subprocess.run(
        [VideoExporter.resolve_ffmpeg() or "ffmpeg", "-hide_banner", "-nostats", "-i", str(payload["path"]), "-map", "0:a:0",
         "-af", f"aresample=async=1:first_pts=0,silencedetect=n={tuning.SILENCE_DB}dB:d={float(payload['longer'])}", "-f", "null", "-"],
        capture_output=True, encoding="utf-8", errors="replace",
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "FFmpeg failed")
    starts, ends = (re.findall(rf"silence_{edge}: (-?[\d.]+)", result.stderr) for edge in ("start", "end"))
    return {"success": True, "silences": [{"start": max(0.0, float(a)), "end": float(b)} for a, b in zip(starts, ends)]}


def run_audio_action(action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return {"clean_audio": clean_audio, "silences": silences}[action](payload)
    except Exception as error:  # the app parses one JSON object, whatever went wrong
        return {"success": False, "error": str(error), "traceback": traceback.format_exc()}
