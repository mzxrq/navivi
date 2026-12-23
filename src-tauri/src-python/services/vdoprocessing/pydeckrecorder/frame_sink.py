# Notes: .agents/pymap/services/vdoprocessing/pydeckrecorder/frame_sink.md

import asyncio
import os
from pathlib import Path

from services import tuning


class FrameSink:
    on_write = None  # called with the index of each frame about to be written (every frame of the leg, held ones too)

    def __init__(self, output_path: str, fps: int):
        from services.vdoprocessing.vdoeditor import FFmpegEngine

        self.output_path = output_path
        self.fps = fps
        self.editor = FFmpegEngine()
        self.proc_ref: dict = {}
        self.produced_paths = [output_path]
        self.clip_starts = [0]
        self.frame_state = {"count": 0, "last": None, "cuts": 0, "clip_start": 0}

    @classmethod
    async def open(cls, output_path: str, fps: int) -> "FrameSink":
        sink = cls(output_path, fps)
        proc, temp = await sink._spawn_ffmpeg(output_path)
        sink.proc_ref.update(proc=proc, temp_path=temp, real_path=output_path)
        return sink

    async def _spawn_ffmpeg(self, out_path: str):
        from services.vdoprocessing.vdoexporter import VideoExporter

        temp_path = VideoExporter._make_temp_path(out_path)
        ffmpeg_cmd = [
            self.editor.resolve_binary(), "-y", *tuning.ffmpeg_log_args(),
            "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(self.fps), "-i", "-",
            # [NOTE] [Color] JPEG frames are full range; joined to limited-range attraction clips they shift color.
            "-vf", "scale=in_range=full:out_range=limited,format=yuv420p", "-color_range", "tv",
            "-c:v", "libx264", *tuning.ffmpeg_thread_args(),
            "-r", str(self.fps), "-pix_fmt", "yuv420p", temp_path,
        ]
        proc = await asyncio.create_subprocess_exec(
            *ffmpeg_cmd, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL
        )
        return proc, temp_path

    async def write(self, png_bytes: bytes) -> None:
        if self.on_write:
            self.on_write(self.frame_state["count"])
        await self._send(png_bytes)
        self.frame_state["count"] += 1
        self.frame_state["last"] = png_bytes

    async def _send(self, png_bytes: bytes) -> None:
        self.proc_ref["proc"].stdin.write(png_bytes)
        await self.proc_ref["proc"].stdin.drain()

    async def finalize(self) -> None:
        from services.vdoprocessing.vdoexporter import _replace_with_retry

        proc_ref = self.proc_ref
        proc_ref["proc"].stdin.close()
        await proc_ref["proc"].wait()
        if proc_ref["proc"].returncode == 0:
            _replace_with_retry(proc_ref["temp_path"], proc_ref["real_path"])
        else:
            Path(proc_ref["temp_path"]).unlink(missing_ok=True)
            raise RuntimeError(
                f"FFmpeg exited {proc_ref['proc'].returncode} while producing '{proc_ref['real_path']}'."
            )

    async def abort(self) -> None:
        """Stops the current clip's ffmpeg and deletes its temp file (the render failed)."""
        proc = self.proc_ref["proc"]
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
        Path(self.proc_ref["temp_path"]).unlink(missing_ok=True)

    async def cut(self) -> None:
        await self.finalize()
        stem, ext = os.path.splitext(self.output_path)
        new_path = f"{stem}_cont{len(self.produced_paths) + 1}{ext}"
        new_proc, new_temp = await self._spawn_ffmpeg(new_path)
        self.proc_ref.update(proc=new_proc, temp_path=new_temp, real_path=new_path)
        self.produced_paths.append(new_path)
        self.frame_state["cuts"] += 1
        self.frame_state["clip_start"] = self.frame_state["count"]
        self.clip_starts.append(self.frame_state["count"])
