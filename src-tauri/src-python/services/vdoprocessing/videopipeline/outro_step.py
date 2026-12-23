# Notes: .agents/pymap/services/vdoprocessing/videopipeline/outro_step.md

from collections import Counter
from pathlib import Path
from typing import Optional, Tuple

from services import render_timings, tuning
from services.config.job_config import JobConfigManager

from .helpers import logger, project_video_dir


def _outro_style(settings: dict) -> str:
    """settings.outro_style, or the scroll for one this version doesn't have ("map" moved to the overview)."""
    style = str(settings.get("outro_style", tuning.DEFAULT_OUTRO_STYLE)).lower()
    return style if style in ("scroll", "grid", "scrapbook") else "scroll"


def _route_frame_size(video_dir: Path) -> Optional[Tuple[int, int]]:
    from services.vdoprocessing.vdoexporter import VideoExporter

    sizes = [VideoExporter._video_size(p) for p in sorted((video_dir / "route").glob("*.mp4"))]
    sizes = [sz for sz in sizes if sz]
    return Counter(sizes).most_common(1)[0][0] if sizes else None


def _edited_heading_sizes(timeline_path: Path) -> dict:
    import json

    try:
        texts = json.loads(timeline_path.read_text(encoding="utf-8")).get("texts") or []
    except (OSError, ValueError):
        return {}
    item = next((x for x in texts if isinstance(x, dict) and x.get("kind") == "outro"), None) or {}
    out = {}
    for line in ("title", "subtitle"):
        size = ((item.get(line) or {}).get("style") or {}).get("font_size")
        if isinstance(size, (int, float)) and not isinstance(size, bool) and size > 0:
            out[f"{line}_size"] = float(size)
    return out


def _timeline_outro_item(timeline_path: Path) -> Optional[dict]:
    """The outro text item as the timeline editor left it; None when there is none."""
    import json

    try:
        texts = json.loads(timeline_path.read_text(encoding="utf-8")).get("texts") or []
    except (OSError, ValueError):
        return None
    return next((x for x in texts if isinstance(x, dict) and x.get("kind") == "outro"), None)


def title_layer(item: dict, size: Tuple[int, int]):
    import subprocess
    import tempfile

    import numpy as np
    from PIL import Image

    from services.vdoprocessing.vdoexporter import VideoExporter, write_caption_ass

    still = {k: v for k, v in item.items() if k not in ("wipe_out", "burned_in", "box")}
    still.update(start=0.0, end=5.0, animation="none")
    w, h = size
    ffmpeg = VideoExporter.resolve_ffmpeg()
    if not ffmpeg:
        return None
    with tempfile.TemporaryDirectory(prefix="navivi_title_") as tmp:
        write_caption_ass([], None, size, Path(tmp) / "t.ass", texts=[still])
        shots = []
        for bg in ("black", "white"):
            # Run inside the temp folder: the filter is given a bare file name (Windows paths break its parser).
            subprocess.run(
                [ffmpeg, "-y", *tuning.ffmpeg_log_args(), "-f", "lavfi", "-i", f"color=c={bg}:s={w}x{h}:d=3:r=10",
                 "-vf", "subtitles=t.ass", "-ss", "2", "-frames:v", "1", f"{bg}.png"],
                cwd=tmp, check=True, capture_output=True,
            )
            shots.append(np.asarray(Image.open(Path(tmp) / f"{bg}.png").convert("RGB"), np.float32))
    black, white = shots
    alpha = np.clip(1 - (white - black).mean(axis=2, keepdims=True) / 255.0, 0, 1)
    rgb = np.clip(black / np.maximum(alpha, 1e-3), 0, 255)
    return Image.fromarray(np.concatenate([rgb, alpha * 255], axis=2).astype(np.uint8), "RGBA")


def _outro_heading(job_config: JobConfigManager) -> dict:
    from .intro_step import intro_heading

    settings = job_config.get("settings", {}) or {}
    heading = intro_heading(job_config)
    for line in ("kicker", "title", "subtitle"):
        heading[f"{line}_style"] = settings.get(f"outro_{line}_style")
    heading["header_height"] = settings.get("outro_header_height")
    heading["header_color"] = settings.get("outro_header_color")
    heading["columns"] = settings.get("outro_scrapbook_columns")  # scrapbook: fixed column count, else the best fit
    heading["seal"] = settings.get("outro_seal_text")  # scrapbook: the red seal's text, else the title's last two kanji
    heading["decor"] = settings.get("outro_decor")  # scrapbook: a drawing behind the photos (outro_decor.draw)
    if settings.get("outro_place_count") is False:  # "16 か所" off in the outro only
        heading["subtitle"] = (job_config.get("video_subtitle", "") or "").strip()
    heading["content_position"] = settings.get("outro_content_position")  # scrapbook: photos 0 = up under the title .. 1 = down
    return heading


def _themed_marker() -> str:
    from services.vdoprocessing.outro_themed import MARKER

    return MARKER


def _themed_outro(config_path: Path, settings: dict, waypoints: list, style: str, brief: Optional[dict]):
    """(theme, screens) when this outro is to be themed, else None; any fault gives today's outro."""
    try:
        from services.vdoprocessing import outro_themed, storyboard

        theme = outro_themed.outro_theme(config_path.parent, settings, waypoints, style)
        if theme is None:
            return None
        if brief is None:  # outro_route_info is off: the screens still show their leg's figures
            try:
                from services.localization.route_brief import load_brief

                brief = load_brief(str(config_path))
            except Exception as exc:
                logger.warning("Outro step: no route figures for the themed outro (%s).", exc)
        board = storyboard.outro()
        screens = outro_themed.themed_screens(
            waypoints, brief, stopbys=board.include_stopby_waypoint, closed=board.include_closed_waypoint)
        return (theme, screens) if screens else None
    except Exception as exc:
        logger.warning("Outro step: could not theme the outro (%s).", exc)
        return None


def outro_text_item(project_config_path: str) -> Optional[dict]:
    from services.vdoprocessing.introclip import DEFAULT_KICKER_STYLE, DEFAULT_SUBTITLE_STYLE, DEFAULT_TITLE_STYLE
    from services.vdoprocessing.outrocard import end_card_seconds, header_height_1080

    config_path = Path(project_config_path)
    if not config_path.exists():
        return None
    job_config = JobConfigManager(config_path)
    settings = job_config.get("settings", {}) or {}
    if not settings.get("enable_outro", tuning.DEFAULT_ENABLE_OUTRO):
        return None
    style_name = _outro_style(settings)
    if style_name not in ("scroll", "scrapbook"):
        return None
    video_dir = project_video_dir(job_config.get("directory_path", config_path.parent))
    if style_name == "scroll" and (video_dir / _themed_marker()).exists():
        return None  # the themed outro draws its own title
    h = _outro_heading(job_config)
    if not (h["title"] or h["subtitle"] or h["kicker"]):
        return None

    def line(which: str, default) -> dict:
        # Smaller than the intro's, as the burned outro title was (OUTRO_HEADING_SCALE), unless the style says a size.
        style = dict(h[f"{which}_style"]) if isinstance(h[f"{which}_style"], dict) else {}
        style.setdefault("font_size", round(default.font_size * tuning.OUTRO_HEADING_SCALE))
        return {"text": h[which], "style": style}

    item = {
        # Still: without its own animation a line takes the intro's pop/rise (line_motion).
        "kind": "outro", "animation": "none", "position": "top", "margin_v": tuning.OUTRO_TEXT_MARGIN_TOP,
        "title": line("title", DEFAULT_TITLE_STYLE), "subtitle": line("subtitle", DEFAULT_SUBTITLE_STYLE),
        "trim_end": end_card_seconds(),
    }
    if h["kicker"]:
        item["kicker"] = line("kicker", DEFAULT_KICKER_STYLE)
    if style_name == "scrapbook":
        # Ink on the paper, in the band the cards leave free (outrocard.SCRAPBOOK_HEADING_*); no box.
        from services.vdoprocessing.outrocard import SCRAPBOOK_HEADING_MARGIN, SCRAPBOOK_HEADING_SIZES

        ink = "#%02X%02X%02X" % tuning.OUTRO_SCRAPBOOK_INK
        for which, size in zip(("title", "subtitle"), SCRAPBOOK_HEADING_SIZES):
            style = dict(h[f"{which}_style"]) if isinstance(h[f"{which}_style"], dict) else {}
            for key, value in (("font_size", size), ("color", ink), ("shadow", 0.0), ("outline_width", 0.0)):
                style.setdefault(key, value)
            item[which] = {"text": h[which], "style": style}
        item["margin_v"] = SCRAPBOOK_HEADING_MARGIN
        item.pop("kicker", None)
        # Drawn into the clip (render_outro_clip), so the logo card's barn door closes over it with the paper.
        item["burned_in"] = True
        return item
    has_route = False
    if settings.get("outro_route_info", tuning.DEFAULT_OUTRO_ROUTE_INFO):
        try:
            from services.localization.route_brief import load_brief

            has_route = bool(load_brief(str(config_path)).get("legs"))
        except Exception as exc:
            logger.info("No route figures for the outro (%s).", exc)
    color = h["header_color"] or "#%02X%02X%02X" % tuning.OUTRO_BG_COLOR
    height = round(float(h["header_height"] or header_height_1080(h, has_route)))
    # `base`: the height the video was laid out with; the export pushes the content by height - base.
    item["box"] = {"color": color, "opacity": 1.0, "fade": tuning.OUTRO_TEXT_BOX_FADE, "height": height, "base": height}
    return item


def outro_brief_heading(config_path: Path, job_config: JobConfigManager, settings: dict, style: str) -> Tuple[Optional[dict], dict]:
    """The route brief (when the outro shows it) and the heading, as the outro clip is drawn from."""
    brief = None
    if settings.get("outro_route_info", tuning.DEFAULT_OUTRO_ROUTE_INFO):
        try:
            from services.localization.route_brief import load_brief

            brief = load_brief(str(config_path))
        except Exception as exc:
            logger.warning("Outro step: no route info (%s) — cards only.", exc)

    heading = _outro_heading(job_config)
    # The scroll's title is a text-track item (outro_text_item), so the timeline editor can change it.
    heading["burn_text"] = style not in ("scroll", "scrapbook")
    heading.update(_edited_heading_sizes(config_path.parent / "timeline.json"))
    return brief, heading


def _outro_inputs(config_path: Path) -> Optional[dict]:
    """What the outro clip is drawn from; None when the project has it switched off."""
    job_config = JobConfigManager(config_path)
    settings = job_config.get("settings", {}) or {}
    # settings.enable_outro: false = no outro clip at all (default on, as before).
    if not settings.get("enable_outro", tuning.DEFAULT_ENABLE_OUTRO):
        return None

    # settings.outro_style: "scroll" (default, tuning.DEFAULT_OUTRO_STYLE) or "grid".
    style = _outro_style(settings)
    video_dir = project_video_dir(job_config.get("directory_path", config_path.parent))
    brief, heading = outro_brief_heading(config_path, job_config, settings, style)
    size = _route_frame_size(Path(video_dir))
    if style == "scrapbook":
        # The title as the timeline styles it, drawn into the paper so the logo doors close over it.
        item = _timeline_outro_item(config_path.parent / "timeline.json") or outro_text_item(str(config_path))
        try:
            heading["title_layer"] = title_layer(item, size or (1920, 1080)) if item else None
        except Exception as exc:
            logger.warning("Outro step: could not draw the title into the scrapbook (%s).", exc)
    return {
        "video_dir": str(video_dir), "waypoints": job_config.get("waypoints", []), "style": style, "size": size,
        "brief": brief, "heading": heading, "settings": settings,
    }


def board_is_current(project_config_path: str) -> bool:
    """True when the next render keeps the photo board it has; any other outro is drawn every time."""
    from services.vdoprocessing.outrocard import scrapbook_is_current

    try:
        config = JobConfigManager(Path(project_config_path))
        clip = Path(project_video_dir(config.get("directory_path", config.config_path.parent))) / tuning.OUTRO_OUTPUT_FILENAME
        if _outro_style(config.get("settings", {}) or {}) != "scrapbook" or not clip.with_suffix(".board.key").exists():
            return False
        made = _outro_inputs(Path(project_config_path))
        if made is None:
            return False
        return scrapbook_is_current(
            clip,
            made["heading"].get("subtitle") or made["heading"]["title"] or "", made["waypoints"], made["brief"],
            made["size"] or (1920, 1080), made["settings"], made["heading"])
    except Exception:
        logger.info("Outro: could not tell whether the photo board is current.", exc_info=True)
        return False


def render_outro_clip(project_config_path: str, force: bool = False) -> Optional[str]:
    config_path = Path(project_config_path)
    if not config_path.exists():
        logger.warning("Outro step: no project config found at %s — skipping.", config_path)
        return None

    from services.vdoprocessing.outrocard import generate_outro_clip

    made = _outro_inputs(config_path)
    if made is None:
        logger.info("Outro step: switched off in the project settings - skipping.")
        return None

    style, project_name = made["style"], JobConfigManager(config_path).get("project_name", "")
    logger.info("Outro step: building %s outro clip for project '%s'.", style, project_name)
    with render_timings.piece("outro", name="outro") as timed:
        outro_path = generate_outro_clip(
            **made, project_name=made["heading"]["title"], force=force,
            themed=_themed_outro(config_path, made["settings"], made["waypoints"], style, made["brief"]),
        )
        if outro_path:
            timed.video(outro_path)

    if outro_path:
        logger.info("Outro step complete: %s", outro_path)
    else:
        logger.info(
            "Outro step: no outro produced (no waypoints with an image, or generation failed)."
        )

    return outro_path
