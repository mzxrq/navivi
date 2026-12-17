# Notes: .agents/pymap/services/addons/builtin/parallax/main.md

from pathlib import Path

from services.vdoprocessing.clips import parallax


class ParallaxEffect:
    def render(self, photo: Path, seconds: float, out: Path, ctx) -> Path:
        if not parallax.make(str(photo), str(out), seconds, ctx.settings["move"]):
            raise RuntimeError("the 3D photo move could not be made")
        return out
