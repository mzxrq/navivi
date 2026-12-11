"""Puts the leg video and the stop's pictures side by side (docs/superpowers/plans/2026-12-09-page-layout.md, phase 3).

`layout.sections` (services/page_layout.py) say where each kind of clip sits on the frame. The video is still a row of
clips one after another; a leg clip goes into its section and every other section holds a still: the last frame of the
latest clip of that kind before it, else the first frame of the next one, else black. The composed clip has the same
length, sound, narration, captions and texts, so the timeline treats it as the clip it replaces. Only legs ("route") and
attraction clips take part; the intro, overview, finale and outro stay full frame.
shortcut: stills are held, not played; a section that plays its own clip at the same time as another would need the
timeline to carry two video lanes."""

from __future__ import annotations

import bisect
import hashlib
import json
import re
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw

from services import paint, runtime_paths
from services.logger.logger import setup_logger
from services.page_layout import background_for, sections_for

logger = setup_logger(__name__)
_LEG_NUMBER = re.compile(r"02_waypoint_(\d+)_")

KIND_OF_CLIP = {"route": "leg_video", "attraction": "pic"}
PAGE_OF_KIND = {"route": "leg", "attraction": "stop"}
COMPOSE_VERSION = 3 # bump when the composition changes, so composed clips are made again


def plan(clips: list, sections: list) -> list:
    """Per clip that takes part: (clip index, its section, {other section id: (clip index, "last" | "first") or None})."""
    out = []
    for i, clip in enumerate(clips):
        kind = KIND_OF_CLIP.get(clip.kind)
        own = next((s for s in sections if s["kind"] == kind), None)
        if own is None:
            continue
        holds = {}
        for other in sections:
            if other is own:
                continue
            want = other["kind"]
            before = next((j for j in range(i - 1, -1, -1) if KIND_OF_CLIP.get(clips[j].kind) == want), None)
            after = next((j for j in range(i + 1, len(clips)) if KIND_OF_CLIP.get(clips[j].kind) == want), None)
            holds[other["id"]] = (before, "last") if before is not None else (after, "first") if after is not None else None
        out.append((i, own, holds))
    return out


def _probe(path: str) -> tuple:
    """(width, height, fps, seconds) of a video."""
    result = subprocess.run(
        [runtime_paths.ffprobe_exe() or "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,avg_frame_rate:format=duration", "-of", "json", path],
        capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    stream = data["streams"][0]
    num, den = (stream["avg_frame_rate"].split("/") + ["1"])[:2]
    return int(stream["width"]), int(stream["height"]), float(num) / float(den or 1), float(data["format"]["duration"])


def _ffmpeg(args: list) -> None:
    subprocess.run([runtime_paths.ffmpeg_exe() or "ffmpeg", "-y", "-v", "error", *args], check=True)


def _still(path: str, which: str, out: Path) -> None:
    """A PNG of the first or last frame of `path`."""
    seek = ["-sseof", "-0.25"] if which == "last" else []
    _ffmpeg([*seek, "-i", path, "-frames:v", "1", "-update", "1", str(out)])


def _even(value: float) -> int:
    return max(2, int(round(value / 2)) * 2)


def _fit(index: str, box: tuple, fit: str, label: str, crop: Optional[dict] = None) -> str:
    w, h = box
    if fit == "contain":
        return (f"[{index}]scale={w}:{h}:force_original_aspect_ratio=decrease,"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1[{label}]")
    zoom, x, y = (crop["zoom"], crop["x"], crop["y"]) if crop else (1, 0.5, 0.5)
    return (f"[{index}]scale={_even(w * zoom)}:{_even(h * zoom)}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h}:(iw-ow)*{x:g}:(ih-oh)*{y:g},setsar=1[{label}]")


def _leg_banners(path: str) -> Optional[dict]:
    """The user-made banners a leg wrote beside its clip (themed_leg.write_banners) with the seconds into the leg this
    file starts at (a leg cut at a stop-by is several files), or None."""
    match = _LEG_NUMBER.search(Path(path).name)
    if not match:
        return None
    folder, number = Path(path).parent, int(match.group(1))
    try:
        data = json.loads((folder / f"02_waypoint_{number:02d}_banners.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not data.get("banners"):
        return None
    offset = 0.0
    try:
        pieces = json.loads((folder / f"02_waypoint_{number:02d}_pieces.json").read_text(encoding="utf-8")).get("pieces", [])
        stems = [Path(p.get("file", "")).stem for p in pieces]
        mine = Path(path).stem.replace("_padded", "")
        for stem in stems[:stems.index(mine) if mine in stems else 0]:
            offset += _probe(str(folder / f"{stem}.mp4"))[3]
    except (OSError, ValueError, subprocess.SubprocessError, KeyError):
        offset = 0.0
    return {**data, "folder": folder, "offset": offset}


def _banner_list(banner: dict, trace: dict, folder: Path, offset: float, fps: float, seconds: float, out: Path) -> Path:
    """The concat list of a banner's pictures, one entry per run of frames showing the same one: the figure follows
    the walked share at that moment of the leg."""
    times, shares, headings = trace.get("seconds") or [], trace.get("share") or [], trace.get("heading") or []
    keys = sorted(int(k) for k in banner["states"])
    runs = []
    for i in range(max(1, round(seconds * fps))):
        at = bisect.bisect_right(times, offset + i / fps) - 1
        share = shares[at] if at >= 0 else 0.0
        if banner.get("by") == "heading":  # the compass: the nearest direction it was drawn at
            heading = headings[at] if 0 <= at < len(headings) else headings[0] if headings else 0
            key = min(keys, key=lambda k: min(abs(k - heading), 360 - abs(k - heading)))
        else:
            key = min(keys, key=lambda k: abs(k - round(min(1.0, max(0.0, share)) * 100)))
        file = banner["states"][str(key)]
        if runs and runs[-1][0] == file:
            runs[-1][1] += 1 / fps
        else:
            runs.append([file, 1 / fps])
    lines = [f"file '{(folder / f).as_posix()}'\nduration {d:.4f}" for f, d in runs]
    lines.append(f"file '{(folder / runs[-1][0]).as_posix()}'")  # the concat demuxer drops the last duration
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def _compose_one(clips: list, sections: list, index: int, own: Optional[dict], holds: dict, out: Path,
                 banners: Optional[dict] = None, background: Optional[dict] = None) -> None:
    main = clips[index].path
    _, height, fps, seconds = _probe(main)
    width = _even(height * 16 / 9)  # the page is the 16:9 frame, whatever shape the clip itself has (a leg made for its half is tall)
    stills = out.parent / f".{out.stem}_still"
    stills.mkdir(parents=True, exist_ok=True)
    inputs = ["-f", "lavfi", "-i", f"color=c=black:s={width}x{height}:r={fps:g}", "-i", main]
    graph, last, n = [], "0:v", 2
    if background and own is not None:
        plate = paint.background(background, (width, height), stills / "background.png")
        inputs[:4] = ["-loop", "1", "-framerate", f"{fps:g}", "-i", str(plate)]
    if own is None:  # no section for this clip: it stays full frame, its banners still go over it
        graph, last = ["[1:v]setsar=1[base]"], "base"
    for step, section in enumerate(sorted(sections, key=lambda s: s.get("z", 0)) if own is not None else []):
        box = (_even(section["w"] * width), _even(section["h"] * height))
        pos = (_even(section["x"] * width) if section["x"] else 0, _even(section["y"] * height) if section["y"] else 0)
        if section is own:
            source = "1:v"
        else:
            held = holds.get(section["id"])
            if held is None:
                continue
            if isinstance(held, str):  # the stop's own photo, where the page has no attraction clip to take a still from
                png = Path(held)
            else:
                png = stills / f"{section['id']}.png"
                _still(clips[held[0]].path, held[1], png)
            inputs += ["-loop", "1", "-framerate", f"{fps:g}", "-i", str(png)]
            source, n = f"{n}:v", n + 1
        graph.append(_fit(source, box, section.get("fit", "cover"), f"s{step}", section.get("crop")))
        picture = f"s{step}"
        shape, look, factor = section.get("shape"), section.get("paint") or {}, height / 1080
        if look.get("shadow"):
            png, pad = paint.shadow(shape, box, factor, stills / f"{section['id']}_shadow.png")
            inputs += ["-loop", "1", "-framerate", f"{fps:g}", "-i", str(png)]
            graph.append(f"[{last}][{n}:v]overlay={pos[0] - pad}:{pos[1] - pad}:shortest=0[d{step}]")
            last, n = f"d{step}", n + 1
        top = paint.over(look, shape, box, factor, stills / f"{section['id']}_over.png")
        if top:
            inputs += ["-loop", "1", "-framerate", f"{fps:g}", "-i", str(top)]
            graph.append(f"[{picture}][{n}:v]overlay=0:0:shortest=0[t{step}]")
            picture, n = f"t{step}", n + 1
        if shape:
            png = stills / f"{section['id']}_mask.png"
            paint.mask(shape, box).save(png)
            inputs += ["-loop", "1", "-framerate", f"{fps:g}", "-i", str(png)]
            graph += [f"[{n}:v]format=gray[m{step}]", f"[{picture}]format=rgba[a{step}]", f"[a{step}][m{step}]alphamerge[c{step}]"]
            picture, n = f"c{step}", n + 1
        graph.append(f"[{last}][{picture}]overlay={pos[0]}:{pos[1]}:shortest=0[o{step}]")
        last = f"o{step}"
    for k, banner in enumerate(banners["banners"] if banners else []):
        from services.vdoprocessing.vdoexporter import banner_anim

        listing = _banner_list(banner, banners.get("trace") or {}, banners["folder"], banners["offset"], fps, seconds,
                               stills / f"banner{k}.txt")
        inputs += ["-f", "concat", "-safe", "0", "-i", str(listing)]
        factor = height / 1080
        w, h = max(1, round(banner["width"] * factor)), max(1, round(banner["height"] * factor))
        # it comes in with the leg's first file only: a later piece of the leg picks up where the banner already is
        fade, place = banner_anim(banner.get("anim") if banners["offset"] == 0 else None, 0.0,
                                  round(banner["x"] * factor), round(banner["y"] * factor), w, h, height)
        source = f"{n}:v"
        n += 1
        graph.append(f"[{source}]{'fps=' + format(fps, 'g') + ',' if fade else ''}format=rgba{',' + fade if fade else ''},scale={w}:{h}[b{k}]")
        graph.append(f"[{last}][b{k}]overlay={place}:shortest=0[ob{k}]")
        last = f"ob{k}"
    _ffmpeg([*inputs, "-filter_complex", ";".join(graph), "-map", f"[{last}]", "-map", "1:a?", "-c:a", "copy",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-preset", "fast", "-t", f"{seconds:.3f}",
             str(out)])


def _leg_photo(config: dict, project_dir: str, clip_path: str) -> Optional[str]:
    """The first photo of the stop a leg walks to (its last piece's target, from the pieces file), or None."""
    match = _LEG_NUMBER.search(Path(clip_path).name)
    if not match:
        return None
    try:
        pieces = json.loads((Path(clip_path).parent / f"02_waypoint_{int(match.group(1)):02d}_pieces.json").read_text(encoding="utf-8")).get("pieces") or []
        target = pieces[-1].get("target_waypoint_id")
    except (OSError, ValueError, IndexError, AttributeError):
        return None
    for wp in config.get("waypoints") or []:
        if isinstance(wp, dict) and wp.get("id") == target:
            for image in wp.get("images") or []:
                path = Path(project_dir) / str(image)
                if image and path.is_file():
                    return str(path)
    return None


def _key(clips: list, sections: list, index: int, holds: dict, banners: Optional[dict] = None, background: Optional[dict] = None) -> str:
    def stamp(path):
        stat = Path(path).stat()
        return f"{path}:{stat.st_size}:{stat.st_mtime_ns}"
    parts = [str(COMPOSE_VERSION), json.dumps(sections, sort_keys=True), stamp(clips[index].path)]
    parts += [f"{k}:{stamp(v)}" if isinstance(v, str) else f"{k}:{stamp(clips[v[0]].path)}:{v[1]}" if v else f"{k}:none" for k, v in sorted(holds.items())]
    if background:
        parts.append(json.dumps(background, sort_keys=True))
    if banners:
        parts.append(json.dumps(banners["banners"], sort_keys=True) + f"|{banners['offset']:.3f}")
        parts.append(stamp(banners["folder"] / f"02_waypoint_{int(_LEG_NUMBER.search(Path(clips[index].path).name).group(1)):02d}_banners.json"))
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def compose(clips: list, project_dir: str, config: Optional[dict] = None) -> list:
    """`clips` with each leg and attraction clip replaced by its side-by-side version when the project has sections.
    A clip that cannot be composed (ffmpeg missing or failing) stays as it was, with a warning."""
    if config is None:
        try:
            config = json.loads((Path(project_dir) / "job_config.json").read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return clips
    # Each page has its own sections: legs use the leg page's, attraction clips the stop page's (route2vdo asks the same).
    by_page = {page: sections_for(config, page) for page in PAGE_OF_KIND.values()}
    if not any(by_page.values()):
        return clips
    folder = Path(project_dir) / "assets" / "video" / "page"
    folder.mkdir(parents=True, exist_ok=True)
    out = list(clips)
    todo = {}
    for kind, page in PAGE_OF_KIND.items():
        todo.update({index: (own, holds, by_page[page]) for index, own, holds in plan(clips, by_page[page])
                     if clips[index].kind == kind})
    for index, clip in enumerate(clips):
        if index not in todo and clip.kind == "route" and by_page["leg"] and _leg_banners(clip.path):
            todo[index] = (None, {}, by_page["leg"])  # no leg section, but banners to put over it
    for index in sorted(todo):
        own, holds, sections = todo[index]
        if clips[index].kind == "route":
            for section in sections:
                if section["kind"] == "pic" and section is not own and holds.get(section["id"]) is None:
                    holds = {**holds, section["id"]: _leg_photo(config, project_dir, clips[index].path)}
        banners = _leg_banners(clips[index].path) if clips[index].kind == "route" and by_page["leg"] else None
        fill = background_for(config, PAGE_OF_KIND[clips[index].kind])
        target = folder / f"{Path(clips[index].path).stem}_{_key(clips, sections, index, holds, banners, **({"background": fill} if fill else {}))}.mp4"
        try:
            if not target.is_file():
                _compose_one(clips, sections, index, own, holds, target, banners, **({"background": fill} if fill else {}))
            out[index] = replace(clips[index], path=str(target))
        except (OSError, subprocess.SubprocessError, ValueError, KeyError) as error:
            logger.warning("Page layout: %s stays full frame (%s).", Path(clips[index].path).name, error)
    return out
