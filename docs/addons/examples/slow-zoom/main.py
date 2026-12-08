"""Example photo-effect add-on: a slow, steady zoom into the photo, made with ffmpeg.
shortcut: finds ffmpeg on PATH, as the SDK does not hand an add-on the app's own copy yet."""

import shutil
import subprocess

FPS = 30
SIZE = "1280x720"
ZOOM = 0.15  # how much closer the last frame is


class SlowZoom:
    def render(self, photo, seconds, out, ctx):
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg is not on PATH")
        frames = max(1, round(seconds * FPS))
        zoom = f"zoompan=z='1+{ZOOM}*on/{frames}':d={frames}:s={SIZE}:fps={FPS}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        ctx.progress.show(f"Slow zoom: {frames} frames")
        run = subprocess.run(
            [ffmpeg, "-y", "-loglevel", "error", "-i", str(photo), "-vf",
             f"scale=2560:1440:force_original_aspect_ratio=increase,crop=2560:1440,{zoom},format=yuv420p",
             "-frames:v", str(frames), "-c:v", "libx264", "-crf", "18", str(out)],
            capture_output=True, encoding="utf-8", errors="replace")
        if run.returncode != 0:
            raise RuntimeError(run.stderr.strip()[-300:])
        return out
