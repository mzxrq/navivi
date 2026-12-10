"""The built-in LTX camera move (GPU, ComfyUI). services/vdoprocessing/clips calls its code directly, never through the
add-on registry; this file is what the add-on list shows. `ctx.settings["move"]` is a saved preset name."""

from pathlib import Path

from services.vdoprocessing import clips
from services.vdoprocessing.clips import ltx


class LtxEffect:
    def render(self, photo: Path, seconds: float, out: Path, ctx) -> Path:
        if not ltx.render(clips.Request(str(photo), str(out), seconds, ctx.settings["move"])):
            raise RuntimeError("the AI camera move could not be made")
        return out
