"""One frame of a page as the video would show it, from the editor's unsaved layout: the same ffmpeg graph
(page_compose) and the same banner cards, over the project's own footage and sample figures."""
from __future__ import annotations

import base64
import json
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, Optional

from PIL import Image

from services.hudtheme import cards, layout, model, render
from services.page_layout import background_for, sections_for
from services.vdoprocessing.videopipeline import page_compose

SIZE = (960, 540)
_WHERE = {"leg": "legs", "stop": "stops", "overview": "overview", "ending": "ending"}
_COUNTERS = {"distance_walked": "0.7 km", "distance_left": "2.0 km", "time_left": "30 min", "elevation": "12 m",
             "stop_count": "1", "leg_distance": "1.3 km", "leg_time": "27 min", "next_stop": "Next stop",
             "prev_stop": "Previous stop", "time_elapsed": "12 min", "progress": "45", "heading": "E",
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


def _picture(source: Optional[Path], out: Path) -> Path:
    """`source` (a picture or the first frame of a video) filling the frame; flat gray without one."""
    inputs = ["-i", str(source)] if source else ["-f", "lavfi", "-i", "color=c=0x8a8f98:s=%dx%d" % SIZE]
    page_compose._ffmpeg([*inputs, "-vf", "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d" % (*SIZE, *SIZE),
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


def preview(payload: Dict[str, Any]) -> Dict[str, Any]:
    """{"job_config": path, "page": leg|stop|overview|ending, "layout"?: ..., "hud"?: ..., "kind"?: normal|stopby|closed}: {"image": data URL}."""
    config_path = Path(str(payload.get("job_config") or ""))
    config = json.loads(config_path.read_text(encoding="utf-8-sig"))
    project, page = config_path.parent, payload.get("page")
    if page not in _WHERE:
        raise ValueError(f"unknown page {page!r}")
    drawn = {"layout": payload.get("layout") or {}, "waypoints": config.get("waypoints")}
    sections = sections_for(drawn, page) if page in ("leg", "stop") else []
    photo = _first_photo(project, config)
    thumbnail = project / "thumbnail.png"
    still = thumbnail if thumbnail.is_file() else None
    legs = sorted(project.glob("assets/video/route/02_waypoint_*.mp4"))
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        sources = {"leg_video": _picture(legs[0] if legs else still, folder / "leg.png"),
                   "pic": _picture(photo or still, folder / "pic.png")}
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
        data = base64.b64encode(frame.read_bytes()).decode("ascii")
    return {"success": True, "image": f"data:image/jpeg;base64,{data}"}
