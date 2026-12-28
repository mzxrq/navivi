# Notes: .agents/pymap/services/vdoprocessing/vdoexporter.md

from dataclasses import replace
from functools import lru_cache
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, List, Optional, Tuple
import uuid

import cv2
import numpy as np
from PIL import Image

from services import runtime_paths, tuning
from services.ffconcat import concat_entry
from services.media_facts import remembered
from services.projectfiles import replace_into
from services.localization.subtitle import SubtitleStyle
from services.localization.caption_box import box_event_text, build_box, text_position_tag
from services.localization.card_clearance import cards_during, clear_margin
from services.localization.text_style import TextStyle, wrap_text
from services.logger.logger import setup_logger
from services.logger.progress import warn_user
from services.vdoprocessing.keyframes import as_clips, volume_filter

if TYPE_CHECKING:
    from services.vdoprocessing.export_pieces import PieceWork

DEFAULT_CAPTION_STYLE = TextStyle(
    font_family="Meiryo",
    font_size=71,
    bold=False,
    shadow=0.0,
    outline_width=9.375,
    background=True,
    background_opacity=0.6,
    margin_v=75,
)
EDITOR_SUBTITLE_STYLE = DEFAULT_CAPTION_STYLE.to_subtitle_style()


def item_animation(item: dict) -> Optional[str]:
    """A text item's own animation; the outro's title is still unless set (mirrors itemAnimation in textStyle.ts)."""
    return item.get("animation") or ("none" if item.get("kind") == "outro" else None)


def caption_subtitle_style(raw: Optional[dict], check_font: bool = True) -> SubtitleStyle:
    style = DEFAULT_CAPTION_STYLE.merged(raw)
    if check_font:
        style = style.with_installed_font(DEFAULT_CAPTION_STYLE.font_family)
    return style.to_subtitle_style()


def subtitle_band_px(frame_h: int, style: SubtitleStyle = EDITOR_SUBTITLE_STYLE, lines: int = 2) -> int:
    if style.alignment not in (1, 2, 3):
        return 0
    units = style.margin_v + lines * style.font_size * 1.25 + 2 * style.outline
    return int(round(units * frame_h / 288))


def _subtitle_display_text(text: str, max_chars_per_line: int = 0) -> str:
    text = wrap_text("\n".join(l.strip() for l in text.strip().splitlines()), max_chars_per_line)
    lines = [line.strip().rstrip("。、").rstrip() or line.strip() for line in text.splitlines()]
    return "\n".join(lines)


def _ass_timestamp(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    h, cs = divmod(cs, 360_000)
    m, cs = divmod(cs, 6_000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_text(text: str) -> str:
    # Braces open override tags and backslashes start escapes; show them as full-width look-alikes.
    return text.replace("\\", "＼").replace("{", "｛").replace("}", "｝").replace("\n", "\\N")


# How many strips a text box's soft edge is drawn in (each one step of the fade).
_BOX_FADE_STEPS = 12
_BOX_FADE_DEFAULT_PX = 56


def _line_margin(line: dict) -> float:
    """A text line's "space above" in 1080-line px (0 when unset or not a number)."""
    v = line.get("margin_top")
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


def _wipe_tag(item: dict, event_start: float, play_w: int) -> str:
    wipe = item.get("wipe_out")
    if not isinstance(wipe, (int, float)) or isinstance(wipe, bool) or wipe <= 0:
        return ""
    box = item.get("box") if isinstance(item.get("box"), dict) else {}
    reach = 1080.0
    if item.get("position") == "top" and isinstance(box.get("height"), (int, float)) and box["height"] > 0:
        fade = box.get("fade", _BOX_FADE_DEFAULT_PX)
        reach = min(1080.0, float(box["height"]) + (float(fade) if isinstance(fade, (int, float)) else _BOX_FADE_DEFAULT_PX))
    end = float(item["end"])
    t0 = max(0, int(round((end - wipe - event_start) * 1000)))
    t1 = max(t0 + 1, int(round((end - event_start) * 1000)))
    return f"{{\\clip(0,0,{play_w},1080)\\t({t0},{t1},\\clip(0,{reach:.0f},{play_w},1080))}}"


def _text_box_events(item: dict, play_w: int) -> list:
    from services.localization.text_style import _bgr, parse_color

    box = item.get("box")
    parsed = parse_color(box.get("color")) if isinstance(box, dict) else None
    try:
        height = min(1080.0, float(box.get("height") or 0)) if parsed else 0.0
    except (TypeError, ValueError):
        return []
    if height <= 0:
        return []
    opacity = box.get("opacity")
    opacity = 1.0 if not isinstance(opacity, (int, float)) or isinstance(opacity, bool) else max(0.0, min(1.0, float(opacity)))
    position = str(item.get("position") or "middle")
    y0 = {"top": 0.0, "bottom": 1080.0 - height}.get(position, (1080.0 - height) / 2)
    when = f"{_ass_timestamp(float(item['start']))},{_ass_timestamp(float(item['end']))}"
    colour = "\\1c&H" + _bgr(parsed[0]) + "&"
    fade_in = box.get("fade_in")
    if isinstance(fade_in, (int, float)) and not isinstance(fade_in, bool) and fade_in > 0:
        colour += f"\\fad({int(round(fade_in * 1000))},0)"  # appears over `fade_in` s (the outro's dissolve)

    def strip(top: float, bottom: float, alpha_opacity: float) -> str:
        alpha = 255 - int(round(alpha_opacity * 255))
        tags = "{\\an7\\pos(0,0)\\bord0\\shad0" + colour + "\\1a&H" + f"{alpha:02X}" + "&\\p1}"
        shape = f"m 0 {top:.1f} l {play_w} {top:.1f} l {play_w} {bottom:.1f} l 0 {bottom:.1f}"
        return f"Dialogue: 0,{when},Text,,0,0,0,,{wipe}{tags}{shape}{{\\p0}}"

    wipe = _wipe_tag(item, float(item["start"]), play_w)

    events = [strip(y0, y0 + height, opacity)]
    try:
        fade = float(box.get("fade", _BOX_FADE_DEFAULT_PX))
    except (TypeError, ValueError):
        fade = _BOX_FADE_DEFAULT_PX
    fade = max(0.0, min(400.0, fade))
    if fade > 0 and position in ("top", "bottom"):
        step = fade / _BOX_FADE_STEPS
        for n in range(_BOX_FADE_STEPS):
            level = opacity * (1.0 - (n + 0.5) / _BOX_FADE_STEPS)  # thinner the further from the box
            if position == "top":
                events.append(strip(y0 + height + n * step, y0 + height + (n + 1) * step, level))
            else:
                events.append(strip(y0 - (n + 1) * step, y0 - n * step, level))
    return events


class _FontResolver:
    """Swaps a style's font for an installed one (cached per family), so libass never substitutes one silently."""

    def __init__(self, check_font: bool):
        self.check_font = check_font
        self.fonts: dict = {}

    def __call__(self, style: TextStyle, fallback: str) -> TextStyle:
        if not self.check_font:
            return style
        if style.font_family not in self.fonts:
            self.fonts[style.font_family] = style.with_installed_font(fallback).font_family
        return replace(style, font_family=self.fonts[style.font_family])


def _cue_events(cues: list, shared: TextStyle, installed: _FontResolver, play_w: int, overlays: Optional[list] = None) -> Tuple[dict, list]:
    """(the caption styles used by name, the Dialogue lines) of the timed captions."""
    styles: dict = {}
    events = []
    for cue in sorted(cues, key=lambda c: float(c["start"])):
        style = installed(shared.merged(cue.get("style")), DEFAULT_CAPTION_STYLE.font_family)
        shown = _subtitle_display_text(str(cue["text"]), style.max_chars_per_line)
        lines = shown.split("\n")
        boxed = style.background and style.background_radius > 0
        box = build_box(style, lines, play_w) if boxed else None
        cards = cards_during(overlays or [], float(cue["start"]), float(cue["end"]))
        if cards:
            block_h = len(lines) * style.font_size * (1 if box else 1.25) + (0.6 * max(style.outline_width, 9.0) if box else 0)
            margin = clear_margin(style.position, style.margin_v, block_h, cards)
            if margin != style.margin_v:
                style = replace(style, margin_v=margin)
                box = build_box(style, lines, play_w) if boxed else None
        name = styles.setdefault((style, box is not None), f"S{len(styles)}")
        when = f"{_ass_timestamp(float(cue['start']))},{_ass_timestamp(float(cue['end']))}"
        if box:
            events.append(f"Dialogue: 0,{when},{name},,0,0,0,,{box_event_text(style, box)}")
        events.append(f"Dialogue: 1,{when},{name},,0,0,0,,{text_position_tag(box) if box else ''}{_ass_text(shown)}")
    return styles, events


def _text_item_events(item: dict, play_w: int, installed: _FontResolver) -> list:
    """The Dialogue lines of one text-track item (an animated title + subtitle, centred), drawn above the captions."""
    from services.vdoprocessing.introclip import (
        DEFAULT_KICKER_STYLE,
        DEFAULT_SUBTITLE_STYLE,
        DEFAULT_TITLE_STYLE,
        TEXT_DEFAULT_MARGIN_PX,
        text_block_center_y,
        title_events,
    )

    events = list(_text_box_events(item, play_w))
    title, subtitle, kicker = item.get("title") or {}, item.get("subtitle") or {}, item.get("kicker") or {}
    title_text, sub_text = str(title.get("text") or ""), str(subtitle.get("text") or "")
    kicker_text = str(kicker.get("text") or "")
    title_style = installed(DEFAULT_TITLE_STYLE.merged(title.get("style")), DEFAULT_TITLE_STYLE.font_family)
    sub_style = installed(DEFAULT_SUBTITLE_STYLE.merged(subtitle.get("style")), DEFAULT_SUBTITLE_STYLE.font_family)
    kicker_style = installed(DEFAULT_KICKER_STYLE.merged(kicker.get("style")), DEFAULT_KICKER_STYLE.font_family)

    def px(key: str) -> float:
        v = item.get(key)
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else TEXT_DEFAULT_MARGIN_PX

    cy = text_block_center_y(
        str(item.get("position") or "middle"), px("margin_v"),
        title_style.font_size, sub_style.font_size, bool(title_text.strip()), bool(sub_text.strip()),
        kicker_size=kicker_style.font_size if kicker_text.strip() else 0,
    )
    align = item.get("align") if item.get("align") in ("left", "right") else "center"
    cx = {"left": px("margin_h"), "right": play_w - px("margin_h")}.get(align, play_w / 2)
    for a, b, text in title_events(
        title_text, sub_text, float(item["start"]), float(item["end"]),
        title_style, sub_style, int(round(cx)), cy, align=align,
        animation=item_animation(item),
        title_motion={"animation": title.get("animation"), "delay": title.get("delay")},
        subtitle_motion={"animation": subtitle.get("animation"), "delay": subtitle.get("delay")},
        kicker=kicker_text, kicker_style=kicker_style,
        kicker_motion={"animation": kicker.get("animation"), "delay": kicker.get("delay")},
        position=str(item.get("position") or "middle"),
        margins=tuple(_line_margin(line) for line in (kicker, title, subtitle)),
    ):
        boxed = title_style.background and not sub_text.strip() and not kicker_text.strip()
        if boxed:
            from services.localization.text_style import _bgr

            alpha = 255 - int(round(title_style.background_opacity * 255))
            text = text.replace("}", f"\\3c&H{_bgr(title_style.background_color)}&\\3a&H{alpha:02X}&}}", 1)
        events.append(
            f"Dialogue: 1,{_ass_timestamp(a)},{_ass_timestamp(b)},{'TextBox' if boxed else 'Text'},,0,0,0,,"
            f"{_wipe_tag(item, a, play_w)}{text}"
        )
    return events


def _ass_document(play_w: int, styles: dict, events: list) -> str:
    """The whole .ass file: script info, the caption styles, the two text styles and the events."""
    return (
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 0\nScaledBorderAndShadow: yes\n"
        # 1080 lines tall, as wide as the frame's aspect, so style px read as 1080p px.
        f"PlayResX: {play_w}\nPlayResY: 1080\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        + "".join(s.to_ass_style_line(n, drawn) + "\n" for (s, drawn), n in styles.items())
        + "Style: Text,Arial,20,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1\n"
        + "Style: TextBox,Arial,20,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,3,0,0,5,0,0,0,1\n"
        + "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        + "".join(e + "\n" for e in events)
    )


def write_caption_ass(
    cues: list, shared_style: Optional[dict], frame_size: Optional[Tuple[int, int]], path: Path,
    check_font: bool = True,
    texts: Optional[list] = None,
    overlays: Optional[list] = None,
) -> Path:
    shared = DEFAULT_CAPTION_STYLE.merged(shared_style)
    w, h = frame_size or (1920, 1080)
    play_w = round(1080 * w / h)
    installed = _FontResolver(check_font)

    styles, events = _cue_events(cues, shared, installed, play_w, overlays)
    # burned_in: already drawn into its clip (the scrapbook outro's title, so the logo doors close over it).
    for item in sorted((x for x in texts or [] if not x.get("burned_in")), key=lambda x: float(x["start"])):
        events.extend(_text_item_events(item, play_w, installed))
    path.write_text(_ass_document(play_w, styles, events), encoding="utf-8")
    return path


def split_card_texts(texts: list) -> Tuple[list, list]:
    cards, rest = [], []
    for item in texts:
        picture = item.get("picture") or {}
        same = picture.get("text") == (item.get("title") or {}).get("text")
        (cards if picture.get("path") and same and Path(picture["path"]).is_file() else rest).append(item)
    return cards, rest


def banner_anim(anim: Optional[str], start: float, x: int, y: int, width: int, height: int, frame_h: int,
                out: Optional[str] = None, end: float = float("inf")) -> Tuple[str, str]:
    came = min(float(tuning.CARD_ANIM_SECONDS), (end - start) / 2)
    beyond = -height if y + height / 2 < frame_h / 2 else frame_h
    fades, moves = [], []
    for how, kind, at, since in ((anim, "in", start, f"t-{start:.3f}"), (out, "out", end - came, f"{end:.3f}-t")):
        if how not in ("fade", "slide"):
            continue
        fades.append(f"fade=t={kind}:st={at:.3f}:d={came:g}:alpha=1")
        if how == "slide":
            moves.append(f"+({beyond}-{y})*max(0,1-({since})/{came:g})")
    return ",".join(fades), f"{x}:'{y}{''.join(moves)}'" if moves else f"{x}:{y}"


def wipe_filter(length: float, came_in: bool, goes_out: bool) -> str:
    """A picture (time 0 = when it appears) uncovered left to right, and covered again right to left at its end; the editor's `wipeShown`."""
    took = min(float(tuning.PLACE_WIPE_SECONDS), length / 2)
    since = [*(["T"] if came_in else []), *([f"{length:.3f}-T"] if goes_out else [])]
    left = "*".join(f"(1-pow(1-clip(({s})/{took:.3f},0,1),3))" for s in since)
    when = "+".join([*([f"lt(t,{took:.3f})"] if came_in else []), *([f"gt(t,{length - took:.3f})"] if goes_out else [])])
    return f"format=gbrap,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*lt(X,W*{left})':enable='{when}'"


def track_card_overlays(tracks: list) -> list:
    """The leg cards of a timeline the pipeline wrote (a track's `cards` + `clip_start`), as the card overlays the editor's manifest has."""
    out, at = [], 0.0
    for track in tracks:
        length = float(track.get("duration") or 0.0)
        for card in track.get("cards") or []:
            states = card.get("states") or {}
            out.append({
                "kind": "card", "frame": [1920, 1080], "path": next(iter(states.values()), ""), "start": at, "end": at + length,
                "x": card.get("x", 0), "y": card.get("y", 0), "width": card.get("width", 0), "height": card.get("height", 0),
                **({"animIn": card["anim"]} if card.get("anim") in ("fade", "slide") else {}),
                "card": {**card, "clipStart": float(track.get("clip_start") or 0.0) + float(track.get("trim_in") or 0.0)},
            })
        at += length
    return out


def card_file(o: dict) -> str:
    from services.vdoprocessing.card_clip import card_clip

    trace_file = Path(o["card"]["trace"])
    trace = json.loads(trace_file.read_text(encoding="utf-8"))["trace"]
    return str(card_clip(o["card"], trace, float(o["end"]) - float(o["start"]), trace_file.parent / ".card_clips"))


def overlay_pictures(overlays: list) -> list:
    found = []
    for o in overlays:
        video = o.get("kind") in ("video", "card")
        try:
            if o.get("kind") == "card":
                o = {**o, "path": card_file(o), "trimIn": 0}
            if video:
                if not VideoExporter._video_size(Path(o["path"])):
                    raise ValueError(f"no video in {o['path']}")
            else:
                with Image.open(o["path"]) as image:
                    image.verify()
        except (OSError, SyntaxError, ValueError, KeyError, IndexError, StopIteration, RuntimeError, Image.DecompressionBombError) as exc:
            logger.warning("overlay skipped: %s", exc)
            warn_user("overlay", Path(str(o.get("path"))).name)
            continue
        found.append({"start": o["start"], "end": o["end"], **({"above": True} if o.get("above") else {}), "picture": {
            "path": o["path"], "x": o["x"], "y": o["y"], "width": o["width"], "height": o["height"],
            "opacity": o.get("opacity", 1), "anim": o.get("animIn"), "animOut": o.get("animOut"),
            **({"trimIn": float(o.get("trimIn", 0))} if video else {})}})
    return found


def _picture_input(item: dict) -> List[str]:
    """The ffmpeg input of one item of `_overlay_graph`; a video ("trimIn") is read only for the part that shows."""
    picture = item["picture"]
    if "trimIn" not in picture:
        return ["-i", picture["path"]]
    length = float(item["end"]) - float(item["start"])
    return ["-ss", f"{picture['trimIn']:.3f}", "-t", f"{length:.3f}", "-i", picture["path"]]


def logo_overlay(logo: dict, frame_w: int, frame_h: int) -> Tuple[int, str]:
    """(width in px, overlay position) of the project's logo {"corner", "size": percent of the frame's width}."""
    try:
        size = min(25.0, max(3.0, float(logo.get("size", 8))))
    except (TypeError, ValueError):
        size = 8.0
    m = round(tuning.LOGO_MARGIN_PX * frame_h / 1080)
    places = {"top-left": f"{m}:{m}", "top-right": f"W-w-{m}:{m}",
              "bottom-left": f"{m}:H-h-{m}", "bottom-right": f"W-w-{m}:H-h-{m}"}
    return round(frame_w * size / 100), places.get(logo.get("corner"), places["top-right"])


def _usable_logo(logo) -> Optional[dict]:
    """`logo` when its picture can be read; otherwise None, with a warning when one was asked for."""
    if not isinstance(logo, dict) or not logo.get("file"):
        return None
    try:
        with Image.open(logo["file"]) as image:
            image.verify()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        logger.warning("logo skipped: %s", exc)
        warn_user("logo", Path(str(logo["file"])).name)
        return None
    return logo


def _logo_chain(video: str, index: int, logo: dict, frame: Tuple[int, int]) -> str:
    """Filters laying input `index` (the logo) over `video`, giving [v]. A tall logo is held inside the frame."""
    width, place = logo_overlay(logo, *frame)
    room = frame[1] - 2 * round(tuning.LOGO_MARGIN_PX * frame[1] / 1080)
    return (f"[{index}:v]format=rgba,scale={width}:{room}:force_original_aspect_ratio=decrease[logo];"
            f"[{video}][logo]overlay={place}[v]")


def _overlay_graph(pictures: list, factor: float, subtitle_filter: str, video: str = "0:v", first: int = 1) -> str:
    chains, last = [], video
    captioned = False
    for i, item in enumerate(pictures, start=first):
        if item.get("above") and not captioned:
            chains.append(f"[{last}]{subtitle_filter}[captions]")
            last, captioned = "captions", True
        picture, start = item["picture"], float(item["start"])
        width, height = max(1, round(picture["width"] * factor)), max(1, round(picture["height"] * factor))
        fade, place = banner_anim(picture.get("anim"), start, round(picture["x"] * factor), round(picture["y"] * factor),
                                  width, height, round(1080 * factor), picture.get("animOut"), float(item["end"]))
        opacity = float(picture.get("opacity", 1))
        see_through = f"format=rgba,colorchannelmixer=aa={opacity:g}," if opacity < 1 else ""
        if "trimIn" in picture:
            parts = [f"setpts=PTS-STARTPTS+{start:.3f}/TB", "format=rgba",
                     *([f"colorchannelmixer=aa={opacity:g}"] if opacity < 1 else []), *([fade] if fade else []),
                     f"scale={width}:{height}"]
            chains.append(f"[{i}:v]{','.join(parts)}[c{i}]")
            # [HACK] no eof_action=pass: stitched frames sit off the round times, so its last frame must hold until `end`
            ending = ""
        elif "wipe" in (picture.get("anim"), picture.get("animOut")):
            length = float(item["end"]) - start
            chains.append(f"[{i}:v]format=rgba,{see_through}scale={width}:{height},loop=loop=-1:size=1,trim=duration={length:.3f},"
                          f"{wipe_filter(length, picture.get('anim') == 'wipe', picture.get('animOut') == 'wipe')},setpts=PTS+{start:.3f}/TB[c{i}]")
            ending = ""
        else:
            chains.append(f"[{i}:v]{see_through}{'format=rgba,loop=loop=-1:size=1,' + fade + ',' if fade else ''}scale={width}:{height}[c{i}]")
            ending = "shortest=1:" if fade else ""  # the looped picture never ends by itself
        chains.append(f"[{last}][c{i}]overlay={place}:{ending}"
                      f"enable='gte(t,{start:.3f})*lt(t,{float(item['end']):.3f})'[v{i}]")
        last = f"v{i}"
    chains.append(f"[{last}]{'null' if captioned else subtitle_filter}[v]")
    return ";".join(chains)


def _graph_args(graph: str, tmp_dir: Path) -> List[str]:
    """The filters for FFmpeg; from a file when they are too long for a Windows command."""
    if len(graph) < 8000:
        return ["-filter_complex", graph]
    file = tmp_dir / f"filters_{uuid.uuid4().hex}.txt"
    file.write_text(graph, encoding="utf-8")
    return ["-/filter_complex", str(file)]


def _probe(path: Path, stream: str, entries: str) -> str:
    """What ffprobe says of a stream, asked once for each state of the file; "" when it can't be read."""
    try:
        stat = os.stat(path)
    except OSError:
        return ""
    return _probed(str(path), stream, entries, stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=1024)
def _probed(path: str, stream: str, entries: str, _mtime: int, _size: int) -> str:
    try:
        return subprocess.run(
            [runtime_paths.ffprobe_exe() or "ffprobe", "-v", "error", "-select_streams", stream,
             "-show_entries", f"stream={entries}", "-of", "default=nk=1:nw=1", path],
            capture_output=True, encoding="utf-8", errors="replace",
        ).stdout
    except OSError:
        return ""


def _burn_graph(
    pictures: Optional[list], logo: Optional[dict], subtitle_filter: str, size: Tuple[int, int], video: str = "0:v", first: int = 1,
) -> Tuple[List[str], str]:
    """(inputs from number `first` on, filters from [video] to [v]) that draw the pictures, the captions and the logo."""
    inputs = [arg for item in pictures or [] for arg in _picture_input(item)]
    graph = (_overlay_graph(pictures, size[1] / 1080, subtitle_filter, *(() if (video, first) == ("0:v", 1) else (video, first)))
             if pictures else f"[{video}]{subtitle_filter}[v]")
    if logo:
        inputs += ["-i", str(logo["file"])]
        graph = graph[: -len("[v]")] + "[captioned];" + _logo_chain("captioned", len(pictures or []) + first, logo, size)
    return inputs, graph


def _transition_graph(
    before: str, clip: str, size: Tuple[int, int], fps: float, d: float, kind: Optional[str], out: str = "v",
) -> str:
    """The last picture of [before] leaving over the first `d` seconds of [clip]."""
    width, height = size
    norm = (
        f"fps={fps:.3f},scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p"
    )
    if kind == "black":
        join = (
            f"[a]fade=t=out:st=0:d={d / 2:.3f}[out];[b]fade=t=in:st={d / 2:.3f}:d={d / 2:.3f}[in];"
            f"[in][out]overlay=enable='lt(t,{d / 2:.3f})':eof_action=pass,format=yuv420p[{out}]"
        )
    else:
        join = f"[a][b]xfade=transition={_XFADES.get(kind, 'fade')}:duration={d:.3f}:offset=0[{out}]"
    return (
        f"[{before}]reverse,trim=end_frame=1,setpts=PTS-STARTPTS,{norm},tpad=stop_mode=clone:stop_duration={d:.3f}[a];"
        f"[{clip}]{norm}[b];{join}"
    )


def _run_with_progress(
    cmd: List[str], input_path: str, on_progress: Callable[[float], None]
) -> subprocess.CompletedProcess:
    """Runs an ffmpeg command, calling on_progress(0..1) from ffmpeg's -progress output."""
    from services.tts.ttsengine import FFmpegManager

    try:
        total = FFmpegManager.get_media_duration(input_path)
    except (RuntimeError, OSError):
        total = 0.0
    # -progress goes before the output path; stderr goes to a file so an unread pipe can't stall ffmpeg.
    cmd = [c for c in cmd[:-1] if c != "-stats"] + ["-progress", "pipe:1", "-nostats", cmd[-1]]
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as err:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, encoding="utf-8", errors="replace")
        for line in proc.stdout:
            key, _, value = line.strip().partition("=")
            if key == "out_time_us" and total > 0 and value.isdigit():
                on_progress(min(1.0, int(value) / 1e6 / total))
        proc.wait()
        err.seek(0)
        return subprocess.CompletedProcess(cmd, proc.returncode, "", err.read())

logger = setup_logger("VideoExporter")

_STDERR_TAIL_BYTES = 4000

_REPLACE_RETRY_ATTEMPTS = 5
_REPLACE_RETRY_DELAY_SECONDS = 0.5


def filter_path(path) -> str:
    return str(Path(path).resolve()).replace("\\", "/").replace(":", r"\:").replace("'", "'" + "\\" * 3 + "''")


def sweep_stale_temp_files(directory, recursive: bool = False, min_age_seconds: float = 600) -> int:
    d = Path(directory)
    if not d.is_dir():
        return 0
    cutoff = time.time() - min_age_seconds
    removed = 0
    for p in (d.rglob(".*.tmp.*") if recursive else d.glob(".*.tmp.*")):
        try:
            if p.is_file() and p.stat().st_mtime < cutoff:
                p.unlink()
                removed += 1
        except OSError:
            pass
    if removed:
        logger.info("Removed %d leftover temp file(s) from %s", removed, d)
    return removed


def _replace_with_retry(src: str, dst: str) -> None:
    for attempt in range(_REPLACE_RETRY_ATTEMPTS):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == _REPLACE_RETRY_ATTEMPTS - 1:
                raise
            logger.warning(
                "Replacing '%s' was denied (attempt %d/%d) — likely still "
                "open in another program (a preview/player/antivirus scan). "
                "Retrying shortly.",
                dst, attempt + 1, _REPLACE_RETRY_ATTEMPTS,
            )
            time.sleep(_REPLACE_RETRY_DELAY_SECONDS)


_TIMESCALE = 15360
_XFADES = {"slide": "revealleft", "wipe": "wiperight"}


class VideoExporter:
    def __init__(self, output_path: str, width: int, height: int, fps: int):
        self.width = width
        self.height = height
        self.fps = fps
        self.output_path = output_path
        self._temp_path = self._make_temp_path(output_path)
        self.proc = self._open_ffmpeg_writer(self._temp_path)
        self._fallback_path = None
        self._fallback_writer = None
        self.frames_written = 0

        if self.proc is None:
            self._fallback_path = tempfile.mktemp(suffix=".avi")
            self._fallback_writer = cv2.VideoWriter(
                self._fallback_path,
                cv2.VideoWriter.fourcc(*"XVID"),
                self.fps,
                (self.width, self.height),
            )
            if not self._fallback_writer.isOpened():
                raise RuntimeError(
                    "Neither ffmpeg nor OpenCV VideoWriter is available."
                )

    @staticmethod
    def _make_temp_path(output_path: str) -> str:
        out_path = Path(output_path)
        sweep_stale_temp_files(out_path.parent)
        return str(
            out_path.with_name(f".{out_path.stem}.{uuid.uuid4().hex[:8]}.tmp{out_path.suffix}")
        )

    @staticmethod
    def resolve_ffmpeg() -> Optional[str]:
        return runtime_paths.ffmpeg_exe()

    @staticmethod
    def _require_ffmpeg() -> str:
        """The FFmpeg binary's path; raises when there is none."""
        ffmpeg_cmd = VideoExporter.resolve_ffmpeg()
        if not ffmpeg_cmd:
            raise RuntimeError("FFmpeg binary not found.")
        return ffmpeg_cmd

    def _open_ffmpeg_writer(self, output_path: str) -> Optional[subprocess.Popen]:
        ffmpeg_cmd = self.resolve_ffmpeg()
        if ffmpeg_cmd is None:
            return None

        cmd = [
            ffmpeg_cmd,
            "-y", *tuning.ffmpeg_pipe_log_args(),
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{self.width}x{self.height}",
            "-r",
            str(self.fps),
            "-i",
            "-",
            "-an",
            "-vcodec",
            "libx264",
            *tuning.ffmpeg_thread_args(),
            "-crf",
            "18",
            "-preset",
            "fast",
            "-pix_fmt",
            "yuv420p",
            output_path,
        ]
        return subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            bufsize=0,
        )

    def write(self, frame: np.ndarray) -> None:
        self.frames_written += 1
        if self.proc is not None and self.proc.stdin:
            try:
                self.proc.stdin.write(frame.tobytes())
            except (BrokenPipeError, OSError) as exc:
                _, stderr_bytes = self.proc.communicate()
                stderr_text = self._decode_tail(stderr_bytes)
                logger.error(
                    "FFmpeg pipe broke mid-render for '%s': %s\n%s",
                    self.output_path,
                    exc,
                    stderr_text,
                )
                self.proc = None  # stop trying to write to a dead process
                Path(self._temp_path).unlink(missing_ok=True)
                raise RuntimeError(
                    f"FFmpeg process died mid-render while writing '{self.output_path}': "
                    f"{exc}\n--- ffmpeg stderr (tail) ---\n{stderr_text}"
                ) from exc
        elif self._fallback_writer:
            self._fallback_writer.write(frame)
        else:
            raise RuntimeError(
                "No active video writer available (ffmpeg died and no OpenCV fallback configured)."
            )

    def _finish_ffmpeg_output(self, output_path: str) -> str:
        """Closes ffmpeg's input, checks it succeeded, and renames the finished temp file onto `output_path`."""
        if self.proc.stdin:
            try:
                self.proc.stdin.close()
            except (BrokenPipeError, OSError):
                pass  # already dead; communicate() below still reaps it safely
            self.proc.stdin = None  # on Linux communicate() raises if it flushes a closed pipe

        _, stderr_bytes = self.proc.communicate()

        if self.proc.returncode != 0:
            stderr_text = self._decode_tail(stderr_bytes)
            logger.error(
                "FFmpeg exited %d while producing '%s'\n%s",
                self.proc.returncode,
                output_path,
                stderr_text,
            )
            Path(self._temp_path).unlink(missing_ok=True)
            raise RuntimeError(
                f"FFmpeg failed (exit {self.proc.returncode}) while producing "
                f"'{output_path}'.\n--- ffmpeg stderr (tail) ---\n{stderr_text}"
            )
        try:
            _replace_with_retry(self._temp_path, output_path)
        except OSError:
            Path(self._temp_path).unlink(missing_ok=True)
            raise
        return output_path

    def _finish_fallback_output(self, output_path: str) -> str:
        """Finishes the OpenCV fallback writer: H.264 when the output is an .mp4 and it can be re-encoded, else an .avi."""
        if self._fallback_writer:
            self._fallback_writer.release()

        if output_path.lower().endswith(".mp4") and self._fallback_path:
            temp_mp4 = self._temp_path
            if self._reencode_to_h264(self._fallback_path, temp_mp4):
                _replace_with_retry(temp_mp4, output_path)
                if os.path.exists(self._fallback_path):
                    os.remove(self._fallback_path)
                return output_path
            Path(temp_mp4).unlink(missing_ok=True)

        avi_path = str(Path(output_path).with_suffix(".avi"))
        if self._fallback_path:
            _replace_with_retry(self._fallback_path, avi_path)
        return avi_path

    def release(self, output_path: str) -> str:
        if self.proc is not None:
            return self._finish_ffmpeg_output(output_path)
        return self._finish_fallback_output(output_path)

    @staticmethod
    def _decode_tail(stderr_bytes: Optional[bytes]) -> str:
        """Small helper: safely decode + truncate ffmpeg's stderr for logging."""
        if not stderr_bytes:
            return "(no stderr captured)"
        return stderr_bytes[-_STDERR_TAIL_BYTES:].decode("utf-8", errors="replace")

    @staticmethod
    def _reencode_to_h264(src: str, dst: str) -> bool:
        ffmpeg_cmd = VideoExporter.resolve_ffmpeg()
        if ffmpeg_cmd is None:
            return False
        try:
            r = subprocess.run(
                [
                    ffmpeg_cmd,
                    "-y", *tuning.ffmpeg_log_args(),
                    "-i",
                    src,
                    "-vcodec",
                    "libx264",
                    *tuning.ffmpeg_thread_args(),
                    "-crf",
                    "18",
                    "-preset",
                    "fast",
                    "-pix_fmt",
                    "yuv420p",
                    dst,
                ],
                capture_output=True,
            )
            if r.returncode != 0:
                logger.error(
                    "H.264 re-encode failed for '%s' -> '%s': %s",
                    src,
                    dst,
                    VideoExporter._decode_tail(r.stderr),
                )
            return r.returncode == 0
        except FileNotFoundError:
            return False

    @staticmethod
    def _content_shift_filter(shift_1080: float, size: Optional[Tuple[int, int]]) -> str:
        if not size or abs(shift_1080) < 0.5:
            return ""
        w, h = size
        d = int(round(abs(shift_1080) * h / 1080))
        d = min(d, h - 2)
        if d <= 0:
            return ""
        r, g, b = tuning.OUTRO_BG_COLOR
        bg = f"0x{r:02x}{g:02x}{b:02x}"
        if shift_1080 > 0:
            return f"pad={w}:{h + d}:0:{d}:color={bg},crop={w}:{h}:0:0"
        return f"crop={w}:{h - d}:0:{d},pad={w}:{h}:0:0:color={bg}"

    @staticmethod
    def _hold_extra_seconds(
        index: int, video_path: Path, audio_path: Optional[str], has_audio: bool, audio_offset: float,
        duration: Optional[float], trim_in: float, trim_out: Optional[float], end_hold: float,
        speed: float = 1.0,
    ) -> float:
        hold_extra = 0.0
        if has_audio or duration:
            try:
                from services.tts.ttsengine import FFmpegManager

                if duration:
                    needed = duration
                else:
                    needed = (
                        max(0.0, audio_offset)
                        + FFmpegManager.get_media_duration(str(audio_path))
                        + tuning.AUDIO_END_HOLD_SECONDS
                    )
                video_len = FFmpegManager.get_media_duration(str(video_path))
                if trim_out is not None or trim_in > 0:
                    video_len = min(video_len, trim_out if trim_out is not None else video_len) - trim_in
                video_len /= speed
                hold_extra = needed - video_len
            except (RuntimeError, OSError) as exc:
                logger.warning("concat_from_timeline: could not probe track %d for its audio end: %s", index, exc)
            if hold_extra < 0.05:
                hold_extra = 0.0
        if end_hold and not duration:
            hold_extra += end_hold
        return hold_extra

    @staticmethod
    def _fade_out_timing(
        index: int, video_path: Path, duration: Optional[float], trim_in: float, trim_out: Optional[float],
        hold_extra: float, fade_out: float, speed: float = 1.0,
    ) -> Tuple[Optional[float], float]:
        fade_start = None
        if fade_out > 0:
            try:
                from services.tts.ttsengine import FFmpegManager

                length = duration or (
                    (min(FFmpegManager.get_media_duration(str(video_path)), trim_out or float("inf")) - trim_in) / speed + hold_extra
                )
                fade_out = min(fade_out, length / 2.0)
                fade_start = max(0.0, length - fade_out)
            except (RuntimeError, OSError) as exc:
                logger.warning("concat_from_timeline: no fade-out on track %d: %s", index, exc)
        return fade_start, fade_out

    @staticmethod
    def _is_full_range(path: Path) -> bool:
        return any(v == "pc" or v.startswith("yuvj") for v in _probe(path, "v:0", "pix_fmt,color_range").split())

    @staticmethod
    def _first_codec(path: Path, stream: str) -> str:
        """Codec of the first "v" or "a" stream; "" when the file has none or can't be probed."""
        return _probe(path, f"{stream}:0", "codec_name").strip()

    @staticmethod
    def _segment_video_filters(
        index: int, video_path: Path, target_size: Optional[Tuple[int, int]], target_fps: Optional[float],
        content_shift: float, hold_extra: float, fade_start: Optional[float], fade_out: float, blank: bool = False,
    ) -> List[str]:
        """The video filters that give one segment the shared picture size and frame rate, hold and fade."""
        filters: List[str] = []
        # ...and the same color range: a full-range segment among limited ones shifts color after the stream copy.
        if VideoExporter._is_full_range(video_path):
            filters.append("scale=in_range=full:out_range=limited,format=yuv420p")
            logger.info("Track %d: full color range converted to limited.", index)
        if target_size:
            size = VideoExporter._video_size(video_path)
            if size and size != target_size:
                tw, th = target_size
                filters.append(
                    f"scale={tw}:{th}:force_original_aspect_ratio=decrease,"
                    f"pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2,setsar=1"
                )
                logger.info("Track %d: %s scaled to %dx%d.", index, f"{size[0]}x{size[1]}", tw, th)
        # The outro's content pushed down (up) by its title box's height change, in 1080-line px.
        shift = VideoExporter._content_shift_filter(content_shift, target_size or VideoExporter._video_size(video_path))
        if shift:
            filters.append(shift)
        if blank:
            filters.append("drawbox=color=black:t=fill")
        if target_fps:
            clip_fps = VideoExporter._video_fps(video_path)
            if clip_fps and abs(clip_fps - target_fps) > 0.01:
                filters.append(f"fps={target_fps:g}")
                logger.info("Track %d: %.3g fps converted to %g fps.", index, clip_fps, target_fps)
        if hold_extra:
            logger.info("Track %d: holding its last frame %.2fs so the video lasts as long as its audio.", index, hold_extra)
            filters.append(f"tpad=stop_mode=clone:stop_duration={hold_extra:.3f}")
        if fade_start is not None:
            filters.append(f"fade=t=out:st={fade_start:.3f}:d={fade_out:.3f}")
        return filters

    @staticmethod
    def _segment_input_args(
        video_path: Path, audio_path: Optional[str], has_audio: bool, trim_in: float, trim_out: Optional[float],
        extra_audio: Optional[str], extra: bool, more: Optional[List[str]] = None,
    ) -> List[str]:
        """The inputs (picture, narration or silence, the footage's own sound) and stream maps of one segment."""
        cmd: List[str] = []
        if trim_in > 0.01:
            cmd += ["-ss", f"{trim_in:.3f}"]
        if trim_out is not None:
            cmd += ["-t", f"{max(0.1, trim_out - trim_in):.3f}"]
        cmd += ["-i", str(video_path)]
        if has_audio:
            cmd += ["-i", str(Path(audio_path).resolve())]
        else:
            cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
        if extra:
            # The footage's sound is cut like its picture, so it stays in sync and stops on a held frame.
            if trim_in > 0.01:
                cmd += ["-ss", f"{trim_in:.3f}"]
            if trim_out is not None:
                cmd += ["-t", f"{max(0.1, trim_out - trim_in):.3f}"]
            cmd += ["-i", str(Path(extra_audio).resolve())]
        cmd += [*(more or []), "-map", "0:v:0" if more is None else "[v]"]
        return cmd if extra else [*cmd, "-map", "1:a:0"]

    @staticmethod
    def _tempo_filters(speed: float) -> str:
        """atempo stages (each limited to 0.5-2) that change the footage's sound to `speed`; empty at 1."""
        stages = []
        while speed > 2.0 + 1e-6 or speed < 0.5 - 1e-6:
            step = 2.0 if speed > 1 else 0.5
            stages.append(step)
            speed /= step
        if abs(speed - 1.0) > 1e-6:
            stages.append(speed)
        return "".join(f"atempo={x:.4f}," for x in stages)

    @staticmethod
    def _segment_audio_args(
        has_audio: bool, audio_offset: float, volume: float, muted: bool, fade_start: Optional[float],
        fade_out: float, extra: bool, extra_volume: float, speed: float = 1.0,
    ) -> List[str]:
        audio_filters = []
        if has_audio and audio_offset > 0.01:
            delay_ms = int(round(audio_offset * 1000))
            audio_filters.append(f"adelay={delay_ms}|{delay_ms}")
        if has_audio and (muted or abs(volume - 1.0) > 0.01):
            audio_filters.append(f"volume={0.0 if muted else max(0.0, volume):.3f}")
        if has_audio:
            audio_filters.append("apad")
        audio_fade = f",afade=t=out:st={fade_start:.3f}:d={fade_out:.3f}" if fade_start is not None else ""
        if has_audio and audio_fade and not extra:
            audio_filters.append(audio_fade[1:])
        if extra:
            # Narration (or silence) plus the footage's own sound, mixed under it.
            voice_chain = ",".join(audio_filters) if audio_filters else "anull"
            return [
                "-filter_complex",
                f"[1:a]{voice_chain}[v];[2:a]{VideoExporter._tempo_filters(speed)}volume={max(0.0, extra_volume):.3f}[e];"
                f"[v][e]amix=inputs=2:duration=longest:normalize=0,apad{audio_fade}[a]",
                "-map", "[a]",
            ]
        return ["-af", ",".join(audio_filters)] if audio_filters else []

    @staticmethod
    def _mux_track_for_concat(
        ffmpeg_cmd: str, video_path: Path, audio_path: Optional[str], tmp_dir: Path, index: int,
        audio_offset: float = 0.0, target_size: Optional[Tuple[int, int]] = None,
        target_fps: Optional[float] = None,
        trim_in: float = 0.0, trim_out: Optional[float] = None,
        volume: float = 1.0, muted: bool = False,
        extra_audio: Optional[str] = None, extra_volume: float = 0.5,
        duration: Optional[float] = None,
        end_hold: float = 0.0, fade_out: float = 0.0, content_shift: float = 0.0,
        speed: float = 1.0, blank: bool = False, over: Optional["PieceWork"] = None,
    ) -> Path:
        has_audio = bool(audio_path and Path(audio_path).exists())
        if audio_path and not has_audio:
            warn_user("voice", Path(audio_path).name)
        tmp_out = tmp_dir / f"seg_{index:04d}{video_path.suffix or '.mp4'}"

        hold_extra = VideoExporter._hold_extra_seconds(
            index, video_path, audio_path, has_audio, audio_offset, duration, trim_in, trim_out, end_hold, speed
        )
        fade_start, fade_out = VideoExporter._fade_out_timing(
            index, video_path, duration, trim_in, trim_out, hold_extra, fade_out, speed
        )
        filters = VideoExporter._segment_video_filters(
            index, video_path, target_size, target_fps, content_shift, hold_extra, fade_start, fade_out, blank
        )
        if speed != 1.0:
            filters.insert(0, f"setpts=PTS/{speed:.4f}")

        extra = bool(extra_audio and Path(extra_audio).exists() and extra_volume > 0.001
                     and VideoExporter._first_codec(Path(extra_audio), "a"))
        cmd = [ffmpeg_cmd, "-y", *tuning.ffmpeg_log_args()]
        more = graph = None
        if over:
            more, graph = over.graph(filters, 3 if extra else 2)
            cmd += ["-reinit_filter", "0"]
        cmd += VideoExporter._segment_input_args(video_path, audio_path, has_audio, trim_in, trim_out, extra_audio, extra, more)
        # The join is a stream copy, so camera footage in HEVC etc. has to become H.264 here.
        foreign = VideoExporter._first_codec(video_path, "v") not in ("", "h264")
        if over:
            cmd += ["-filter_complex", graph, *tuning.export_encode_args(), *tuning.ffmpeg_thread_args()]
        elif filters or foreign or trim_in > 0.01 or trim_out is not None or speed != 1.0:
            if filters:
                cmd += ["-vf", ",".join(filters)]
            cmd += [
                "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p",
            ]
            if any("out_range=limited" in f for f in filters):
                cmd += ["-color_range", "tv"]
        else:
            cmd += ["-c:v", "copy"]
        cmd += ["-c:a", "aac", "-ar", "44100", "-ac", "2"]
        cmd += VideoExporter._segment_audio_args(
            has_audio, audio_offset, volume, muted, fade_start, fade_out, extra, extra_volume, speed
        )
        if duration:
            cmd += ["-t", f"{duration:.3f}"]
        cmd += ["-shortest", "-video_track_timescale", str(_TIMESCALE)]
        if over:
            return over.make(cmd, index)
        cmd.append(str(tmp_out))

        result = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
        if result.returncode != 0 or not tmp_out.exists():
            raise RuntimeError(
                f"Export failed: could not add the sound to clip {index + 1} ('{Path(video_path).name}'): "
                f"{result.stderr.strip()[-400:]}"
            )
        return tmp_out

    @staticmethod
    def _video_fps(path: Path) -> Optional[float]:
        cap = cv2.VideoCapture(str(path))
        try:
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        finally:
            cap.release()
        return fps if fps > 0 else None

    @staticmethod
    def _video_size(path: Path) -> Optional[Tuple[int, int]]:
        size = remembered("size", path, lambda: VideoExporter._measured_size(path))
        return tuple(size) if size else None

    @staticmethod
    def _measured_size(path: Path) -> Optional[Tuple[int, int]]:
        cap = cv2.VideoCapture(str(path))
        try:
            w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        finally:
            cap.release()
        return (w, h) if w > 0 and h > 0 else None

    @staticmethod
    def _timeline_size(timeline_data: dict, tracks: list) -> Optional[Tuple[int, int]]:
        res = timeline_data.get("resolution")
        size = None
        if isinstance(res, dict) and int(res.get("width") or 0) > 0 and int(res.get("height") or 0) > 0:
            size = int(res["width"]), int(res["height"])
        else:
            sizes = [VideoExporter._video_size(Path(t["file_path"])) for t in tracks]
            sizes = [sz for sz in sizes if sz]
            size = max(set(sizes), key=sizes.count) if sizes else None
        try:
            height = int(timeline_data.get("export_height") or 0)
        except (TypeError, ValueError):
            height = 0
        if 0 < height <= 4320:
            base_w, base_h = size or (16, 9)
            width = round(height * base_w / base_h)
            return width + width % 2, height + height % 2
        return size

    @staticmethod
    def _timeline_fps(timeline_data: dict) -> float:
        """The frame rate of the finished video: the timeline's own, 30 when it says none (or nonsense)."""
        try:
            fps = float(timeline_data.get("fps") or 30)
        except (TypeError, ValueError):
            return 30.0
        return fps if 1.0 <= fps <= 120.0 else 30.0

    @staticmethod
    def _transition_into(
        ffmpeg_cmd: str, before: Path, clip: Path, seconds: float, kind: Optional[str], tmp_dir: Path, index: int,
        target_fps: Optional[float] = None,
    ) -> Optional[Path]:
        """`clip` with the last picture of `before` leaving over its start; None is a hard cut."""
        from services.tts.ttsengine import FFmpegManager

        try:
            d = min(float(seconds), FFmpegManager.get_media_duration(str(clip)) / 2.0)
        except (RuntimeError, OSError) as exc:
            logger.warning("transition: could not probe '%s': %s", clip, exc)
            return None
        size = VideoExporter._video_size(clip)
        if not size or d < 0.1:
            return None
        graph = _transition_graph("0:v", "1:v", size, target_fps or VideoExporter._video_fps(clip) or 30.0, d, kind)
        out = tmp_dir / f"seg_{index:04d}_in.mp4"
        cmd = [
            ffmpeg_cmd, "-y", *tuning.ffmpeg_log_args(), "-sseof", "-0.5", "-i", str(before), "-i", str(clip),
            "-filter_complex", graph, "-map", "[v]", "-map", "1:a",
            "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            *tuning.ffmpeg_thread_args(),
            "-c:a", "copy", "-video_track_timescale", str(_TIMESCALE), str(out),
        ]
        result = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
        if result.returncode != 0 or not out.exists():
            logger.warning("transition failed, cutting instead: %s", result.stderr[-400:])
            return None
        return out

    @staticmethod
    def _check_clips_exist(tracks: list) -> None:
        for track in tracks:
            clip_path = Path(track["file_path"]).resolve()
            if not clip_path.exists():
                raise FileNotFoundError(
                    f"Missing atomic clip! Cannot compile video because this file is missing: {clip_path}"
                )

    @staticmethod
    def _remove_stale_temp_folders(output_dir: Path) -> None:
        """A cancelled export (process tree killed) never reaches its cleanup; old leftovers go here."""
        for old in [*Path(tempfile.gettempdir()).glob("navivi_concat_*"), *output_dir.glob(".navivi_concat_*")]:
            try:
                if time.time() - old.stat().st_mtime > 6 * 3600:
                    shutil.rmtree(old, ignore_errors=True)
            except OSError:
                pass

    @staticmethod
    def _mux_one(
        ffmpeg_cmd: str, tracks: list, i: int, tmp_dir: Path, target_size: Optional[Tuple[int, int]], target_fps: float,
        over: Optional["PieceWork"] = None,
    ) -> Path:
        track = tracks[i]
        return VideoExporter._mux_track_for_concat(
            ffmpeg_cmd, Path(track["file_path"]).resolve(), track.get("audio_path"), tmp_dir, i,
            audio_offset=float(track.get("audio_offset") or 0.0), target_size=target_size,
            target_fps=target_fps,
            trim_in=float(track.get("trim_in") or 0.0),
            trim_out=float(track["trim_out"]) if track.get("trim_out") else None,
            speed=float(track.get("speed") or 1.0), blank=bool(track.get("blank")),
            volume=float(track.get("volume", 1.0)), muted=bool(track.get("muted")),
            extra_audio=track.get("extra_audio_path"),
            extra_volume=float(track.get("extra_audio_volume") if track.get("extra_audio_volume") is not None else 0.5),
            duration=float(track["duration"]) if track.get("duration") else None,
            content_shift=float(track.get("content_shift") or 0.0),
            end_hold=tuning.ENDING_HOLD_SECONDS
            if i == len(tracks) - 2 and Path(tracks[-1]["file_path"]).name == tuning.OUTRO_OUTPUT_FILENAME
            and Path(track["file_path"]).name != tuning.FINALE_OUTPUT_FILENAME else 0.0,
            fade_out=tuning.VIDEO_END_FADE_SECONDS if i == len(tracks) - 1 else 0.0,
            over=over,
        )

    @staticmethod
    def _mux_all_tracks(
        ffmpeg_cmd: str, tracks: list, tmp_dir: Path, target_size: Optional[Tuple[int, int]],
        target_fps: float, report: Callable[[float], None], mux_end: float,
    ) -> List[Path]:
        """Every track's video muxed with its own audio into one segment file each."""
        weights = [float(t.get("duration") or 0.0) or 1.0 for t in tracks]
        muxed_paths: List[Path] = []
        for i in range(len(tracks)):
            muxed_paths.append(VideoExporter._mux_one(ffmpeg_cmd, tracks, i, tmp_dir, target_size, target_fps))
            report(mux_end * sum(weights[: i + 1]) / sum(weights))
        return muxed_paths

    @staticmethod
    def _join_transitions(
        ffmpeg_cmd: str, tracks: list, muxed_paths: List[Path], tmp_dir: Path, target_fps: float,
        report: Callable[[float], None], mux_end: float, join_end: float,
    ) -> List[Path]:
        joined_paths = list(muxed_paths)
        fades = [i for i, t in enumerate(tracks[:-1]) if float(t.get("fade_into_next_seconds") or 0.0) > 0]
        for done, i in enumerate(fades, start=1):
            joined_paths[i + 1] = VideoExporter._transition_into(
                ffmpeg_cmd, muxed_paths[i], muxed_paths[i + 1], float(tracks[i]["fade_into_next_seconds"]),
                tracks[i].get("transition"), tmp_dir, i + 1, target_fps=target_fps,
            ) or muxed_paths[i + 1]
            report(mux_end + (join_end - mux_end) * done / len(fades))
        return joined_paths

    @staticmethod
    def _stitch_segments(ffmpeg_cmd: str, muxed_paths: List[Path], output_dir: Path, partial: Path) -> None:
        """Joins the segments into `partial` with FFmpeg's concat demuxer (a stream copy), checking the result."""
        concat_txt = output_dir / f"timeline_{uuid.uuid4().hex}.txt"

        # 2. Write Absolute Paths
        with open(concat_txt, "w", encoding="utf-8") as f:
            f.writelines(concat_entry(str(clip_path)) for clip_path in muxed_paths)

        # 3. Execute the seamless stitch
        result = subprocess.run(
            [
                ffmpeg_cmd,
                "-y", *tuning.ffmpeg_log_args(),
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_txt),
                "-c",
                "copy",
                str(partial),
            ],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )

        # Clean up the temporary FFmpeg text file
        concat_txt.unlink(missing_ok=True)

        # 4. Strict Post-flight Check
        if result.returncode != 0:
            logger.error("concat_from_timeline failed: %s", result.stderr)
            raise RuntimeError(f"FFmpeg concat failed: {result.stderr}")

        if not partial.exists() or partial.stat().st_size == 0:
            raise RuntimeError(
                f"FFmpeg reported success, but the output file is missing or 0 bytes! STDERR: {result.stderr}"
            )

    @staticmethod
    def concat_from_timeline(
        timeline_data: dict, output_path: str,
        on_progress: Optional[Callable[[float], None]] = None,
        keep_dir: Optional[Path] = None,
    ) -> str:
        tracks = timeline_data.get("video_tracks", [])
        if not tracks:
            raise ValueError("Timeline data has no 'video_tracks' to stitch.")
        VideoExporter._check_clips_exist(tracks)

        output_dir = Path(output_path).parent
        output_dir.mkdir(parents=True, exist_ok=True)
        ffmpeg_cmd = VideoExporter._require_ffmpeg()
        VideoExporter._remove_stale_temp_folders(output_dir)
        tmp_dir = Path(tempfile.mkdtemp(prefix=".navivi_concat_", dir=output_dir))
        partial = Path(output_path).with_name(f".{Path(output_path).stem}.partial{Path(output_path).suffix}")
        target_size = VideoExporter._timeline_size(timeline_data, tracks)
        target_fps = VideoExporter._timeline_fps(timeline_data)

        report = on_progress or (lambda _pct: None)
        # checked up front, so an unusable logo reserves no progress for a burn and warns once
        timeline_data = {**timeline_data, "logo": _usable_logo(timeline_data.get("logo"))}
        overlays = timeline_data.get("overlays") or []
        if not any(o.get("kind") == "card" for o in overlays):  # the editor's overlays hold the cards it kept; its tracks carry no `cards`, so a hidden card never comes back here
            timeline_data = {**timeline_data, "overlays": [*overlays, *track_card_overlays(tracks)]}
        burning = bool(VideoExporter._burn_cues(timeline_data) or timeline_data["logo"])
        mux_end, join_end, music_end = (26.0, 49.0, 50.0) if burning else (53.0, 97.0, 99.0)
        report(0.0)
        try:
            from services.vdoprocessing.export_pieces import make_pieces

            timeline_data = as_clips(timeline_data, target_size or VideoExporter._video_size(Path(tracks[0]["file_path"])) or (1920, 1080), target_fps, keep_dir or tmp_dir)

            pieces = make_pieces(ffmpeg_cmd, timeline_data, tmp_dir, target_size, target_fps, lambda f: report(97.0 * f), keep_dir)
            if pieces:
                mux_end, join_end, music_end = 97.0, 97.0, 99.0
            else:
                pieces = VideoExporter._mux_all_tracks(ffmpeg_cmd, tracks, tmp_dir, target_size, target_fps, report, mux_end)
                pieces = VideoExporter._join_transitions(
                    ffmpeg_cmd, tracks, pieces, tmp_dir, target_fps, report, mux_end, join_end
                )
            VideoExporter._stitch_segments(ffmpeg_cmd, pieces, output_dir, partial)

            report(join_end)
            VideoExporter._finish_timeline_output(
                ffmpeg_cmd, timeline_data, str(partial), tmp_dir,
                on_progress=lambda f: report(music_end + (100.0 - music_end) * f), burned=join_end == mux_end,
            )
            replace_into(partial, output_path)
            VideoExporter._write_srt_beside(timeline_data, output_path)
            report(100.0)
            return output_path
        finally:
            partial.unlink(missing_ok=True)
            shutil.rmtree(tmp_dir, ignore_errors=True)

    @staticmethod
    def _burn_cues(timeline_data: dict) -> list:
        if not timeline_data.get("burn_subtitles", True):
            return []
        return [c for c in timeline_data.get("subtitles") or [] if str(c.get("text", "")).strip()]

    @staticmethod
    def _write_srt_beside(timeline_data: dict, output_path: str) -> None:
        """timeline_data["save_srt"]: the subtitles as <video>.srt, whether or not they are burned into the picture."""
        if not timeline_data.get("save_srt"):
            return
        cues = [c for c in timeline_data.get("subtitles") or [] if str(c.get("text", "")).strip()]
        if not cues:
            return
        try:
            Path(output_path).with_suffix(".srt").write_text(VideoExporter.cues_to_srt(cues), encoding="utf-8-sig")
        except OSError as exc:  # the video is finished; a missing .srt must not fail the export
            logger.warning("could not write the .srt: %s", exc)

    _MIX_AT_ONCE = 60  # Windows takes about 32,000 characters in one command

    @staticmethod
    def _fade_filters(item: dict) -> str:
        """Its fades as [start, seconds] on the timeline, so after `adelay`."""
        return "".join(
            f",afade=t={way}:st={max(0.0, float(start)):.3f}:d={float(seconds):.3f}"
            for way, key in (("in", "fadeIn"), ("out", "fadeOut")) if item.get(key) for start, seconds in [item[key]]
        )

    @staticmethod
    def _mix_unlinked_audio(
        ffmpeg_cmd: str, timeline_data: dict, output_path: str, tmp_dir: Path,
        key: str = "unlinked_audio", code: str = "voice",
    ) -> None:
        def warning(item: dict) -> str:
            return "voice" if item.get("role", code) == "voice" else "sound"

        heard = [
            x for x in timeline_data.get(key) or []
            if x.get("path") and (x.get("volumeKeys") or float(x.get("volume", 1.0)) > 0.001)
        ]
        playable = {p: bool(VideoExporter._first_codec(Path(p), "a")) for p in {x["path"] for x in heard}}
        for x in {x["path"]: x for x in heard if not playable[x["path"]]}.values():
            if x.get("role") != "clip" or not Path(x["path"]).is_file():  # a video may have no sound
                warn_user(warning(x), Path(x["path"]).name)
        items = [x for x in heard if playable[x["path"]]]
        for first in range(0, len(items), VideoExporter._MIX_AT_ONCE):
            batch = items[first:first + VideoExporter._MIX_AT_ONCE]
            cmd = [ffmpeg_cmd, "-y", *tuning.ffmpeg_log_args(), "-i", str(output_path)]
            chains = ["[0:a]aresample=async=1:first_pts=0[n0]"]
            for i, item in enumerate(batch, start=1):
                cmd += ["-i", str(Path(item["path"]).resolve())]
                delay = int(round(max(0.0, float(item.get("start") or 0.0)) * 1000))
                speed = float(item.get("speed") or 1.0)
                cut = ""
                if "length" in item:
                    cut = f"atrim=start={float(item.get('trimIn') or 0):.3f}:duration={float(item['length']) * speed:.3f},asetpts=PTS-STARTPTS,"
                chains.append(f"[{i}:a]{cut}{VideoExporter._tempo_filters(speed)}adelay={delay}:all=1,{volume_filter(item, 1.0)}{VideoExporter._fade_filters(item)}[n{i}]")
            labels = "".join(f"[n{i}]" for i in range(len(batch) + 1))
            graph = ";".join(chains) + f";{labels}amix=inputs={len(batch) + 1}:duration=first:normalize=0[a]"
            mixed = tmp_dir / "with_unlinked_audio.mp4"
            cmd += [
                *_graph_args(graph, tmp_dir), "-map", "0:v", "-map", "[a]",
                "-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-ac", "2", str(mixed),
            ]
            result = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
            if result.returncode == 0 and mixed.exists():
                _replace_with_retry(str(mixed), str(output_path))
            else:
                logger.warning("%s skipped: %s", key, result.stderr[-400:])
                warn_user("voice" if any(warning(x) == "voice" for x in batch) else "sound")

    @staticmethod
    def _songs(music: Any) -> List[dict]:
        """The songs of a timeline; one from before 2026-12-25 has a single one, cut into parts of their own volume."""
        if isinstance(music, list):
            return music
        if not music or not music.get("path"):
            return []
        song = {"path": music["path"], "duck": music.get("duck")}
        parts = music.get("parts")
        if parts is None:
            return [{**song, "volume": music.get("volume", 0.25)}]
        return [
            {**song, "start": x["start"], "trimIn": x["start"], "volume": x["volume"],
             **({"length": float(x["end"]) - float(x["start"])} if x is not parts[-1] else {})}  # the last plays on to the end
            for x in parts
        ]

    @staticmethod
    def _mix_songs(ffmpeg_cmd: str, songs: List[dict], output_path: str, tmp_dir: Path) -> None:
        songs = [x for x in songs if x.get("volumeKeys") or float(x.get("volume", 0.25)) > 0.001]
        playable = {p: bool(VideoExporter._first_codec(Path(p), "a")) for p in dict.fromkeys(x["path"] for x in songs)}
        for path in (p for p, found in playable.items() if not found):
            warn_user("music", Path(path).name)
        songs = [x for x in songs if playable[x["path"]]]
        if not songs:
            return
        cmd = [ffmpeg_cmd, "-y", *tuning.ffmpeg_log_args(), "-i", str(output_path)]
        chains, plain, dipping = [], [], []
        for i, song in enumerate(songs, start=1):
            cmd += ["-stream_loop", "-1", "-i", str(Path(song["path"]).resolve())]
            length = f":duration={float(song['length']):.3f}" if "length" in song else ""
            delay = int(round(max(0.0, float(song.get("start") or 0.0)) * 1000))
            chains.append(
                f"[{i}:a]atrim=start={float(song.get('trimIn') or 0):.3f}{length},asetpts=PTS-STARTPTS,"
                # mono would be pressed 3 dB deeper under a voice
                f"aformat=channel_layouts=stereo,adelay={delay}:all=1,{volume_filter(song, 0.25)}{VideoExporter._fade_filters(song)}[m{i}]"
            )
            (dipping if song.get("duck") else plain).append(f"[m{i}]")
        voice = "[0:a]aresample=async=1:first_pts=0"
        if dipping:  # the video's own sound, narration included, presses these down
            chains += [
                f"{voice},asplit=2[v][key]", f"{''.join(dipping)}amix=inputs={len(dipping)}:duration=longest:normalize=0[low]",
                f"[low][key]sidechaincompress={tuning.MUSIC_DUCK_COMPRESSOR}[d]",
            ]
        else:
            chains.append(f"{voice}[v]")
        mix = ["[v]", *(["[d]"] if dipping else []), *plain]
        chains.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0[a]")
        mixed = tmp_dir / "with_music.mp4"
        cmd += [
            *_graph_args(";".join(chains), tmp_dir), "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-ac", "2", "-shortest", str(mixed),
        ]
        result = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
        if result.returncode == 0 and mixed.exists():
            _replace_with_retry(str(mixed), str(output_path))
        else:
            logger.warning("music skipped: %s", result.stderr[-400:])
            warn_user("music")

    @staticmethod
    def _burned_items(timeline_data: dict) -> Tuple[list, list, list, Optional[dict]]:
        """(captions, titles, pictures, logo) drawn into the video."""
        # Text-track items (e.g. the intro title) burn even when subtitles are off.
        pictures, texts = split_card_texts(timeline_data.get("texts") or [])
        pictures = overlay_pictures(timeline_data.get("overlays") or []) + pictures  # under the cards, as the preview draws them
        pictures.sort(key=lambda x: bool(x.get("above")))  # titles that move go over the subtitles, as titles do
        texts = [
            x for x in texts
            if str((x.get("title") or {}).get("text", "")).strip()
            or str((x.get("subtitle") or {}).get("text", "")).strip()
        ]
        return VideoExporter._burn_cues(timeline_data), texts, pictures, _usable_logo(timeline_data.get("logo"))

    @staticmethod
    def _finish_timeline_output(
        ffmpeg_cmd: str, timeline_data: dict, output_path: str, tmp_dir: Path,
        on_progress: Optional[Callable[[float], None]] = None, burned: bool = False,
    ) -> None:
        """Voices, sounds, songs and burned subtitles (unless `burned` already), applied to the joined video in place."""
        VideoExporter._mix_unlinked_audio(ffmpeg_cmd, timeline_data, output_path, tmp_dir)
        VideoExporter._mix_unlinked_audio(ffmpeg_cmd, timeline_data, output_path, tmp_dir, "sounds", "sound")
        VideoExporter._mix_songs(ffmpeg_cmd, VideoExporter._songs(timeline_data.get("music")), output_path, tmp_dir)
        if burned:
            return

        cues, texts, pictures, logo = VideoExporter._burned_items(timeline_data)
        if cues or texts or pictures or logo:
            ass = None
            if cues or texts or pictures:
                ass = write_caption_ass(
                    cues, timeline_data.get("caption_style"), VideoExporter._video_size(Path(output_path)),
                    tmp_dir / "subtitles.ass", texts=texts, overlays=timeline_data.get("overlays") or [],
                )
            burned = tmp_dir / "with_subtitles.mp4"
            # a logo Pillow reads but FFmpeg rejects must not take the captions with it: try again without it
            for mark in ([logo, None] if logo and (ass or pictures) else [logo]):
                try:
                    VideoExporter.burn_subtitles(
                        str(output_path), str(ass) if ass else None, str(burned), on_progress=on_progress,
                        pictures=pictures, logo=mark)
                    _replace_with_retry(str(burned), str(output_path))
                    if logo and not mark:
                        warn_user("logo")
                    break
                except Exception as exc:  # the stitched video is still good without them
                    logger.warning("subtitle burn skipped: %s", exc)
            else:
                if ass:
                    warn_user("subtitles")
                if logo:
                    warn_user("logo")

    @staticmethod
    def cues_to_srt(cues: list) -> str:
        blocks = []
        for i, cue in enumerate(sorted(cues, key=lambda c: float(c["start"])), 1):
            start = VideoExporter._format_srt_timestamp(float(cue["start"]))
            end = VideoExporter._format_srt_timestamp(float(cue["end"]))
            blocks.append(f"{i}\n{start} --> {end}\n{str(cue['text']).strip()}\n")
        return "\n".join(blocks)

    @staticmethod
    def burn_subtitles(
        input_video_path: str, subtitle_file_path: Optional[str], output_video_path: str,
        style: Optional[SubtitleStyle] = None,
        on_progress: Optional[Callable[[float], None]] = None,
        pictures: Optional[list] = None,
        logo: Optional[dict] = None,
    ) -> str:
        video_path = Path(input_video_path)
        sub_path = Path(subtitle_file_path) if subtitle_file_path else None

        if not video_path.exists():
            raise FileNotFoundError(
                f"Cannot burn subtitles: Video missing {video_path}"
            )
        if sub_path is not None and not sub_path.exists():
            raise FileNotFoundError(
                f"Cannot burn subtitles: Subtitle file missing {sub_path}"
            )

        # Ensure output directory exists
        out_path = Path(output_video_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg_cmd = VideoExporter._require_ffmpeg()

        sub_filter = "null"
        if sub_path is not None:
            safe_sub_path = filter_path(sub_path)
            sub_filter = f"subtitles='{safe_sub_path}'"
            if style:
                sub_filter = f"subtitles=filename='{safe_sub_path}':force_style='{style.to_force_style()}'"

        if pictures or logo:
            inputs, graph = _burn_graph(pictures, logo, sub_filter, VideoExporter._video_size(video_path) or (1920, 1080))
            filters = ["-filter_complex", graph, "-map", "[v]", "-map", "0:a?"]
        else:
            inputs, filters = [], ["-vf", sub_filter]
        keep_filters = ["-reinit_filter", "0"] if pictures or logo else []

        cmd = [
            ffmpeg_cmd,
            "-y", *tuning.ffmpeg_log_args(),
            *keep_filters,
            "-i",
            str(video_path),
            *inputs,
            *filters,
            *tuning.ffmpeg_thread_args(),
            "-c:a",
            "copy",  # Copy the audio without re-encoding it
            str(out_path),
        ]
        if on_progress:
            result = _run_with_progress(cmd, str(video_path), on_progress)
        else:
            result = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")

        if result.returncode != 0:
            logger.error("burn_subtitles failed: %s", result.stderr)
            raise RuntimeError(f"FFmpeg subtitle burn failed: {result.stderr}")

        return str(out_path)

    @staticmethod
    def upscale_video(
        input_video_path: str,
        output_video_path: str,
        target_width: int = 1920,
        target_height: int = 1080,
    ) -> str:
        video_path = Path(input_video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"Cannot upscale: video missing {video_path}")

        out_path = Path(output_video_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg_cmd = VideoExporter._require_ffmpeg()

        result = subprocess.run(
            [
                ffmpeg_cmd,
                "-y", *tuning.ffmpeg_log_args(),
                "-i",
                str(video_path),
                "-vf",
                f"scale={target_width}:{target_height}:flags=lanczos",
                *tuning.ffmpeg_thread_args(),
                "-c:a",
                "copy",
                str(out_path),
            ],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )

        if result.returncode != 0:
            logger.error("upscale_video failed: %s", result.stderr)
            raise RuntimeError(f"FFmpeg upscale failed: {result.stderr}")

        return str(out_path)

    @staticmethod
    def _format_srt_timestamp(seconds: float) -> str:
        """Formats a timestamp in seconds as the SRT timestamp format (HH:MM:SS,mmm)."""
        total_ms = max(0, int(round(seconds * 1000)))
        hours, rem_ms = divmod(total_ms, 3_600_000)
        minutes, rem_ms = divmod(rem_ms, 60_000)
        secs, ms = divmod(rem_ms, 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"

    @staticmethod
    def _label_style(style: Optional[SubtitleStyle]) -> SubtitleStyle:
        """`style`, or the attraction place-name label's default (bold, outlined, top-left)."""
        return style or SubtitleStyle(
            font_size=tuning.ATTRACTION_LABEL_FONT_SIZE,
            bold=True,
            alignment=5,  # old-SSA top-left — see SubtitleStyle.alignment's note
            outline=tuning.ATTRACTION_LABEL_OUTLINE,
            shadow=1.0,
            margin_v=tuning.ATTRACTION_LABEL_MARGIN_TOP,
            margin_l=tuning.ATTRACTION_LABEL_MARGIN_LEFT,
        )

    @staticmethod
    def _write_label_srt(out_dir: Path, text: str, duration: float) -> Path:
        """A one-cue .srt that shows `text` for `duration` seconds, beside the output; the caller deletes it."""
        srt_path = out_dir / f".label_{uuid.uuid4().hex[:8]}.srt"
        end_ts = VideoExporter._format_srt_timestamp(duration)
        srt_path.write_text(f"1\n00:00:00,000 --> {end_ts}\n{text}\n", encoding="utf-8")
        return srt_path

    @staticmethod
    def burn_static_label(
        input_video_path: str,
        text: str,
        output_video_path: str,
        style: Optional[SubtitleStyle] = None,
    ) -> str:
        video_path = Path(input_video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"Cannot burn label: video missing {video_path}")
        if not text:
            raise ValueError("Cannot burn an empty label.")

        out_path = Path(output_video_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg_cmd = VideoExporter._require_ffmpeg()

        from services.tts.ttsengine import FFmpegManager

        duration = FFmpegManager.get_media_duration(str(video_path))
        style = VideoExporter._label_style(style)
        srt_path = VideoExporter._write_label_srt(out_path.parent, text, duration)
        escaped_srt = filter_path(srt_path)

        try:
            result = subprocess.run(
                [
                    ffmpeg_cmd, "-y", *tuning.ffmpeg_log_args(),
                    "-i", str(video_path),
                    "-vf",
                    f"subtitles=filename='{escaped_srt}':force_style='{style.to_force_style()}'",
                    *tuning.ffmpeg_thread_args(),
                    "-c:a", "copy",
                    str(out_path),
                ],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
            )
        finally:
            srt_path.unlink(missing_ok=True)

        if result.returncode != 0:
            logger.error("burn_static_label failed: %s", result.stderr)
            raise RuntimeError(f"FFmpeg label burn failed: {result.stderr}")

        return str(out_path)

    @staticmethod
    def _hold_filter(video_path: Path, hold_to: float) -> Optional[str]:
        """A tpad filter that freezes the final frame until `hold_to` seconds, or None when the clip is already that long."""
        from services.tts.ttsengine import FFmpegManager

        current_duration = FFmpegManager.get_media_duration(str(video_path))
        if current_duration <= 0:
            raise RuntimeError(
                f"ffprobe reported non-positive duration for '{video_path}'"
            )
        pad_seconds = hold_to - current_duration
        return f"tpad=stop_mode=clone:stop_duration={pad_seconds:.3f}" if pad_seconds > 0 else None

    @staticmethod
    def _finalize_filters(
        video_path: Path, out_path: Path, trim_to: Optional[float], hold_to: Optional[float],
        scale_to: Optional[Tuple[int, int]], sharpen: bool, label_text: Optional[str],
        label_style: Optional[SubtitleStyle], denoise: Optional[str],
    ) -> Tuple[List[str], Optional[Path]]:
        """The video filters of finalize_clip, and the label's temporary .srt (the caller deletes it) when it has one."""
        from services.tts.ttsengine import FFmpegManager

        vf_parts: List[str] = [denoise] if denoise else []

        if hold_to is not None:
            hold = VideoExporter._hold_filter(video_path, hold_to)
            if hold:
                vf_parts.append(hold)

        if scale_to is not None:
            target_width, target_height = scale_to
            vf_parts.append(f"scale={target_width}:{target_height}:flags=lanczos")
            if sharpen:
                vf_parts.append("unsharp=5:5:0.5:5:5:0.0")

        srt_path: Optional[Path] = None
        if label_text:
            output_duration = trim_to or hold_to
            if output_duration is None:
                output_duration = FFmpegManager.get_media_duration(str(video_path))
            style = VideoExporter._label_style(label_style)
            srt_path = VideoExporter._write_label_srt(out_path.parent, label_text, output_duration)
            vf_parts.append(
                f"subtitles=filename='{filter_path(srt_path)}':force_style='{style.to_force_style()}'"
            )
        return vf_parts, srt_path

    @staticmethod
    def finalize_clip(
        input_video_path: str,
        output_video_path: str,
        *,
        trim_to: Optional[float] = None,
        hold_to: Optional[float] = None,
        scale_to: Optional[Tuple[int, int]] = None,
        sharpen: bool = False,
        label_text: Optional[str] = None,
        label_style: Optional[SubtitleStyle] = None,
        denoise: Optional[str] = None,
    ) -> str:
        if trim_to is not None and hold_to is not None:
            raise ValueError(
                "finalize_clip: pass at most one of trim_to/hold_to."
            )

        video_path = Path(input_video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"Cannot finalize clip: video missing {video_path}")

        out_path = Path(output_video_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg_cmd = VideoExporter._require_ffmpeg()

        vf_parts, srt_path = VideoExporter._finalize_filters(
            video_path, out_path, trim_to, hold_to, scale_to, sharpen, label_text, label_style, denoise
        )

        cmd = [ffmpeg_cmd, "-y", *tuning.ffmpeg_log_args(), "-i", str(video_path)]
        if vf_parts:
            cmd += ["-vf", ",".join(vf_parts)]
        if trim_to is not None:
            cmd += ["-t", f"{trim_to:.3f}"]
        cmd += [
            "-c:v", "libx264", *tuning.ffmpeg_thread_args(),
            "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            str(out_path),
        ]

        try:
            result = subprocess.run(
                cmd, capture_output=True, encoding="utf-8", errors="replace"
            )
        finally:
            if srt_path is not None:
                srt_path.unlink(missing_ok=True)

        if result.returncode != 0:
            logger.error("finalize_clip failed: %s", result.stderr)
            raise RuntimeError(f"FFmpeg finalize_clip failed: {result.stderr}")

        return str(out_path)

