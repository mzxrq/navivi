"""
services/video_exporter.py
---------------------------------------------------------------------------
Handles writing frames to video files using FFmpeg or OpenCV fallback.

[REFACTOR NOTE]
Two silent-failure bugs fixed in this pass:

  1. `release()` previously called `self.proc.wait()` and returned
     `output_path` unconditionally — NEVER checking `returncode`. If
     ffmpeg died (bad codec params, disk full, malformed frame stream),
     the caller received a "successful" path pointing at a missing or
     truncated file. The failure would then only surface several stages
     later (e.g. during `concat_from_timeline`'s pre-flight existence
     check, or worse, a downstream ffmpeg concat silently producing a
     corrupt final video) with no link back to the real root cause.

  2. Both stdout AND stderr were piped to `DEVNULL`, so even if we HAD
     checked the exit code, there was no diagnostic text to report.

Fix: stderr is now captured via `subprocess.PIPE` and drained with
`Popen.communicate()` rather than a bare `.wait()`. This matters: per the
Python docs, calling `.wait()` while a child process has a PIPE'd stream
you haven't read risks a classic pipe-full deadlock (child blocks writing
to stderr once the OS pipe buffer is full; you're blocked in `.wait()`
waiting for it to exit; neither side ever proceeds). `communicate()`
reads and waits atomically, so this can't happen. Non-zero exit codes now
raise immediately with the stderr tail attached.
---------------------------------------------------------------------------
"""

from dataclasses import replace
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable, List, Optional, Tuple
import uuid

import cv2
import numpy as np
from PIL import Image

from services import runtime_paths, tuning
from services.ffconcat import concat_entry
from services.projectfiles import replace_into
from services.localization.subtitle import SubtitleStyle
from services.localization.caption_box import box_event_text, build_box, text_position_tag
from services.localization.text_style import TextStyle, wrap_text
from services.logger.logger import setup_logger
from services.logger.progress import warn_user

# The editor preview's caption: white text on a 60% black box, low in the frame.
# settings.caption_style overrides it per project.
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
    """Height (px) of the bottom band a burned caption of `lines` lines can cover
    (0 when captions sit at the middle or top). libass scales SRT style values
    from its default PlayResY of 288."""
    if style.alignment not in (1, 2, 3):
        return 0
    units = style.margin_v + lines * style.font_size * 1.25 + 2 * style.outline
    return int(round(units * frame_h / 288))


def _subtitle_display_text(text: str, max_chars_per_line: int = 0) -> str:
    """Wraps to max_chars_per_line, then drops each line's closing 。/、: the mark sits
    left in its full-width cell, leaving the caption box wider on the right. Same
    rule as subtitleDisplayText in Preview.tsx."""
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
    """`item["wipe_out"]` s before the item ends, an edge sweeps down from the frame's top to the bottom of a top
    box (else the frame's): an animated \\clip for each of its events, starting at `event_start` (Preview: wiped)."""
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
    """A full-width band behind a text item (`box`: colour, opacity 0..1, height in 1080-line px) drawn at
    the item's own edge: top for "top", bottom for "bottom", else centred. Layer 0, under the text. For a
    top or bottom item it ends in a soft edge, `box["fade"]` px (default 56) of thinner strips, so whatever
    scrolls under it dissolves instead of being cut off."""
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


def _cue_events(cues: list, shared: TextStyle, installed: _FontResolver, play_w: int) -> Tuple[dict, list]:
    """(the caption styles used by name, the Dialogue lines) of the timed captions."""
    styles: dict = {}
    events = []
    for cue in sorted(cues, key=lambda c: float(c["start"])):
        style = installed(shared.merged(cue.get("style")), DEFAULT_CAPTION_STYLE.font_family)
        shown = _subtitle_display_text(str(cue["text"]), style.max_chars_per_line)
        box = build_box(style, shown.split("\n"), play_w) if style.background and style.background_radius > 0 else None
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
        # Layer 1: above captions. Every look is in the event's own tags. A title alone with a background
        # (a photo credit) sits in a box: the TextBox style's opaque border, coloured by \3c, padded by \bord.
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
) -> Path:
    """Burned captions as .ass: every cue gets the shared style (settings.caption_style)
    with its own `style` overrides on top, so lines can differ in font, colour and place.
    `texts` are text-track items (an animated title + subtitle, centred), drawn on top."""
    shared = DEFAULT_CAPTION_STYLE.merged(shared_style)
    w, h = frame_size or (1920, 1080)
    play_w = round(1080 * w / h)
    installed = _FontResolver(check_font)

    styles, events = _cue_events(cues, shared, installed, play_w)
    # burned_in: already drawn into its clip (the scrapbook outro's title, so the logo doors close over it).
    for item in sorted((x for x in texts or [] if not x.get("burned_in")), key=lambda x: float(x["start"])):
        events.extend(_text_item_events(item, play_w, installed))
    path.write_text(_ass_document(play_w, styles, events), encoding="utf-8")
    return path


def split_card_texts(texts: list) -> Tuple[list, list]:
    """(text items drawn as their picture, the rest). An item is its picture only while its words are still the
    picture's: renamed in the editor, or with the file gone, it is drawn as text again."""
    cards, rest = [], []
    for item in texts:
        picture = item.get("picture") or {}
        same = picture.get("text") == (item.get("title") or {}).get("text")
        (cards if picture.get("path") and same and Path(picture["path"]).is_file() else rest).append(item)
    return cards, rest


def banner_anim(anim: Optional[str], start: float, x: int, y: int, width: int, height: int, frame_h: int,
                out: Optional[str] = None, end: float = float("inf")) -> Tuple[str, str]:
    """(fade filters or "", overlay position) of a picture coming in at `start` seconds as `anim` and leaving by `end` as
    `out` ("fade", "slide"): each over tuning.CARD_ANIM_SECONDS, less when the picture is up for under twice that. A slide
    also moves in from (out to) beyond the top or bottom edge, whichever it sits nearer. Sizes and places in the px of a
    frame `frame_h` high."""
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


def overlay_pictures(overlays: list) -> list:
    """The timeline editor's overlays as items for `_overlay_graph`. One whose picture can't be read is left out: as an
    ffmpeg input it would fail the whole burn, captions included."""
    found = []
    for o in overlays:
        video = o.get("kind") == "video"
        try:
            if video:
                if not VideoExporter._video_size(Path(o["path"])):
                    raise ValueError(f"no video in {o['path']}")
            else:
                with Image.open(o["path"]) as image:
                    image.verify()
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
            logger.warning("overlay skipped: %s", exc)
            warn_user("overlay", Path(str(o.get("path"))).name)
            continue
        found.append({"start": o["start"], "end": o["end"], "picture": {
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


def _overlay_graph(pictures: list, factor: float, subtitle_filter: str) -> str:
    """The filter graph that lays each item's picture (inputs 1…) over input 0 for its time, then the captions.
    Their places and sizes are in 1080-high px; `factor` is the video's height over that."""
    chains, last = [], "0:v"
    for i, item in enumerate(pictures, start=1):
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
        else:
            chains.append(f"[{i}:v]{see_through}{'format=rgba,loop=loop=-1:size=1,' + fade + ',' if fade else ''}scale={width}:{height}[c{i}]")
            ending = "shortest=1:" if fade else ""  # the looped picture never ends by itself
        chains.append(f"[{last}][c{i}]overlay={place}:{ending}"
                      f"enable='gte(t,{start:.3f})*lt(t,{float(item['end']):.3f})'[v{i}]")
        last = f"v{i}"
    chains.append(f"[{last}]{subtitle_filter}[v]")
    return ";".join(chains)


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

# [NOTE] [Editor] This module previously had no logger at all — every ffmpeg
# failure was either swallowed (DEVNULL) or surfaced as a bare exception
# with no context. Matches the `setup_logger` convention used everywhere
# else in this codebase.
logger = setup_logger("VideoExporter")

# Cap on how much stderr tail we keep in memory/log per failure. Ffmpeg
# verbose logs can run to megabytes; we only need the last chunk (where
# the fatal error line lives) for diagnostics, not the entire stream.
_STDERR_TAIL_BYTES = 4000

# Retry budget for the final os.replace() onto output_path — on Windows a
# just-finished output file can be transiently held open by something with
# no real stake in it (Explorer's thumbnail/preview handle, an antivirus
# scan, a media player the user has the previous render open in) for a
# few hundred ms right as this process tries to replace it, which raises
# PermissionError (WinError 5) even though nothing is actually wrong with
# the render itself. A short retry-with-backoff clears the transient case
# instead of failing the whole render over someone else's file handle.
_REPLACE_RETRY_ATTEMPTS = 5
_REPLACE_RETRY_DELAY_SECONDS = 0.5


def filter_path(path) -> str:
    """`path` for a single-quoted ffmpeg filter option ('...'): forward slashes, the drive colon escaped, and an
    apostrophe (C:/Users/O'Brien) closed out of the quotes with three backslashes (tested: [ ] , ; are fine)."""
    return str(Path(path).resolve()).replace("\\", "/").replace(":", r"\:").replace("'", "'" + "\\" * 3 + "''")


def sweep_stale_temp_files(directory, recursive: bool = False, min_age_seconds: float = 600) -> int:
    """Deletes ".<name>.<uuid>.tmp.<ext>" files left by killed renders. Files
    touched within `min_age_seconds` are kept, since a live render may own them."""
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


# Every concat segment is written with this MP4 video time base, so the final
# stream-copy join never mixes time bases (see concat_from_timeline).
_TIMESCALE = 15360


class VideoExporter:
    def __init__(self, output_path: str, width: int, height: int, fps: int):
        self.width = width
        self.height = height
        self.fps = fps
        self.output_path = output_path
        # Every frame is written to a private temp file in the SAME
        # directory as output_path (same filesystem — required for the
        # os.replace() in release() to be an atomic rename rather than a
        # copy) instead of straight to output_path itself. output_path
        # is only ever touched once, at the very end of a SUCCESSFUL
        # release() — so a render that's killed mid-stream (e.g. the
        # app's cancel button, which SIGKILLs this whole process) leaves
        # only this throwaway temp file corrupted; whatever valid video
        # already existed at output_path before this render started is
        # never overwritten.
        self._temp_path = self._make_temp_path(output_path)
        self.proc = self._open_ffmpeg_writer(self._temp_path)
        self._fallback_path = None
        self._fallback_writer = None
        # Frames written so far: where in the clip (frames / fps seconds) the
        # next one lands, for timing that has to meet the narration.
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
        """A private, collision-safe path in output_path's OWN directory
        (not the OS temp dir — os.replace() in release() needs same-
        filesystem to be atomic) to write into instead of output_path
        directly. Leading "." hides it from a casual directory listing;
        the uuid suffix means two concurrent renders into the same
        directory (or a leftover temp file from a killed previous run)
        can never collide on the same path."""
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
        # [FIXME] [Editor] stderr must stay PIPE'd and only ever be drained via
        # communicate() — a bare .wait() here deadlocks once ffmpeg fills the pipe buffer.
        return subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            # [NOTE] [Editor] was DEVNULL — now captured so failures are
            # diagnosable. Drained exclusively via communicate() (never
            # a bare .wait()) to avoid the pipe-full deadlock described
            # in the module docstring.
            stderr=subprocess.PIPE,
            bufsize=0,
        )

    def write(self, frame: np.ndarray) -> None:
        self.frames_written += 1
        if self.proc is not None and self.proc.stdin:
            try:
                self.proc.stdin.write(frame.tobytes())
            except (BrokenPipeError, OSError) as exc:
                # [NOTE] [Editor] ffmpeg died mid-stream. Previously this exception
                # would propagate bare (or, in FrameSink's variant, get
                # silently swallowed) with zero indication of *why* the
                # encoder process exited. `communicate()` here safely
                # drains any buffered stderr and reaps the process so we
                # can attach the real ffmpeg error message instead of
                # letting every subsequent frame re-raise the same
                # uninformative BrokenPipeError.
                _, stderr_bytes = self.proc.communicate()
                stderr_text = self._decode_tail(stderr_bytes)
                logger.error(
                    "FFmpeg pipe broke mid-render for '%s': %s\n%s",
                    self.output_path,
                    exc,
                    stderr_text,
                )
                self.proc = None  # stop trying to write to a dead process
                # Only the throwaway temp file was ever touched (see
                # __init__) — output_path itself is untouched, so there's
                # nothing to protect there; just clean up our own mess.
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

        # [NOTE] [Editor] communicate() instead of wait() — deadlock-safe stderr
        # drain, see module docstring.
        _, stderr_bytes = self.proc.communicate()

        # [NOTE] [Editor] Actually check the exit code. This was previously
        # ignored entirely, so a failed encode looked identical to a
        # successful one to every caller downstream.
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
        # The only moment output_path itself is ever touched — an
        # atomic rename (same directory/filesystem, see
        # _make_temp_path) onto the real destination, now that ffmpeg
        # has confirmed the encode actually finished. A process
        # killed at any point before this line leaves whatever was
        # already at output_path completely untouched.
        try:
            _replace_with_retry(self._temp_path, output_path)
        except OSError:
            # Every retry was denied (a persistent file lock outliving
            # the whole retry window) — clean up the fully-encoded
            # temp file before re-raising, same as the two error paths
            # above (broken pipe, nonzero exit) already do, so a
            # failure here doesn't leave an orphaned hidden
            # ".name.<uuid>.tmp.mp4" behind in the output directory.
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
        """ffmpeg filter moving the picture down by `shift_1080` px of a 1080-line frame (up when negative), filling
        the gap with the outro's background and cutting what leaves the frame. "" for no shift."""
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
    ) -> float:
        """Seconds the last frame is held so the picture lasts as long as its sound.

        The narration (plus its start delay) can outlast the video: the
        picture would end while the voice is still speaking, and every clip
        after it would drift against its sound. Hold the last frame until the
        voice is done, and a little beyond (tuning.AUDIO_END_HOLD_SECONDS).
        An editor timeline states each clip's length (as its preview plays it), used as is: no end_hold either,
        or everything placed after it (the outro title) came out 1 s early (2026-10-23).
        end_hold: extra seconds on the last frame (the goodbye before the outro, tuning.ENDING_HOLD_SECONDS).
        """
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
        hold_extra: float, fade_out: float,
    ) -> Tuple[Optional[float], float]:
        """(when the closing fade starts, its length): the video's last clip fades to black and silence.
        The start is None when there is no fade."""
        fade_start = None
        if fade_out > 0:
            try:
                from services.tts.ttsengine import FFmpegManager

                length = duration or (
                    min(FFmpegManager.get_media_duration(str(video_path)), trim_out or float("inf")) - trim_in + hold_extra
                )
                fade_out = min(fade_out, length / 2.0)
                fade_start = max(0.0, length - fade_out)
            except (RuntimeError, OSError) as exc:
                logger.warning("concat_from_timeline: no fade-out on track %d: %s", index, exc)
        return fade_start, fade_out

    @staticmethod
    def _is_full_range(path: Path) -> bool:
        try:
            result = subprocess.run(
                [runtime_paths.ffprobe_exe() or "ffprobe", "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=pix_fmt,color_range", "-of", "default=nk=1:nw=1", str(path)],
                capture_output=True, encoding="utf-8", errors="replace",
            )
        except OSError:
            return False
        return any(v == "pc" or v.startswith("yuvj") for v in result.stdout.split())

    @staticmethod
    def _first_codec(path: Path, stream: str) -> str:
        """Codec of the first "v" or "a" stream; "" when the file has none or can't be probed."""
        try:
            result = subprocess.run(
                [runtime_paths.ffprobe_exe() or "ffprobe", "-v", "error", "-select_streams", f"{stream}:0",
                 "-show_entries", "stream=codec_name", "-of", "default=nk=1:nw=1", str(path)],
                capture_output=True, encoding="utf-8", errors="replace",
            )
        except OSError:
            return ""
        return result.stdout.strip()

    @staticmethod
    def _segment_video_filters(
        index: int, video_path: Path, target_size: Optional[Tuple[int, int]], target_fps: Optional[float],
        content_shift: float, hold_extra: float, fade_start: Optional[float], fade_out: float,
    ) -> List[str]:
        """The video filters that give one segment the shared picture size and frame rate, hold and fade."""
        # Every segment must have the same picture size: the concat step below
        # stream-copies, and a clip of another size (the 1280x704 intro/outro
        # cards among 1920x1080 clips) would break the joined video. A clip of
        # another size is scaled to fit and letterboxed.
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
        # ...and the same frame rate: segments at 24/25/30 fps joined by stream
        # copy lose their timing (the video ended minutes before the audio).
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
        extra_audio: Optional[str], extra: bool,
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
            cmd += ["-map", "0:v:0"]
        else:
            cmd += ["-map", "0:v:0", "-map", "1:a:0"]
        return cmd

    @staticmethod
    def _segment_audio_args(
        has_audio: bool, audio_offset: float, volume: float, muted: bool, fade_start: Optional[float],
        fade_out: float, extra: bool, extra_volume: float,
    ) -> List[str]:
        """The audio filter arguments of one segment (delay, volume, padding, fade, and the footage's sound mixed under).

        The narration starts `audio_offset` seconds into the clip (a leg's
        silent opening, see services/vdoprocessing/cliptiming.py), so the
        voice begins with the walk instead of at the first frame. The audio
        is then padded with silence up to the video's end (-shortest cuts at
        the video): every segment's audio must last exactly as long as its
        video, or each later clip's sound starts early in the joined video.
        """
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
                f"[1:a]{voice_chain}[v];[2:a]volume={max(0.0, extra_volume):.3f}[e];"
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
    ) -> Path:
        """Combines one timeline track's silent video with its own separate
        audio track (see timeline_step.legs_clips — video and audio are
        kept as two independent tracks all the way through the pipeline so
        a frontend NLE can edit them separately) into a single per-segment
        file the final concat step below can stream-copy.

        A track with no audio gets silence generated to match its video's
        own length instead of being left as a bare video stream — the
        concat demuxer's `-c copy` stream-copy requires every segment to
        carry the SAME stream layout, so a mix of audio-bearing and
        audio-less segments would fail or drop audio unpredictably once
        concatenated. `-shortest` is only used for that silence case (an
        `anullsrc` stream is infinite and must be capped to the video's own
        length) — a REAL audio track is deliberately never trimmed to here
        either, matching mux_audio_to_video's own reasoning: this project's
        clips are already sized so their own narration fits inside their
        own video length, so trimming would only ever cut video short.
        """
        has_audio = bool(audio_path and Path(audio_path).exists())
        if audio_path and not has_audio:
            warn_user("voice", Path(audio_path).name)
        tmp_out = tmp_dir / f"seg_{index:04d}{video_path.suffix or '.mp4'}"

        hold_extra = VideoExporter._hold_extra_seconds(
            index, video_path, audio_path, has_audio, audio_offset, duration, trim_in, trim_out, end_hold
        )
        fade_start, fade_out = VideoExporter._fade_out_timing(
            index, video_path, duration, trim_in, trim_out, hold_extra, fade_out
        )
        filters = VideoExporter._segment_video_filters(
            index, video_path, target_size, target_fps, content_shift, hold_extra, fade_start, fade_out
        )

        extra = bool(extra_audio and Path(extra_audio).exists() and extra_volume > 0.001
                     and VideoExporter._first_codec(Path(extra_audio), "a"))
        cmd = [ffmpeg_cmd, "-y", *tuning.ffmpeg_log_args()]
        cmd += VideoExporter._segment_input_args(video_path, audio_path, has_audio, trim_in, trim_out, extra_audio, extra)
        # The join is a stream copy, so camera footage in HEVC etc. has to become H.264 here.
        foreign = VideoExporter._first_codec(video_path, "v") not in ("", "h264")
        if filters or foreign or trim_in > 0.01 or trim_out is not None:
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
            has_audio, audio_offset, volume, muted, fade_start, fade_out, extra, extra_volume
        )
        if duration:
            cmd += ["-t", f"{duration:.3f}"]
        cmd += ["-shortest", "-video_track_timescale", str(_TIMESCALE)]
        cmd.append(str(tmp_out))

        result = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
        if result.returncode != 0 or not tmp_out.exists():
            # Fails the export: the clip without its sound (and a different stream layout) would leave it
            # silent and shift every later clip's sound, while the export still reported success.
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
        cap = cv2.VideoCapture(str(path))
        try:
            w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        finally:
            cap.release()
        return (w, h) if w > 0 and h > 0 else None

    @staticmethod
    def _timeline_size(timeline_data: dict, tracks: list) -> Optional[Tuple[int, int]]:
        """The size the finished video has: the timeline's own resolution when
        it states one, else the size most of its clips already have."""
        res = timeline_data.get("resolution")
        size = None
        if isinstance(res, dict) and int(res.get("width") or 0) > 0 and int(res.get("height") or 0) > 0:
            size = int(res["width"]), int(res["height"])
        else:
            sizes = [VideoExporter._video_size(Path(t["file_path"])) for t in tracks]
            sizes = [sz for sz in sizes if sz]
            size = max(set(sizes), key=sizes.count) if sizes else None
        # export_height (the Export dialog's 720p/1440p/4K): that height at the clips' own aspect ratio.
        # x264 with yuv420p needs even sizes, so an odd result is rounded up to the next even number.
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
    def _crossfade_pair(
        ffmpeg_cmd: str, first: Path, second: Path, seconds: float, tmp_dir: Path, index: int,
        target_fps: Optional[float] = None,
    ) -> Optional[Path]:
        """Joins two muxed segments with a crossfade of `seconds` (the first
        one dissolves into the second) as ONE re-encoded segment, sized and
        timed like the first. Used between two legs joined at a return stop,
        into the outro, and wherever the editor sets a fade. Returns None if it
        can't be done (the caller then cuts as before)."""
        from services.tts.ttsengine import FFmpegManager

        try:
            first_len = FFmpegManager.get_media_duration(str(first))
            second_len = FFmpegManager.get_media_duration(str(second))
        except (RuntimeError, OSError) as exc:
            logger.warning("crossfade: could not probe '%s'/'%s': %s", first, second, exc)
            return None
        cap = cv2.VideoCapture(str(first))
        width, height = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = target_fps or cap.get(cv2.CAP_PROP_FPS) or 30.0
        cap.release()
        # The dissolve runs on EXTRA frames: the first clip's last frame is held
        # for `d` more seconds inside the dissolve only, so there is no visible
        # freeze before it. Never longer than half the second clip.
        d = min(float(seconds), second_len / 2.0)
        if width <= 0 or height <= 0 or d < 0.1:
            return None

        norm = (
            f"fps={fps:.3f},scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p"
        )
        graph = (
            f"[0:v]{norm},tpad=stop_mode=clone:stop_duration={d:.3f}[v0];[1:v]{norm}[v1];"
            f"[v0][v1]xfade=transition=fade:duration={d:.3f}:offset={first_len:.3f}[v];"
            # Sound is not faded: the second clip's voice starts at full volume as its picture begins to show.
            f"[0:a]atrim=end={first_len:.3f},asetpts=N/SR/TB,apad=whole_dur={first_len:.3f}[a0];"
            f"[a0][1:a]concat=n=2:v=0:a=1,apad[a]"
        )
        out = tmp_dir / f"seg_{index:04d}_fade.mp4"
        cmd = [
            ffmpeg_cmd, "-y", *tuning.ffmpeg_log_args(), "-i", str(first), "-i", str(second),
            "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            *tuning.ffmpeg_thread_args(),
            "-c:a", "aac", "-ar", "44100", "-ac", "2",
            "-shortest", "-video_track_timescale", str(_TIMESCALE), str(out),
        ]
        result = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
        if result.returncode != 0 or not out.exists():
            logger.warning("crossfade failed, cutting instead: %s", result.stderr[-400:])
            return None
        return out

    @staticmethod
    def _check_clips_exist(tracks: list) -> None:
        """[NOTE] [Editor] The strict pre-flight check, run BEFORE opening any files —
        catching a missing clip early gives a clear error instead of a
        partially-built concat manifest pointing at a file that doesn't exist."""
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
    def _mux_all_tracks(
        ffmpeg_cmd: str, tracks: list, tmp_dir: Path, target_size: Optional[Tuple[int, int]],
        target_fps: float, report: Callable[[float], None], mux_end: float,
    ) -> List[Path]:
        """Every track's video muxed with its own audio into one segment file each."""
        weights = [float(t.get("duration") or 0.0) or 1.0 for t in tracks]
        muxed_paths: List[Path] = []
        for i, track in enumerate(tracks):
            muxed_paths.append(VideoExporter._mux_track_for_concat(
                ffmpeg_cmd, Path(track["file_path"]).resolve(), track.get("audio_path"), tmp_dir, i,
                audio_offset=float(track.get("audio_offset") or 0.0), target_size=target_size,
                target_fps=target_fps,
                trim_in=float(track.get("trim_in") or 0.0),
                trim_out=float(track["trim_out"]) if track.get("trim_out") else None,
                volume=float(track.get("volume", 1.0)), muted=bool(track.get("muted")),
                extra_audio=track.get("extra_audio_path"),
                extra_volume=float(track.get("extra_audio_volume") if track.get("extra_audio_volume") is not None else 0.5),
                duration=float(track["duration"]) if track.get("duration") else None,
                content_shift=float(track.get("content_shift") or 0.0),
                end_hold=tuning.ENDING_HOLD_SECONDS
                if i == len(tracks) - 2 and Path(tracks[-1]["file_path"]).name == tuning.OUTRO_OUTPUT_FILENAME
                and Path(track["file_path"]).name != tuning.FINALE_OUTPUT_FILENAME else 0.0,
                fade_out=tuning.VIDEO_END_FADE_SECONDS if i == len(tracks) - 1 else 0.0,
            ))
            report(mux_end * sum(weights[: i + 1]) / sum(weights))
        return muxed_paths

    @staticmethod
    def _join_crossfades(
        ffmpeg_cmd: str, tracks: list, muxed_paths: List[Path], tmp_dir: Path, target_fps: float,
        report: Callable[[float], None], mux_end: float, join_end: float,
    ) -> List[Path]:
        """The segments with every track marked fade_into_next_seconds (see timeline_step)
        dissolved into the track after it: the pair becomes one segment."""
        joined_paths: List[Path] = []
        skip_next = False
        fades = [i for i, t in enumerate(tracks[:-1]) if float(t.get("fade_into_next_seconds") or 0.0) > 0]
        for i, muxed in enumerate(muxed_paths):
            if skip_next:
                skip_next = False
                continue
            fade = float(tracks[i].get("fade_into_next_seconds") or 0.0)
            if fade > 0 and i + 1 < len(muxed_paths):
                merged = VideoExporter._crossfade_pair(
                    ffmpeg_cmd, muxed, muxed_paths[i + 1], fade, tmp_dir, i, target_fps=target_fps
                )
                done = sum(1 for k in fades if k <= i)
                report(mux_end + (join_end - mux_end) * done / max(1, len(fades)))
                if merged is not None:
                    joined_paths.append(merged)
                    skip_next = True
                    continue
            joined_paths.append(muxed)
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
    ) -> str:
        """NLE Engine: Stitches atomic clips using strict absolute paths and pre-flight file checks.

        Every clip the pipeline produces stays silent, with its narration
        kept as a separate track in timeline_data (see runner.py) so a
        frontend editor can edit video and audio independently — this is
        the ONE place they're finally combined, muxing each track's own
        audio onto its video (see _mux_track_for_concat) right before
        concatenating, rather than baking audio into clips earlier in the
        pipeline where it could no longer be edited separately.
        """
        tracks = timeline_data.get("video_tracks", [])
        if not tracks:
            raise ValueError("Timeline data has no 'video_tracks' to stitch.")
        VideoExporter._check_clips_exist(tracks)

        output_dir = Path(output_path).parent
        output_dir.mkdir(parents=True, exist_ok=True)
        ffmpeg_cmd = VideoExporter._require_ffmpeg()
        VideoExporter._remove_stale_temp_folders(output_dir)
        # Beside the output, not in the system temp folder: the music/subtitle passes are renamed onto the
        # output, and Windows refuses a rename from C:'s temp folder to a project on another drive.
        tmp_dir = Path(tempfile.mkdtemp(prefix=".navivi_concat_", dir=output_dir))
        # Built beside the export and swapped in at the very end: a failed or cancelled export keeps the last
        # good video (the temp folder can be on another drive, where os.replace can't move it).
        partial = Path(output_path).with_name(f".{Path(output_path).stem}.partial{Path(output_path).suffix}")
        target_size = VideoExporter._timeline_size(timeline_data, tracks)
        target_fps = VideoExporter._timeline_fps(timeline_data)

        # Percent of the export each step takes, from a timed real export (clips ~25%,
        # crossfades ~22%, music ~1%, subtitle burn ~50%), so the bar moves at an even pace.
        report = on_progress or (lambda _pct: None)
        # checked up front, so an unusable logo reserves no progress for a burn and warns once
        timeline_data = {**timeline_data, "logo": _usable_logo(timeline_data.get("logo"))}
        burning = bool(VideoExporter._burn_cues(timeline_data) or timeline_data["logo"])
        mux_end, join_end, music_end = (26.0, 49.0, 50.0) if burning else (53.0, 97.0, 99.0)
        report(0.0)
        try:
            muxed_paths = VideoExporter._mux_all_tracks(ffmpeg_cmd, tracks, tmp_dir, target_size, target_fps, report, mux_end)
            muxed_paths = VideoExporter._join_crossfades(
                ffmpeg_cmd, tracks, muxed_paths, tmp_dir, target_fps, report, mux_end, join_end
            )
            VideoExporter._stitch_segments(ffmpeg_cmd, muxed_paths, output_dir, partial)

            report(join_end)
            VideoExporter._finish_timeline_output(
                ffmpeg_cmd, timeline_data, str(partial), tmp_dir,
                on_progress=lambda f: report(music_end + (100.0 - music_end) * f),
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
            Path(output_path).with_suffix(".srt").write_text(VideoExporter.cues_to_srt(cues), encoding="utf-8")
        except OSError as exc:  # the video is finished; a missing .srt must not fail the export
            logger.warning("could not write the .srt: %s", exc)

    @staticmethod
    def _mix_unlinked_audio(
        ffmpeg_cmd: str, timeline_data: dict, output_path: str, tmp_dir: Path,
        key: str = "unlinked_audio", code: str = "voice",
    ) -> None:
        """Narration the editor unlinked from its clip, or the sounds on its audio layers ("sounds", which also
        carry trimIn and length), each mixed in at its own timeline time."""
        heard = [
            x for x in timeline_data.get(key) or []
            if x.get("path") and float(x.get("volume", 1.0)) > 0.001
        ]
        items = [x for x in heard if Path(x["path"]).exists()]
        for x in heard:
            if x not in items:
                warn_user(code, Path(x["path"]).name)
        if not items:
            return
        cmd = [ffmpeg_cmd, "-y", *tuning.ffmpeg_log_args(), "-i", str(output_path)]
        chains = []
        for i, item in enumerate(items, start=1):
            cmd += ["-i", str(Path(item["path"]).resolve())]
            delay = int(round(max(0.0, float(item.get("start") or 0.0)) * 1000))
            cut = ""
            if "length" in item:
                cut = f"atrim=start={float(item.get('trimIn') or 0):.3f}:duration={float(item['length']):.3f},asetpts=PTS-STARTPTS,"
            chains.append(f"[{i}:a]{cut}adelay={delay}|{delay},volume={max(0.0, float(item.get('volume', 1.0))):.3f}[n{i}]")
        labels = "".join(f"[n{i}]" for i in range(1, len(items) + 1))
        graph = ";".join(chains) + f";[0:a]{labels}amix=inputs={len(items) + 1}:duration=first:normalize=0[a]"
        mixed = tmp_dir / "with_unlinked_audio.mp4"
        cmd += [
            "-filter_complex", graph, "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-ac", "2", str(mixed),
        ]
        result = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
        if result.returncode == 0 and mixed.exists():
            _replace_with_retry(str(mixed), str(output_path))
        else:
            logger.warning("%s skipped: %s", key, result.stderr[-400:])
            warn_user(code)

    @staticmethod
    def _finish_timeline_output(
        ffmpeg_cmd: str, timeline_data: dict, output_path: str, tmp_dir: Path,
        on_progress: Optional[Callable[[float], None]] = None,
    ) -> None:
        """Unlinked narration, music bed and burned subtitles, applied to the joined video in place."""
        VideoExporter._mix_unlinked_audio(ffmpeg_cmd, timeline_data, output_path, tmp_dir)
        # A pass of their own: a sound file ffmpeg can't read must not take the narration with it.
        VideoExporter._mix_unlinked_audio(ffmpeg_cmd, timeline_data, output_path, tmp_dir, "sounds", "sound")
        music = timeline_data.get("music") or {}
        music_path = music.get("path")
        if music_path and Path(music_path).exists():
            mixed = tmp_dir / "with_music.mp4"
            volume = max(0.0, float(music.get("volume", 0.25)))
            voice, bed, ducking = "[0:a]", "[m]", ""
            if music.get("duck"):  # the video's own sound, narration included, presses the music down
                voice, bed = "[v]", "[d]"
                ducking = f";[0:a]asplit=2[v][key];[m][key]sidechaincompress={tuning.MUSIC_DUCK_COMPRESSOR}[d]"
            result = subprocess.run(
                [
                    ffmpeg_cmd, "-y", *tuning.ffmpeg_log_args(), "-i", str(output_path),
                    "-stream_loop", "-1", "-i", str(music_path),
                    "-filter_complex",
                    f"[1:a]volume={volume:.3f}[m]{ducking};{voice}{bed}amix=inputs=2:duration=first:normalize=0[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-ac", "2",
                    "-shortest", str(mixed),
                ],
                capture_output=True, encoding="utf-8", errors="replace",
            )
            if result.returncode == 0 and mixed.exists():
                _replace_with_retry(str(mixed), str(output_path))
            else:
                logger.warning("music bed skipped: %s", result.stderr[-400:])
                warn_user("music")
        elif music_path:
            warn_user("music", Path(music_path).name)

        cues = VideoExporter._burn_cues(timeline_data)
        # Text-track items (e.g. the intro title) burn even when subtitles are off.
        pictures, texts = split_card_texts(timeline_data.get("texts") or [])
        pictures = overlay_pictures(timeline_data.get("overlays") or []) + pictures  # under the cards, as the preview draws them
        texts = [
            x for x in texts
            if str((x.get("title") or {}).get("text", "")).strip()
            or str((x.get("subtitle") or {}).get("text", "")).strip()
        ]
        logo = _usable_logo(timeline_data.get("logo"))
        if cues or texts or pictures or logo:
            ass = None
            if cues or texts or pictures:
                ass = write_caption_ass(
                    cues, timeline_data.get("caption_style"), VideoExporter._video_size(Path(output_path)),
                    tmp_dir / "subtitles.ass", texts=texts,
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
        """NLE Engine: Burns an .srt or .ass subtitle file permanently into a video track (Cross-Platform Safe).
        `pictures`: text items drawn as their picture (split_card_texts), laid over under the captions.
        `logo`: the project's logo (see logo_overlay), laid over everything; no subtitle file is needed then."""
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
            size = VideoExporter._video_size(video_path) or (1920, 1080)
            inputs = [arg for item in pictures or [] for arg in _picture_input(item)]
            graph = _overlay_graph(pictures, size[1] / 1080, sub_filter) if pictures else f"[0:v]{sub_filter}[v]"
            if logo:
                inputs += ["-i", str(logo["file"])]
                graph = graph[: -len("[v]")] + "[captioned];" + _logo_chain("captioned", len(pictures or []) + 1, logo, size)
            filters = ["-filter_complex", graph, "-map", "[v]", "-map", "0:a?"]
        else:
            inputs, filters = [], ["-vf", sub_filter]
        # The joined clips differ in their colour tags, and ffmpeg restarts its filters at each change: a card's
        # one-frame picture (or the logo) is then gone for the rest of the video.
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
        """Scales a clip up to target_width x target_height via ffmpeg's CPU
        lanczos filter (no GPU/VRAM cost — unlike ComfyUI's own upscaler,
        this doesn't compete with attraction-video generation for the 8GB
        VRAM budget). Used to bring ComfyUI attraction clips (rendered at a
        lower resolution to fit VRAM) up to match the 1920x1080 map/waypoint
        clips before they're combined, since nothing else in the pipeline
        reconciles mismatched clip resolutions.
        """
        # [NOTE] [Editor] CPU lanczos scale keeps this off the GPU so it doesn't
        # contend with ComfyUI's attraction-video generation for the 8GB VRAM budget.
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
        """Burns a single always-on text label (e.g. an attraction clip's
        place name) into a video for its entire duration. Reuses the same
        subtitles-filter approach as burn_subtitles/introclip's title card —
        one big single-cue .srt spanning the whole clip instead of many
        timed lines — rather than introducing a second burn-in mechanism."""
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
                # Mild luma-only unsharp mask — just enough to counter a
                # lanczos upscale's softening, not a stylistic sharpen.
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
        """Fuses duration-fit + upscale + label burn into one ffmpeg pass.

        `denoise`: an ffmpeg filter run first, at the clip's own size (tuning.ATTRACTION_DENOISE).

        Combines what used to be up to three sequential ffmpeg re-encodes
        — trim_video_duration, upscale_video, and burn_static_label, each a
        full decode+encode pass over the same clip — into a single filter
        graph and a single encode. Pass only the stages actually needed;
        omitting all of them is just a (still single-pass) re-encode/copy.

        trim_to and hold_to are mutually exclusive: trim_to hard-cuts the
        tail (same as trim_video_duration); hold_to plays the clip at its
        natural speed and then freezes/clones the final frame (ffmpeg's
        tpad) to pad out the remaining gap — motion stays at normal speed,
        only the padding is static. There's deliberately no time-scaling
        (setpts) option here — stretching the WHOLE clip in slow motion
        would visibly exaggerate any motion instability in a generated
        clip, so an overlong/underlong clip is always trimmed or
        freeze-held, never sped up or slowed down. scale_to applies a
        lanczos resize; sharpen adds a mild unsharp pass right after it to
        claw back some of the perceived softness a lanczos upscale
        introduces. label_text burns a full-duration top-left caption (see
        burn_static_label) using the SAME output duration as trim_to/
        hold_to, so the label's .srt cue doesn't have to be probed against
        a not-yet-written file.
        """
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

