# Notes: .agents/pymap/services/addons/builtin/still/main.md

from pathlib import Path

from services.vdoprocessing import clips
from services.vdoprocessing.clips import still


class StillEffect:
    def render(self, photo: Path, seconds: float, out: Path, ctx) -> Path:
        if not still.render(clips.Request(str(photo), str(out), seconds, "none")):
            raise RuntimeError("the still clip could not be made")
        return out
