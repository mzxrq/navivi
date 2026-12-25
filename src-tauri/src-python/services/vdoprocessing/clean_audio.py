# Notes: .agents/pymap/services/vdoprocessing/clean_audio.md
"""Noise reduction: a cleaned copy of a recording in .navivi/clean_audio, named after it and its content."""

import hashlib
import subprocess
import uuid
from pathlib import Path
from typing import Union

from services import tuning
from services.projectfiles import meta_dir
from services.vdoprocessing.vdoexporter import VideoExporter

# afftdn is heard 25 ms late.
FILTER = "highpass=f=80,apad=pad_dur=0.025,afftdn=nr=20:nf=-25,atrim=start=0.025,asetpts=PTS-STARTPTS"


def cleaned(project_dir: Union[str, Path], source: Union[str, Path]) -> Path:
    """The cleaned copy of a sound file or a video's sound, made when it is not there."""
    source = Path(project_dir) / source
    with open(source, "rb") as file:
        key = hashlib.file_digest(file, "sha1").hexdigest()[:10]
    target = meta_dir(project_dir) / "clean_audio" / f"{source.stem}-{key}.flac"
    if target.is_file():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(f".{uuid.uuid4().hex}.part.flac")  # the editor and an export may both be at it
    try:
        result = subprocess.run(
            [VideoExporter.resolve_ffmpeg() or "ffmpeg", "-y", *tuning.ffmpeg_pipe_log_args(), "-i", str(source), "-map", "0:a:0", "-af", f"aresample=async=1:first_pts=0,{FILTER}", str(part)],
            capture_output=True, encoding="utf-8", errors="replace",
        )
        if result.returncode:
            raise RuntimeError(result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "FFmpeg failed")
        if not target.is_file():
            part.replace(target)
    finally:
        part.unlink(missing_ok=True)
    return target
