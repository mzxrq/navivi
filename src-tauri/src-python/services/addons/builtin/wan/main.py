"""The built-in Wan2.2 clip (GPU, ComfyUI). services/vdoprocessing/clips calls its code directly, never through the
add-on registry; this file is what the add-on list shows. `ctx.settings["move"]` is a saved preset name."""

from pathlib import Path

from services.vdoprocessing import clips
from services.vdoprocessing.clips import wan


class WanEffect:
    def render(self, photo: Path, seconds: float, out: Path, ctx) -> Path:
        if not wan.render(clips.Request(str(photo), str(out), seconds, ctx.settings["move"])):
            raise RuntimeError("the Wan clip could not be made")
        return out
