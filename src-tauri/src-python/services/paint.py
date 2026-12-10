"""A banner's or section's paint (fill, outline, shadow, tint) and a page's background fill: the rules, and the
pictures ffmpeg stacks for a section. src/features/page/paint.ts refuses the same values."""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from services import shapes

_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
_EDGES = ("bottom", "top", "left", "right")
_SHADOW_ALPHA, _SHADOW_BLUR, _SHADOW_DROP, SHADOW_PAD = 120, 18, 8, 48  # px of a 1080-high frame
_BOX = {"kind": "polygon", "points": [[0, 0], [1, 0], [1, 1], [0, 1]]}


def _color(value) -> bool:
    return isinstance(value, str) and bool(_COLOR.fullmatch(value))


def _number(value, top: float) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= top


def fill_problem(fill) -> Optional[str]:
    if not isinstance(fill, dict) or not _color(fill.get("color")):
        return "a fill needs a #rrggbb color"
    if "color2" in fill and not _color(fill["color2"]):
        return "a fill's second color must be #rrggbb"
    if not _number(fill.get("angle", 0), 360):
        return "a fill's angle must be 0-360"
    return None


def problem(paint) -> Optional[str]:
    """What is wrong with `paint`, or None when it can be used."""
    if not isinstance(paint, dict):
        return "paint must be an object"
    if "fill" in paint and fill_problem(paint["fill"]):
        return fill_problem(paint["fill"])
    stroke = paint.get("stroke", {"color": "#000000", "width": 0})
    if not isinstance(stroke, dict) or not _color(stroke.get("color")) or not _number(stroke.get("width"), 40):
        return "an outline needs a #rrggbb color and a width of 0-40"
    if not isinstance(paint.get("shadow", False), bool):
        return "shadow must be true or false"
    if "tint" in paint:
        tint = paint["tint"]
        if not (isinstance(tint, dict) and _color(tint.get("color")) and tint.get("from") in _EDGES
                and _number(tint.get("size"), 1) and _number(tint.get("strength"), 1)):
            return "a tint needs a color, an edge, and a size and strength of 0-1"
    return None


def _rgb(color: str) -> tuple:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def background(fill: dict, size: tuple, out: Path) -> Path:
    """The page's background picture; the angle runs as CSS linear-gradient(angle + 90deg) does."""
    w, h = size
    first = np.array(_rgb(fill["color"]), float)
    second = np.array(_rgb(fill.get("color2", fill["color"])), float)
    a = math.radians(fill.get("angle", 0))
    x, y = np.meshgrid(np.arange(w) - (w - 1) / 2, np.arange(h) - (h - 1) / 2)
    share = np.clip((x * math.cos(a) + y * math.sin(a)) / (w * abs(math.cos(a)) + h * abs(math.sin(a))) + 0.5, 0, 1)
    Image.fromarray((first + (second - first) * share[..., None]).round().astype("uint8"), "RGB").save(out)
    return out


def mask(shape: Optional[dict], box: tuple) -> Image.Image:
    """Gray, `box` size, white inside the shape (a rectangle without one): drawn 4x and scaled down for smooth edges."""
    big = Image.new("L", (box[0] * 4, box[1] * 4), 0)
    if shape:
        ImageDraw.Draw(big).polygon(shapes.outline(shape, *big.size), fill=255)
    else:
        big.paste(255, (0, 0, *big.size))
    return big.resize(box, Image.LANCZOS)


def over(paint: dict, shape: Optional[dict], box: tuple, factor: float, out: Path) -> Optional[Path]:
    """The tint and the outline over a section's picture, clipped to its shape; None when it has neither.
    `factor`: frame height / 1080."""
    w, h = box
    layer = Image.new("RGBA", box, (0, 0, 0, 0))
    tint = paint.get("tint")
    if tint and tint["size"] and tint["strength"]:
        across = tint["from"] in ("left", "right")
        length = w if across else h
        away = np.arange(length) if tint["from"] in ("left", "top") else np.arange(length)[::-1]
        ramp = np.clip(1 - (away + 0.5) / (tint["size"] * length), 0, 1) * tint["strength"] * 255
        alpha = np.tile(ramp, (h, 1)) if across else np.tile(ramp[:, None], (1, w))
        colored = Image.new("RGBA", box, _rgb(tint["color"]) + (0,))
        colored.putalpha(Image.fromarray(alpha.round().astype("uint8"), "L"))
        layer = colored
    stroke = paint.get("stroke")
    if stroke and stroke["width"]:
        width = max(1, round(stroke["width"] * factor))
        points = shapes.outline(shape or _BOX, w * 4, h * 4)
        edge = Image.new("RGBA", (w * 4, h * 4), _rgb(stroke["color"]) + (0,))
        # twice as wide, centered on the outline: the mask below keeps the inner half
        ImageDraw.Draw(edge).line(points + points[:2], fill=_rgb(stroke["color"]) + (255,), width=width * 8, joint="curve")
        layer = Image.alpha_composite(layer, edge.resize(box, Image.LANCZOS))
    if layer.getbbox() is None:
        return None
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask(shape, box)))
    layer.save(out)
    return out


def shadow(shape: Optional[dict], box: tuple, factor: float, out: Path) -> tuple:
    """(picture, pad): the shadow of the shape, `pad` px bigger than the box on every side."""
    pad = round(SHADOW_PAD * factor)
    alpha = Image.new("L", (box[0] + 2 * pad, box[1] + 2 * pad), 0)
    alpha.paste(mask(shape, box).point(lambda v: v * _SHADOW_ALPHA // 255), (pad, pad + round(_SHADOW_DROP * factor)))
    layer = Image.new("RGBA", alpha.size, (0, 0, 0, 0))
    layer.putalpha(alpha.filter(ImageFilter.GaussianBlur(_SHADOW_BLUR * factor)))
    layer.save(out)
    return out, pad
