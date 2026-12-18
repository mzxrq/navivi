"""One transparent clip per leg card: its state pictures held for as long as the trace says."""

import hashlib
import json
import math
import subprocess
from bisect import bisect_right
from pathlib import Path

from services import tuning
from services.ffconcat import concat_entry
from services.vdoprocessing.vdoexporter import VideoExporter

FPS = 30


def _state_at(card: dict, trace: dict, seconds: float) -> str:
    """The card's picture at `seconds` of the leg's trace; same pick as the editor's `cardStateAt`."""
    i = max(0, bisect_right(trace["seconds"], seconds) - 1)
    by = card["by"]
    if by == "window":
        key = "-".join(str(v) for v in trace["window"][i])
    elif by == "heading":
        key = str(trace["heading"][i])
    elif by == "share":
        key = str(math.floor(min(1.0, max(0.0, trace["share"][i])) * 100 + 0.5))  # half up, like JS Math.round
    else:
        key = "0"
    states = card["states"]
    if key in states:
        return states[key]
    try:
        near = min(states, key=lambda k: abs(float(k) - float(key)))
    except ValueError:
        near = next(iter(states))
    return states[near]


def card_clip(card: dict, trace: dict, length: float, out_dir: Path) -> Path:
    start = float(card.get("clipStart", 0))
    bounds = [0.0] + [t - start for t in trace["seconds"] if 0 < t - start < length]
    runs = []  # [picture, seconds]
    for at, nxt in zip(bounds, [*bounds[1:], length]):
        picture = _state_at(card, trace, start + at)
        if runs and runs[-1][0] == picture:
            runs[-1][1] += nxt - at
        else:
            runs.append([picture, nxt - at])
    # A redraw keeps the picture names, so what the files hold (mtime, size) is part of the key.
    seen = [[st.st_mtime_ns, st.st_size] for st in (Path(p).stat() for p, _ in runs)]
    key = hashlib.sha1(json.dumps([runs, seen, card.get("width"), card.get("height")]).encode()).hexdigest()[:16]
    out = Path(out_dir) / f"card_{key}.mov"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    listing = out.with_suffix(".txt")
    # The demuxer drops the last duration unless its picture is listed once more.
    listing.write_text("".join(concat_entry(p) + f"duration {d:.4f}\n" for p, d in runs) + concat_entry(runs[-1][0]), encoding="utf-8")
    partial = out.with_name(f"{out.stem}.part.mov")
    cmd = [VideoExporter._require_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
           "-vf", f"fps={FPS},format=argb", "-t", f"{length:.4f}", "-c:v", "qtrle", *tuning.ffmpeg_thread_args(), str(partial)]
    done = subprocess.run(cmd, capture_output=True, text=True)
    listing.unlink(missing_ok=True)
    if done.returncode:
        raise RuntimeError(f"card clip failed: {done.stderr[-300:]}")
    partial.replace(out)
    return out
