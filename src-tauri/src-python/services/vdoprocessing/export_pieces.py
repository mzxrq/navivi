# Notes: .agents/pymap/services/vdoprocessing/export_pieces.md

import hashlib
import os
import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, List, Optional, Tuple

import cv2

from services import tuning
from services.logger.logger import setup_logger
from services.vdoprocessing import vdoexporter as v

logger = setup_logger("ExportPieces")

_KEEP_DAYS = 7
_KEEP_BYTES = 5 * 1024 ** 3
# One tag for all: clips tagged differently would change color where they join.
_SAME_TAGS = "setsar=1,setparams=range=unknown:color_primaries=unknown:color_trc=unknown:colorspace=unknown"


def _video_seconds(path: Path) -> float:
    cap = cv2.VideoCapture(str(path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        return cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps if fps > 0 else 0.0
    finally:
        cap.release()


def _last_picture(track: dict, size: Tuple[int, int]) -> Tuple[List[str], str]:
    """(input, filters) that end on the last picture `track` shows."""
    path = Path(track["file_path"]).resolve()
    trim_in, trim_out = float(track.get("trim_in") or 0.0), float(track.get("trim_out") or 0.0)
    end = trim_in + float(track["duration"]) * float(track.get("speed") or 1.0)
    end = min(end, trim_out or end, _video_seconds(path) or end)
    filters = v.VideoExporter._segment_video_filters(
        0, path, size, None, float(track.get("content_shift") or 0.0), 0.0, None, 0.0, bool(track.get("blank")))
    return ["-ss", f"{max(0.0, end - 0.5):.3f}", "-t", f"{min(0.5, end):.3f}", "-i", str(path)], ",".join([*filters, _SAME_TAGS])


class PieceWork:
    """What one clip gets in its single encode: the transition into it and everything drawn over it."""

    def __init__(self, items: tuple, tracks: list, i: int, start: float, size: Tuple[int, int], fps: float,
                 style: Optional[dict], overlays: list, tmp_dir: Path, keep_dir: Optional[Path]):
        self.size, self.fps, self.tmp_dir, self.keep_dir, self.style = size, fps, tmp_dir, keep_dir, style
        self.length = float(tracks[i]["duration"])
        self.before = tracks[i - 1] if i else {}
        self.fade = min(float(self.before.get("fade_into_next_seconds") or 0.0), self.length / 2)
        end = start + self.length
        cues, texts, pictures, self.logo = items
        shown = [[x for x in group if float(x["start"]) < end and float(x["end"]) > start] for group in (cues, texts, pictures, overlays)]
        # Times count from the first thing that shows, so a piece stays the same when the clips before it change.
        origin = min([start, *(float(x["start"]) for group in shown for x in group)])
        self.lead = round(start - origin, 3)
        self.cues, self.texts, self.pictures, self.overlays = (
            [{**x, "start": round(float(x["start"]) - origin, 3), "end": round(float(x["end"]) - origin, 3)} for x in group] for group in shown)
        self.ass = tmp_dir / f"piece_{i:04d}.ass"

    def graph(self, filters: List[str], first: int) -> Tuple[List[str], str]:
        inputs: List[str] = []
        chains, last = [f"[0:v]{','.join([*filters, _SAME_TAGS])}[own]"], "own"
        if self.fade >= 0.1:
            inputs, drawn = _last_picture(self.before, self.size)
            chains += [f"[{first}:v]{drawn}[before]",
                       v._transition_graph("before", last, self.size, self.fps, self.fade, self.before.get("transition"), "joined")]
            first, last = first + 1, "joined"
        subtitles = "null"
        if self.cues or self.texts or self.pictures:
            v.write_caption_ass(self.cues, self.style, self.size, self.ass, texts=self.texts, overlays=self.overlays)
            subtitles = f"subtitles='{v.filter_path(self.ass)}'"
        chains.append(f"[{last}]setpts=PTS+{self.lead:.3f}/TB[timed]")
        more, burn = v._burn_graph(self.pictures, self.logo, subtitles, self.size, "timed", first)
        chains.append(f"{burn[:-len('[v]')]},setpts=PTS-{self.lead:.3f}/TB,format=yuv420p,{_SAME_TAGS}[v]")
        return inputs + more, ";".join(chains)

    def make(self, cmd: List[str], index: int) -> Path:
        folder = self.keep_dir or self.tmp_dir
        out = folder / f"{self._key(cmd, index)}.mp4"
        if out.is_file():
            os.utime(out)  # still in use (_forget_old)
            return out
        folder.mkdir(parents=True, exist_ok=True)
        part = folder / f".{uuid.uuid4().hex}.partial.mp4"
        try:
            result = subprocess.run([*cmd, str(part)], capture_output=True, encoding="utf-8", errors="replace")
            if result.returncode != 0 or not part.exists():
                raise RuntimeError(f"piece {index + 1}: {result.stderr.strip()[-400:]}")
            os.replace(part, out)
        finally:
            part.unlink(missing_ok=True)
        return out

    def _key(self, cmd: List[str], index: int) -> str:
        key = hashlib.sha1("\0".join(cmd).replace(v.filter_path(self.ass), "").encode())
        if self.ass.is_file():
            key.update(self.ass.read_bytes())
        for path in [cmd[0], *(b for a, b in zip(cmd, cmd[1:]) if a == "-i")]:
            if os.path.isfile(path):
                stat = os.stat(path)
                key.update(f"{stat.st_mtime_ns} {stat.st_size}".encode())
        return key.hexdigest()


def _forget_old(folder: Path, in_use: List[Path]) -> None:
    kept = []
    for old in {*folder.glob("*.mp4"), *folder.glob("*.mov")} - set(in_use):
        try:
            kept.append((old.stat(), old))
        except OSError:
            pass
    total = 0
    for stat, old in sorted(kept, key=lambda k: -k[0].st_mtime):
        try:
            total += stat.st_size
            if total > _KEEP_BYTES or time.time() - stat.st_mtime > _KEEP_DAYS * 86400:
                old.unlink()
        except OSError:
            pass


def make_pieces(
    ffmpeg_cmd: str, timeline: dict, tmp_dir: Path, size: Optional[Tuple[int, int]], fps: float,
    report: Callable[[float], None], keep_dir: Optional[Path] = None,
) -> Optional[List[Path]]:
    """Every clip finished in one encode, several at once; None when the export has to go the long way (vdoexporter)."""
    tracks = timeline["video_tracks"]
    if not size or not all(float(t.get("duration") or 0.0) > 0 for t in tracks):
        return None
    try:
        items = v.VideoExporter._burned_items(timeline)
        lengths = [float(t["duration"]) for t in tracks]
        # One clip drawn on means every clip is encoded: copied as they are, the others would keep their own color tags.
        drawing = any(items) or any(float(t.get("fade_into_next_seconds") or 0.0) >= 0.1 for t in tracks[:-1])

        def one(i: int) -> Path:
            over = PieceWork(items, tracks, i, sum(lengths[:i]), size, fps, timeline.get("caption_style"),
                             timeline.get("overlays") or [], tmp_dir, keep_dir) if drawing else None
            return v.VideoExporter._mux_one(ffmpeg_cmd, tracks, i, tmp_dir, size, fps, over)

        pieces: List[Optional[Path]] = [None] * len(tracks)
        with ThreadPoolExecutor(tuning.EXPORT_PIECES_AT_ONCE) as pool:
            jobs = {pool.submit(one, i): i for i in sorted(range(len(tracks)), key=lambda i: -lengths[i])}
            try:
                for job in as_completed(jobs):
                    pieces[jobs[job]] = job.result()
                    report(sum(n for n, p in zip(lengths, pieces) if p) / sum(lengths))
            except BaseException:
                pool.shutdown(cancel_futures=True)
                raise
        if keep_dir:
            _forget_old(keep_dir, [*pieces, *(Path(str(o.get("path"))) for o in timeline.get("overlays") or [])])
        return pieces
    except Exception as exc:  # the long way knows how to leave out only what can't be drawn
        logger.warning("one-pass export failed, exporting step by step: %s", exc)
        return None
