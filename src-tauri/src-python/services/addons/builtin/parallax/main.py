"""The built-in 3D photo move on the CPU. services/vdoprocessing/clips calls its code directly (it is also the fallback of
the GPU effects), never through the add-on registry; this file is what the add-on list shows. `ctx.settings["move"]` is
the camera move, a saved preset name such as "panright" or "walkin"; an unknown one zooms in."""

from pathlib import Path

from services.vdoprocessing.clips import parallax


class ParallaxEffect:
    def render(self, photo: Path, seconds: float, out: Path, ctx) -> Path:
        if not parallax.make(str(photo), str(out), seconds, ctx.settings["move"]):
            raise RuntimeError("the 3D photo move could not be made")
        return out
