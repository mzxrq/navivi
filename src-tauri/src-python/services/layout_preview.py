"""One frame of a page as the video would show it, from the editor's unsaved layout: the same ffmpeg graph
(page_compose) and the same banner cards, over the project's own footage and sample figures. Before there is
footage or a photo it draws stand-ins, so a new project previews too."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, Optional

from PIL import Image, ImageDraw

from services.hudtheme import cards, layout, model, render
from services.page_layout import background_for, leg_frame, sections_for
from services.vdoprocessing.videopipeline import page_compose

SIZE = (960, 540)
_WHERE = {"leg": "legs", "stop": "stops", "overview": "overview", "ending": "ending"}
_COUNTERS = {"distance_walked": "0.7 km", "distance_left": "2.0 km", "time_left": "30 分", "route_distance_left": "21.6 km", "route_time_left": "3時間13分", "elevation": "12 m",
             "stop_count": "1", "leg_distance": "1.3 km", "leg_time": "27 分", "next_stop": "Next stop",
             "prev_stop": "Previous stop", "time_elapsed": "12 分", "progress": "45", "heading": "E",
             "heading_degrees": "90", "elevation_points": ""}
_TEXTS = {"place_name": "Place name", "recent_place": "Recent place", "route_script": "The route script reads like this.",
          "attraction_script": "The attraction script reads like this.", "description": "A place description.",
          "photo_credit": "Photo: name"}


def _first_photo(project: Path, config: dict) -> Optional[Path]:
    for wp in config.get("waypoints") or []:
        for image in (wp.get("images") or []) if isinstance(wp, dict) else []:
            if image and (project / str(image)).is_file():
                return project / str(image)
    return None


def _blank_map(out: Path) -> Path:
    """A map with no place on it: land and a few roads, for a leg that has not been rendered."""
    image = Image.new("RGB", SIZE, (232, 229, 221))
    draw = ImageDraw.Draw(image)
    for road, width in (([(-20, 420), (300, 330), (560, 360), (980, 190)], 16), ([(210, -20), (300, 330), (390, 560)], 10),
                        ([(640, -20), (560, 360), (700, 560)], 10), ([(-20, 130), (250, 150), (640, 60), (980, 80)], 6)):
        draw.line(road, fill=(255, 255, 255), width=width, joint="curve")
    image.save(out)
    return out


def _stand_in_photo(out: Path) -> Path:
    """A plain landscape, for a project that has no photo yet."""
    image = Image.new("RGB", SIZE, (170, 206, 232))
    draw = ImageDraw.Draw(image)
    draw.ellipse((690, 70, 790, 170), fill=(250, 236, 180))
    draw.polygon([(-20, 440), (260, 170), (560, 440)], fill=(112, 142, 128))
    draw.polygon([(280, 440), (640, 220), (980, 440)], fill=(88, 120, 108))
    draw.rectangle((0, 430, *SIZE), fill=(132, 160, 112))
    image.save(out)
    return out


def _picture(source: Path, out: Path, size: tuple = SIZE) -> Path:
    """`source` (a picture or the first frame of a video) filling `size`."""
    page_compose._ffmpeg(["-i", str(source), "-vf", "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d" % (*size, *size),
                          "-frames:v", "1", "-update", "1", str(out)])
    return out


def _banners(project: Path, hud: dict, config: dict, page: str, kind: str, photo: Optional[Path], folder: Path) -> list:
    theme_id = model.resolve_theme(hud.get("theme"), [], 0.0)
    if not theme_id:
        return []
    theme = model.load_theme(theme_id, model.is_dark(config.get("settings") or {}), palette=hud.get("palette"))
    entries = layout.merge(theme["layout"], hud.get("layout"))
    names = [n for n in layout.custom_for(entries, _WHERE[page], kind) if entries[n].show]
    values = {"glyph": "1", "prev_glyph": "S", "mode": "walking", "counters": _COUNTERS, "texts": _TEXTS,
              "kind": kind, "photo": model.photo_scene(str(photo)) if photo else None}
    unit = 1080 / (layout.OVERVIEW_HEIGHT if page in ("overview", "ending") else layout.LEG_HEIGHT)
    found = []
    for name in names:
        entry = entries[name]
        scale = unit * entry.scale
        picture = render.render_cards([cards.custom_card(theme, entry, values, style=entry.style)], scale)[0]
        file = folder / f"{name}.png"
        picture.save(file)
        pad = render.PAD * scale
        x, y = layout.place(entry, (picture.width - 2 * pad, picture.height - 2 * pad), (1920, 1080), unit)
        found.append({"name": name, "states": {"0": file.name}, "x": round(x - pad), "y": round(y - pad),
                      "width": picture.width, "height": picture.height})
    return found


def _data_url(file: Path, kind: str) -> Dict[str, Any]:
    return {"success": True, "image": f"data:image/{kind};base64,{base64.b64encode(file.read_bytes()).decode('ascii')}"}


def overlay_picture(project: Path, config: dict, overlay: Dict[str, Any]) -> Dict[str, Any]:
    """A banner or text for the timeline editor, drawn to a PNG in the project: {"path", "width", "height"}, the size in
    px of a 1080-high frame (the file is twice that, so it stays sharp at 4K). Drawn like a layout-editor banner, in the
    project's theme (the first one for a classic project); "text" is the same card without its panel."""
    hud = layout.read(project) or {}
    theme_id = model.resolve_theme(hud.get("theme"), [], 0.0) or model.theme_ids()[0]
    theme = model.load_theme(theme_id, model.is_dark(config.get("settings") or {}), palette=hud.get("palette"))
    spec = {"w": 360, "h": 90, "items": overlay.get("items") or []}
    if overlay.get("kind") == "text":
        spec["decor"] = "<i></i>"  # a decorated banner has no panel, edge or shadow of its own (cards._look)
    entry = layout.merge({"custom_overlay": spec})["custom_overlay"]
    card = cards.custom_card(theme, entry, {})
    unit = 1080 / layout.LEG_HEIGHT
    key = hashlib.sha256(f"{layout.RENDER_VERSION}|{unit}|{card.font}|{card.numbers}|{card.html}".encode("utf-8")).hexdigest()[:16]
    # shortcut: every wording leaves its PNG behind (undo needs the old ones); sweep unreferenced ones if that adds up
    path = project / "assets" / "image" / "overlays" / f"banner_{key}.png"
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(path.name + ".partial.png")
        render.render_cards([card], 2 * unit)[0].save(partial)
        os.replace(partial, path)
    with Image.open(path) as picture:
        width, height = picture.size
    return {"success": True, "path": path.relative_to(project).as_posix(), "width": width // 2, "height": height // 2}


def preview(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{"job_config": path, "page": leg|stop|overview|ending, "layout"?: ..., "hud"?: ..., "kind"?: normal|stopby|closed}: {"image": data URL}.
    With "overlay" instead of a page: `overlay_picture` (the same utility mode, so it never stops a running render)."""
    config_path = Path(str(payload.get("job_config") or ""))
    config = json.loads(config_path.read_text(encoding="utf-8-sig")) if config_path.is_file() else {}
    if isinstance(payload.get("overlay"), dict):
        return overlay_picture(config_path.parent, config, payload["overlay"])
    project, page = config_path.parent, payload.get("page")
    if page not in _WHERE:
        raise ValueError(f"unknown page {page!r}")
    source = payload.get("source")  # the picture a section of this kind is cut from, for choosing its crop
    drawn = {"layout": payload.get("layout") or {}, "waypoints": config.get("waypoints")}
    sections = sections_for(drawn, page) if page in ("leg", "stop") else []
    photo = _first_photo(project, config)
    legs = sorted(project.glob("assets/video/route/02_waypoint_*.mp4"))
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        photo = photo or _stand_in_photo(folder / "stand_in.png")
        shape = leg_frame(drawn, SIZE[1]) or SIZE  # the render makes the map in its section's shape, so the preview does too
        leg = legs[0] if legs else _blank_map(folder / "blank.png")
        sources = {"leg_video": _picture(leg, folder / "leg.png", shape),
                   "pic": _picture(photo, folder / "pic.png")}
        if source in sources:
            return _data_url(sources[source], "png")
        main_kind = "pic" if page == "stop" else "leg_video"
        own = next((s for s in sections if s["kind"] == main_kind), sections[0] if sections else None)
        clip = folder / "clip.mp4"
        page_compose._ffmpeg(["-loop", "1", "-framerate", "10", "-i", str(sources[own["kind"] if own else main_kind]),
                              "-t", "0.2", "-pix_fmt", "yuv420p", str(clip)])
        holds = {s["id"]: str(sources[s["kind"]]) for s in sections if s is not own}
        hud = payload.get("hud")
        banners = _banners(project, hud, config, page, str(payload.get("kind") or "normal"), photo, folder) if isinstance(hud, dict) else []
        out = folder / "page.mp4"
        page_compose._compose_one([SimpleNamespace(path=str(clip))], sections, 0, own, holds, out,
                                  {"banners": banners, "folder": folder, "offset": 0.0} if banners else None,
                                  background=background_for(drawn, page) if sections else None)
        frame = folder / "frame.jpg"
        subprocess.run([page_compose.runtime_paths.ffmpeg_exe() or "ffmpeg", "-y", "-v", "error", "-i", str(out),
                        "-frames:v", "1", "-q:v", "3", "-update", "1", str(frame)], check=True)
        return _data_url(frame, "jpeg")
