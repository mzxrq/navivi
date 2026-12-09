"""The built-in still photo (the preset "none"). services/vdoprocessing/clips calls its code directly, never through the
add-on registry, so no user folder can take it over; this file is what the add-on list shows."""

from pathlib import Path

from services.vdoprocessing import clips
from services.vdoprocessing.clips import still


class StillEffect:
    def render(self, photo: Path, seconds: float, out: Path, ctx) -> Path:
        if not still.render(clips.Request(str(photo), str(out), seconds, "none")):
            raise RuntimeError("the still clip could not be made")
        return out
