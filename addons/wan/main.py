"""The Wan2.2 image-to-video clip on ComfyUI, its colors matched back to the photo. services/vdoprocessing/clips calls
`generate` and falls back to the 3D photo itself; `render` is the add-on SDK's shape."""

from __future__ import annotations

from pathlib import Path


class WanEffect:
    @staticmethod
    def generate(photo: str, out: str, seconds: float, preset) -> str:
        from services.vdoprocessing.color_match import match_clip_to_photo
        from services.vdoprocessing.comfyui_i2v_client import ComfyUII2VClient

        ComfyUII2VClient().generate_clip(image_path=photo, output_path=out, duration_sec=seconds, camera_pan_hint=preset)
        # Wan grades its output (contrast, saturation, brightness jumps between segments); put the photo's colours back.
        match_clip_to_photo(out, photo)
        return out

    def render(self, photo: Path, seconds: float, out: Path, ctx) -> Path:
        self.generate(str(photo), str(out), seconds, ctx.settings["move"])
        return out
