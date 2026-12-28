# Notes: .agents/pymap/services/vdoprocessing/keyframes.md
"""What moves in the exported video: the twin of the editor's keyframes.ts and keyed.ts."""

import hashlib
import json
import math
import subprocess
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Iterator, List, NamedTuple, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

from services import tuning
from services.localization.card_clearance import cards_during
from services.logger.logger import setup_logger
from services.logger.progress import warn_user
from services.runtime_paths import ffmpeg_exe

logger = setup_logger("Keyframes")

_VERSION = 1  # of the kept clips: raise it when the same item is drawn another way
_CURVE_STEPS = 12


def _bezier(a: float, b: float, s: float) -> float:
    return 3 * a * s * (1 - s) ** 2 + 3 * b * s * s * (1 - s) + s ** 3


def eased(ease, p: float) -> float:
    if ease == "jump":
        return 0.0
    if ease == "steady":
        return p
    if not ease:
        return p * p * (3 - 2 * p)
    lo, hi = 0.0, 1.0
    for _ in range(30):
        mid = (lo + hi) / 2
        if _bezier(ease[0], ease[2], mid) < p:
            lo = mid
        else:
            hi = mid
    return _bezier(ease[1], ease[3], lo)


def value_at(keys: Optional[list], t: float) -> Optional[List[float]]:
    if not keys:
        return None
    following = next((i for i, k in enumerate(keys) if k["t"] > t), len(keys))
    if following in (0, len(keys)):
        return keys[max(0, following - 1)]["v"]
    a, b = keys[following - 1], keys[following]
    p = eased(a.get("ease"), (t - a["t"]) / (b["t"] - a["t"]))
    return [v + (w - v) * p for v, w in zip(a["v"], b["v"])]


def pop(p: float) -> float:
    return 1.0 if p >= 1 else max(0.0, 1 + 2.7 * (p - 1) ** 3 + 1.7 * (p - 1) ** 2)


class Look(NamedTuple):
    """Where the middle of a picture is (px of 1920 x 1080), and how it is drawn there."""
    x: float
    y: float
    width: float
    height: float
    opacity: float
    rotation: float


def _first(keys: Optional[dict], prop: str, t: float, otherwise: float) -> float:
    found = value_at((keys or {}).get(prop), t)
    return float(found[0] if found else otherwise)


def overlay_look(o: dict, t: float, length: float) -> Look:
    keys = o.get("keys") or {}
    size = max(0.0, _first(keys, "size", t, 1))  # a curve of one's own can go past the ends
    width, height = o["width"] * size, o["height"] * size
    x, y = value_at(keys.get("position"), t) or (o["x"] + o["width"] / 2, o["y"] + o["height"] / 2)
    opacity, top, popped = _first(keys, "opacity", t, o.get("opacity", 1)), y - height / 2, 1.0
    beyond = -height if y < 540 else 1080
    took = min(float(tuning.CARD_ANIM_SECONDS), length / 2)
    resting = top
    for how, since in ((o.get("animIn"), t), (o.get("animOut"), length - t)):
        done = min(1.0, max(0.0, since / took))
        if how in ("fade", "slide"):
            opacity *= done
        if how == "slide":
            top += (beyond - resting) * (1 - done)
        if how == "pop":
            popped *= pop(done)
    return Look(x, top + height / 2, width * popped, height * popped, opacity, _first(keys, "rotation", t, o.get("rotation") or 0))


def text_look(item: dict, t: float) -> Look:
    """Of the whole 1920 x 1080 picture the title is drawn on, turned and sized about its `anchor`."""
    keys, rest = item.get("keys") or {}, item.get("rest") or {}

    def at(prop: str, none: list) -> list:
        return value_at(keys.get(prop), t) or rest.get(prop) or none

    (dx, dy), size = at("position", [0, 0]), max(0.0, at("size", [1])[0])
    return Look(item["anchor"][0] + dx, item["anchor"][1] + dy, 1920 * size, 1080 * size, at("opacity", [1])[0], at("rotation", [0])[0])


def _overlay_moves(o: dict) -> bool:
    return bool(any((o.get("keys") or {}).values()) or o.get("rotation") or "pop" in (o.get("animIn"), o.get("animOut")))


def _text_moves(item: dict) -> bool:
    return bool(any((item.get("keys") or {}).values()) or item.get("rest")) and not item.get("burned_in")


class _Source(NamedTuple):
    """What is drawn: one still picture (RGBA), or the FFmpeg input that gives the pictures; its size; the point it is placed by."""
    still: Optional[np.ndarray]
    args: List[str]
    size: Tuple[int, int]
    pivot: Tuple[float, float]
    premultiplied: bool = False
    wipe: Tuple[bool, bool] = (False, False)


def _frames(source: _Source, count: int, length: float) -> Iterator[np.ndarray]:
    """`count` pictures with their color multiplied by their alpha; the same object while nothing changes."""
    w, h = source.size
    if source.still is not None:
        whole = _premultiplied(source.still)
        took = min(float(tuning.PLACE_WIPE_SECONDS), length / 2)
        last, shown = whole, w
        for n in range(count):
            t = n * length / count
            share = 1.0
            for on, since in zip(source.wipe, (t, length - t)):
                share *= 1 - (1 - min(1.0, max(0.0, since / took))) ** 3 if on else 1
            if round(w * share) != shown:
                shown = round(w * share)
                last = whole.copy()
                last[:, shown:] = 0
            yield last
        return
    run = subprocess.Popen([ffmpeg_exe() or "ffmpeg", "-hide_banner", "-loglevel", "error", *source.args, "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        last, raw = None, b""
        for _ in range(count):
            read = run.stdout.read(w * h * 4)
            if len(read) == w * h * 4 and read != raw:
                raw = read
                last = np.frombuffer(raw, np.uint8).reshape(h, w, 4)
                last = last if source.premultiplied else _premultiplied(last)
            if last is None:
                raise RuntimeError(f"nothing to draw: {run.stderr.read().decode(errors='replace')[-300:]}")
            yield last  # a video that ran out holds its last picture
    finally:
        run.kill()
        run.communicate()


def _premultiplied(picture: np.ndarray) -> np.ndarray:
    if picture[..., 3].min() == 255:
        return picture
    out = picture.copy()
    out[..., :3] = (picture[..., :3].astype(np.uint16) * picture[..., 3:] + 127) // 255
    return out


def _straight(picture: np.ndarray, opacity: float) -> np.ndarray:
    alpha = picture[..., 3]
    soft = (alpha > 0) & (alpha < 255)
    if soft.any():
        a = alpha[soft].astype(np.uint16)[:, None]
        picture[soft, :3] = np.minimum(255, (picture[soft, :3].astype(np.uint16) * 255 + a // 2) // a)
    if opacity < 1:
        picture[..., 3] = np.round(alpha * max(0.0, opacity)).astype(np.uint8)
    return picture


def _matrix(look: Look, source: _Source, factor: float) -> np.ndarray:
    """From a point of the source to a point of the exported frame."""
    turn, (px, py) = math.radians(look.rotation), source.pivot
    sx, sy = look.width * factor / source.size[0], look.height * factor / source.size[1]
    a, b, c, d = math.cos(turn) * sx, -math.sin(turn) * sy, math.sin(turn) * sx, math.cos(turn) * sy
    return np.array([[a, b, look.x * factor - a * px - b * py], [c, d, look.y * factor - c * px - d * py]])


def _clip(source: _Source, looks: List[Look], size: Tuple[int, int], fps: float, length: float, out: Path) -> Optional[Tuple[int, int, int, int]]:
    """Writes the transparent clip, only as large as where the picture goes; that box, or None when it is never on the screen."""
    factor = size[1] / 1080
    matrices = [_matrix(look, source, factor) for look in looks]
    corners = np.array([[0, source.size[0], 0, source.size[0]], [0, 0, source.size[1], source.size[1]], [1, 1, 1, 1]], float)
    reach = np.concatenate([m @ corners for m in matrices], axis=1)
    left, top = (max(0, math.floor(v) - 1) for v in reach.min(axis=1))
    right, bottom = (min(most, math.ceil(v) + 1) for most, v in zip(size, reach.max(axis=1)))
    if right - left < 2 or bottom - top < 2:
        return None
    box = (left, top, right - left, bottom - top)
    if out.is_file():
        return box
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_name(f".{uuid.uuid4().hex}.partial.mov")
    run = subprocess.Popen(
        [ffmpeg_exe() or "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{box[2]}x{box[3]}", "-r", f"{fps:g}",
         "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", *tuning.ffmpeg_thread_args(), str(partial)],
        stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        before = None
        for picture, look, matrix in zip(_frames(source, len(looks), length), looks, matrices):
            if before is None or picture is not before[0] or look != before[1]:
                m = matrix.copy()
                # a pixel's middle is at .5
                m[:, 2] += m[:, :2] @ (0.5, 0.5) - (left + 0.5, top + 0.5)
                drawn = cv2.warpAffine(picture, m, box[2:], flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
                before = (picture, look, _straight(drawn, look.opacity).tobytes())
            run.stdin.write(before[2])
        run.stdin.close()
        error = run.stderr.read().decode(errors="replace")
        if run.wait() or not partial.is_file():
            raise RuntimeError(f"moving clip failed: {error[-300:]}")
        partial.replace(out)
    finally:
        if run.poll() is None:
            run.kill()
        partial.unlink(missing_ok=True)
    return box


def _still(path: str, looks: List[Look], factor: float) -> np.ndarray:
    """The picture at the largest it is shown, so that it is made smaller well."""
    with Image.open(path) as image:
        picture = np.array(image.convert("RGBA"))
    most = [max(1, math.ceil(max(getattr(look, side) for look in looks) * factor)) for side in ("width", "height")]
    if most[0] < picture.shape[1] or most[1] < picture.shape[0]:
        small = cv2.resize(_premultiplied(picture), (min(most[0], picture.shape[1]), min(most[1], picture.shape[0])), interpolation=cv2.INTER_AREA)
        return _straight(small, 1)
    return picture


def _overlay_source(o: dict, looks: List[Look], factor: float, fps: float, length: float) -> Tuple[_Source, str]:
    """What to draw, and the file it comes from."""
    from services.vdoprocessing import vdoexporter as v

    if o.get("kind") not in ("video", "card"):
        picture = _still(o["path"], looks, factor)
        h, w = picture.shape[:2]
        return _Source(picture, [], (w, h), (w / 2, h / 2)), o["path"]
    path = v.card_file(o) if o["kind"] == "card" else o["path"]
    own_size = v.VideoExporter._video_size(Path(path))
    if not own_size:
        raise ValueError(f"no video in {path}")
    w, h = (max(2, min(own, math.ceil(max(getattr(look, side) for look in looks) * factor))) for own, side in zip(own_size, ("width", "height")))
    trim = 0.0 if o["kind"] == "card" else float(o.get("trimIn") or 0)
    return _Source(None, ["-ss", f"{trim:.3f}", "-t", f"{length:.3f}", "-i", str(path), "-vf", f"fps={fps:g},scale={w}:{h},format=rgba"], (w, h), (w / 2, h / 2)), str(path)


def _text_source(item: dict, looks: List[Look], size: Tuple[int, int], fps: float, length: float, folder: Path) -> Tuple[_Source, str]:
    from services.vdoprocessing import vdoexporter as v

    cards, _ = v.split_card_texts([item])
    if cards:
        card = item["picture"]
        shown = [look._replace(width=card["width"] * look.width / 1920, height=card["height"] * look.height / 1080) for look in looks]
        looks[:] = shown
        source, path = _overlay_source({"path": card["path"]}, shown, size[1] / 1080, fps, length)
        return source._replace(wipe=(card.get("anim") == "wipe", card.get("animOut") == "wipe")), path
    # Letters made larger are drawn larger, up to twice.
    sharp = min(2.0, max(1.0, max(look.width for look in looks) / 1920))
    w, h = round(size[0] * sharp), round(size[1] * sharp)
    ass = folder / f"title_{uuid.uuid4().hex}.ass"
    v.write_caption_ass([], None, (w, h), ass, texts=[{**item, "start": 0.0, "end": length}])

    def drawn(width: int, height: int, rate: float) -> List[str]:
        return ["-f", "lavfi", "-i", f"color=c=black@0:s={width}x{height}:r={rate:g}:d={length:.3f},format=rgba,subtitles=filename='{v.filter_path(ass)}':alpha=1"]

    try:
        left, top, right, bottom = _letters(drawn(w // 8 * 2, h // 8 * 2, min(fps, 10)), (w // 8 * 2, h // 8 * 2))
    except BaseException:
        ass.unlink(missing_ok=True)
        raise
    x, y = math.floor(left * w / 2) * 2, math.floor(top * h / 2) * 2
    cw, ch = min(w - x, math.ceil((right - left) * w / 2) * 2 + 2), min(h - y, math.ceil((bottom - top) * h / 2) * 2 + 2)
    looks[:] = [look._replace(width=look.width * cw / w, height=look.height * ch / h) for look in looks]
    pivot = (item["anchor"][0] / 1920 * w - x, item["anchor"][1] / 1080 * h - y)
    return _Source(None, [*drawn(w, h, fps), "-vf", f"crop={cw}:{ch}:{x}:{y}"], (cw, ch), pivot, premultiplied=True), str(ass)


def _letters(args: List[str], size: Tuple[int, int]) -> Tuple[float, float, float, float]:
    """Where anything is ever drawn, as shares of the picture: only that part is worked on."""
    raw = subprocess.run([ffmpeg_exe() or "ffmpeg", "-hide_banner", "-loglevel", "error", *args, "-vf", "alphaextract", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True, check=True).stdout
    w, h = size
    ys, xs = np.nonzero(np.frombuffer(raw, np.uint8).reshape(-1, h, w).max(axis=0))
    if not len(xs):
        return 0.0, 0.0, 1.0, 1.0
    room = 4  # px of this small picture: letters pop past their size between the pictures looked at
    return max(0, xs.min() - room) / w, max(0, ys.min() - room) / h, min(w, xs.max() + 1 + room) / w, min(h, ys.max() + 1 + room) / h


def _made(item: dict, text: bool, size: Tuple[int, int], fps: float, folder: Path) -> Optional[dict]:
    """`item` as a video overlay of its movement; None when it is never on the screen."""
    length = float(item["end"]) - float(item["start"])
    count = max(1, math.ceil(length * fps - 1e-6))
    looks = [text_look(item, n / fps) if text else overlay_look(item, n / fps, length) for n in range(count)]
    folder.mkdir(parents=True, exist_ok=True)
    source, path = (_text_source(item, looks, size, fps, length, folder) if text
                    else _overlay_source(item, looks, size[1] / 1080, fps, length))
    try:
        words = Path(path).read_bytes() if path.endswith(".ass") else None
        stat = None if words else Path(path).stat()
        what = [_VERSION, [list(look) for look in looks], length, size, fps, source.wipe, item.get("trimIn"), path if stat else "", [stat.st_mtime_ns, stat.st_size] if stat else ""]
        key = hashlib.sha1(json.dumps(what).encode() + (words or b"")).hexdigest()
        out = folder / f"move_{key}.mov"
        box = _clip(source, looks, size, fps, length, out)
    finally:
        if path.endswith(".ass"):
            Path(path).unlink(missing_ok=True)
    if not box:
        return None
    factor = size[1] / 1080
    stays = item.get("kind") == "card" and not any((item.get("keys") or {}).get(p) for p in ("position", "size", "rotation"))
    above = {"above": True} if text and not item.get("picture") else {}
    return {"kind": "video", **above, "path": str(out), "trimIn": 0, "start": item["start"], "end": item["end"],
            **dict(zip(("x", "y", "width", "height"), (v / factor for v in box))),
            **({"card_box": next(iter(cards_during([item], float(item["start"]), float(item["end"]))), None)} if stays and not item.get("hidden") else {})}


def as_clips(timeline: dict, size: Tuple[int, int], fps: float, folder: Path) -> dict:
    """The timeline with everything that moves made a transparent clip of its own, laid over the video like any other."""
    overlays, texts = timeline.get("overlays") or [], timeline.get("texts") or []
    jobs = [(o, False) for o in overlays if _overlay_moves(o)] + [(x, True) for x in texts if _text_moves(x)]
    if not jobs:
        return timeline

    def make(job: tuple) -> List[dict]:
        """What is drawn instead of the item: its clip, nothing, or the item itself."""
        item, text = job
        try:
            clip = _made(item, text, size, fps, folder)
            return [clip] if clip else []
        except Exception as exc:  # it is then drawn without its movement, or left out if it can't be drawn at all
            logger.warning("movement skipped: %s", exc)
            if text or Path(str(item.get("path"))).is_file():
                warn_user("overlay", str((item.get("title") or {}).get("text") or Path(str(item.get("path"))).name))
            return [item]

    with ThreadPoolExecutor(tuning.EXPORT_PIECES_AT_ONCE) as pool:
        made = {id(item): drawn for (item, _), drawn in zip(jobs, pool.map(make, jobs))}
    drawn_texts = [x for item in texts for x in made.get(id(item), [item])]
    return {**timeline,
            "overlays": [x for item in overlays for x in made.get(id(item), [item])] + [x for x in drawn_texts if x.get("kind") == "video"],
            "texts": [x for x in drawn_texts if x.get("kind") != "video"]}


def volume_filter(item: dict, otherwise: float) -> str:
    """How loud a sound is, by its points at seconds of the video when it has some."""
    keys = item.get("volumeKeys")
    if not keys:
        return f"volume={max(0.0, float(item.get('volume', otherwise))):.3f}"
    parts = [(-math.inf, f"{keys[0]['v'][0]:.3f}")]  # from when, and how loud
    for a, b in zip(keys, keys[1:]):
        ease, steps = a.get("ease"), _CURVE_STEPS if isinstance(a.get("ease"), list) else 1
        for i in range(steps):
            t0, t1 = (a["t"] + (b["t"] - a["t"]) * n / steps for n in (i, i + 1))
            if t1 - t0 < 0.001:
                continue
            v0, v1 = (max(0.0, a["v"][0] + (b["v"][0] - a["v"][0]) * (eased(ease, n / steps) if steps > 1 else n)) for n in (i, i + 1))
            share = f"(t-{t0:.3f})/{t1 - t0:.3f}"
            if not ease:
                share = f"st(0,{share})*ld(0)*(3-2*ld(0))"
            parts.append((t0, f"{v0:.3f}" + ("" if ease == "jump" else f"+({v1 - v0:.3f})*{share}")))
    parts.append((keys[-1]["t"], f"{keys[-1]['v'][0]:.3f}"))

    def choose(some: list) -> str:
        """Halves, and halves of them: FFmpeg reads neither a long sum nor deep nesting."""
        if len(some) == 1:
            return some[0][1]
        half = len(some) // 2
        return f"if(lt(t,{some[half][0]:.3f}),{choose(some[:half])},{choose(some[half:])})"

    return f"asetnsamples=512:p=0,volume='{choose(parts)}':eval=frame"  # else it changes in steps of up to 0.1 s
