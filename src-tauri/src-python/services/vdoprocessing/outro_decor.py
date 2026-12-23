"""Ink drawings behind the scrapbook ending's photos (settings.outro_decor), in the style of its heading's hills."""
import random
from typing import List, Tuple

import numpy as np
from PIL import Image, ImageDraw

from services import tuning

_ZOOM = 2  # drawn at 2x and shrunk, so the edges stay smooth
_INK = (150, 118, 96)
_RED = tuning.OUTRO_SCRAPBOOK_STAMP_COLOR
_WALL = (186, 74, 56)  # the hall's vermilion, faded
_PAPER = (250, 246, 238)
_WATER = (253, 251, 247)


def _smooth(points: List[Tuple[float, float]], closed: bool = False, steps: int = 10) -> List[Tuple[float, float]]:
    """A Catmull-Rom curve through `points`."""
    p = np.asarray(points, float)
    p = np.vstack([p[-1], p, p[0], p[1]]) if closed else np.vstack([p[0], p, p[-1]])
    t = np.linspace(0, 1, steps, endpoint=False)[:, None]
    out = [0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3)
           for a, b, c, d in zip(p, p[1:], p[2:], p[3:])]
    return [tuple(q) for q in np.vstack([*out, p[-2:-1]])]


class _Pen:
    """Draws in a sketch's own units, placed on the page at `origin` and `scale` (frame px)."""

    def __init__(self, size: Tuple[int, int], origin: Tuple[float, float], scale: float, k: float):
        self.img = Image.new("RGBA", (size[0] * _ZOOM, size[1] * _ZOOM), (0, 0, 0, 0))
        self.origin, self.scale, self.k = origin, scale, k

    def at(self, points):
        return [((self.origin[0] + x * self.scale) * _ZOOM, (self.origin[1] + y * self.scale) * _ZOOM) for x, y in points]

    def fill(self, points, color, alpha: int):
        layer = Image.new("RGBA", self.img.size, (*color, 0))
        ImageDraw.Draw(layer).polygon(self.at(points), fill=(*color, alpha))
        self.img.alpha_composite(layer)

    def line(self, points, alpha: int = 170, px: float = 2.2, color=_INK):
        ImageDraw.Draw(self.img).line(self.at(points), fill=(*color, alpha), width=max(1, round(px * self.k * _ZOOM)), joint="curve")

    def shape(self, points, color, alpha: int, edge: int = 170, px: float = 2.2, paper: bool = True):
        if paper:  # hides what is behind it
            self.fill(points, _PAPER, 255)
        self.fill(points, color, alpha)
        self.line([*points, points[0]], edge, px)

    def text(self, xy, text: str, px: float):
        from services.vdoprocessing.outrocard import _GraphicsEngineBase, _load_font

        font = _load_font(_GraphicsEngineBase.FONT_CANDIDATES_BOLD, max(6, round(px * self.scale * _ZOOM)))
        ImageDraw.Draw(self.img).text(self.at([xy])[0], text, font=font, fill=(*_INK, 235), anchor="mm")

    def done(self, size: Tuple[int, int]) -> Image.Image:
        return self.img.resize(size, Image.LANCZOS)


def _maple(pen: _Pen) -> None:
    rng = random.Random(8)
    for cx, cy, rx, ry, a in ((250, 60, 120, 55, 34), (150, 95, 95, 50, 28), (350, 110, 90, 45, 30), (245, 130, 130, 42, 24), (84, 160, 62, 30, 28), (392, 172, 52, 30, 28)):
        blob = [(cx + rx * (1 + rng.uniform(-0.14, 0.14)) * np.cos(q), cy + ry * (1 + rng.uniform(-0.2, 0.2)) * np.sin(q))
                for q in np.linspace(0, 2 * np.pi, 12, endpoint=False)]
        pen.fill(_smooth(blob, closed=True), _RED, a)
    trunk_l = [(48, 480), (72, 438), (112, 392), (140, 330), (164, 262), (200, 178), (222, 110), (236, 40)]
    trunk_r = [(82, 484), (104, 446), (140, 402), (160, 340), (180, 270), (212, 184), (230, 114), (240, 42)]
    pen.shape(_smooth(trunk_l) + _smooth(trunk_r)[::-1], _INK, 90, 180, 2)
    for branch in (
        [(150, 356), (205, 300), (250, 240), (278, 176), (330, 140), (396, 128)], [(262, 212), (300, 200), (352, 192), (400, 176)],
        [(206, 172), (180, 120), (150, 84), (110, 66)], [(224, 112), (262, 74), (300, 40)], [(176, 272), (140, 210), (100, 170), (66, 156)],
        [(278, 176), (290, 120), (326, 84)],
    ):
        pen.line(_smooth(branch), 170, 3)
    for _ in range(120):  # small three-fingered leaves
        cx, cy, rx, ry = rng.choice(((250, 60, 118, 52), (150, 95, 92, 48), (350, 110, 86, 42), (245, 135, 128, 40), (84, 160, 58, 28), (392, 172, 48, 28)))
        x, y, turn, r = cx + rng.uniform(-1, 1) * rx, cy + rng.uniform(-1, 1) * ry, rng.uniform(0, 6.28), rng.uniform(5, 8)
        for a in (-0.75, 0, 0.75):
            pen.line([(x, y), (x + r * np.cos(turn + a), y + r * np.sin(turn + a))], 150, 2, _RED)


def _temple(size: Tuple[int, int], k: float) -> Image.Image:
    """The red hall of Shipporyu-ji under its maple, bottom left (units: the reference photo's pixels)."""
    pen = _Pen(size, (4 * k, size[1] - 410 * k), 0.665 * k, k)
    # Side wall, then the front with its posts, sign and open doorway.
    pen.shape([(296, 366), (326, 372), (326, 544), (296, 556)], _WALL, 105)
    for x in (306, 316):
        pen.line([(x, 382), (x, 548)], 110, 1.6)
    pen.shape([(82, 366), (296, 366), (296, 556), (82, 556)], _WALL, 78)
    for x in (92, 146, 246, 286):
        pen.line([(x, 372), (x, 556)], 150, 2)
    pen.line([(82, 466), (296, 466)], 150, 2)
    pen.shape([(156, 476), (236, 476), (236, 556), (156, 556)], _INK, 130)
    for x in (120, 133, 259, 272):
        pen.line([(x, 470), (x, 556)], 100, 1.5)
    pen.line(_smooth([(152, 472), (174, 485), (196, 473), (218, 485), (240, 472)]), 190, 3)  # sacred rope
    for x in (174, 196, 218):
        pen.line([(x, 482), (x - 4, 490), (x + 3, 495), (x - 2, 503)], 220, 2, _PAPER)
    pen.shape([(148, 426), (242, 426), (242, 456), (148, 456)], _INK, 60)
    # Lower roof with lifted corners, its eave, then the gable.
    eave = _smooth([(0, 346), (60, 354), (190, 358), (310, 352), (384, 332)])
    pen.shape(_smooth([(0, 346), (52, 330), (104, 312)]) + _smooth([(300, 308), (340, 322), (384, 332)]) + eave[::-1], _INK, 95)
    under = [(x, y + 13) for x, y in eave]
    pen.shape(eave + under[::-1], _WALL, 135, 160, 1.8)
    for i in range(1, 15):
        x = 104 + 14 * (i - 0.5)
        pen.line([(x, 313), (192 + (x - 202) * 1.75, 352)], 80, 1.4)
    pen.shape([(118, 318), (207, 262), (290, 314)], _WALL, 40)
    for x in range(142, 274, 11):
        pen.line([(x, 316), (x, 262 + abs(x - 207) * 0.63 + 6)], 100, 1.4)
    gable = _smooth([(92, 324), (152, 296), (207, 244), (262, 292), (316, 318)])
    pen.shape(gable + [(x, y + 11) for x, y in gable][::-1], _WALL, 150, 180, 2)
    pen.line([(207, 230), (207, 258)], 190, 5)
    # Banner on its pole.
    pen.line([(386, 340), (386, 556)], 180, 3)
    pen.shape([(390, 350), (424, 352), (422, 548), (390, 546)], _PAPER, 255, 160, 2)
    for i, ch in enumerate(tuning.OUTRO_DECOR_BANNER_TEXT):
        pen.text((407, 378 + i * 46), ch, 27)
    _maple(pen)
    for rock in (
        [(0, 500), (30, 470), (78, 476), (104, 512), (112, 562), (0, 562)],
        [(100, 562), (108, 512), (136, 490), (160, 516), (166, 562)],
    ):
        pen.shape(rock[:1] + _smooth(rock[:-1]) + rock[-1:], _INK, 75)
    pen.line(_smooth([(34, 484), (48, 510), (44, 540)]), 110, 1.8)
    pen.line(_smooth([(132, 504), (126, 528), (138, 550)]), 110, 1.8)
    pen.line(_smooth([(0, 562), (150, 565), (300, 560), (440, 563)]), 150, 2.2)
    return pen.done(size)


def _strands(pen: _Pen, left, right, count: int, rng: random.Random, alpha: int = 105) -> None:
    """Broken lines running down the water between its two banks."""
    left, right = np.asarray(left), np.asarray(right)
    for i in range(count):
        f, at = (i + 0.7) / (count + 0.4), rng.randint(0, 5)
        while at < len(left) - 4:
            end = min(len(left), at + rng.randint(12, 26))
            pen.line([tuple(p) for p in left[at:end] * (1 - f) + right[at:end] * f], alpha, 1.6)
            at = end + rng.randint(2, 5)


def _falls(size: Tuple[int, int], k: float) -> Image.Image:
    """The slanting fall over dark ledges into its pool, bottom right (units: the reference photo's pixels)."""
    pen = _Pen(size, (size[0] - 278 * k, size[1] - 418 * k), 0.76 * k, k)
    rng = random.Random(5)
    for x, lean, w in ((70, -26, 7), (128, 14, 5), (238, -8, 5), (292, 10, 6)):  # trees up the bank
        pen.shape([(x - w, 128), (x + lean - w * 0.6, 0), (x + lean + w * 0.6, 0), (x + w, 128)], _INK, 45, 95, 1.6, paper=False)
    ledges = (  # back to front: (top edge, foot y, fill)
        ([(204, 176), (218, 116), (250, 88), (300, 80), (344, 96), (390, 92)], 196, 50),
        ([(0, 150), (44, 126), (110, 132), (172, 158), (214, 176), (236, 188)], 290, 62),
        ([(204, 196), (246, 176), (306, 170), (390, 164)], 290, 58),
        ([(0, 262), (60, 254), (128, 262), (190, 268), (270, 262), (330, 270), (390, 264)], 372, 88),
        ([(0, 338), (52, 332), (110, 344), (190, 340), (262, 346), (330, 336), (390, 344)], 452, 108),
    )
    for top, foot, a in ledges:
        edge = _smooth(top)
        pen.shape([*edge, (top[-1][0], foot), (top[0][0], foot)], _INK, a, 0)
        pen.line(edge, 175, 2.2)
        for _ in range(9):  # cracks, mostly level as the beds lie
            x, y = rng.uniform(top[0][0] + 6, top[-1][0] - 50), rng.uniform(max(q[1] for q in top) + 8, foot - 14)
            pen.line(_smooth([(x, y), (x + rng.uniform(16, 26), y + rng.uniform(-4, 4)), (x + rng.uniform(34, 52), y + rng.uniform(-3, 8))]), 120, 1.6)
    # The small fall higher up.
    a, b = _smooth([(306, 104), (308, 128), (302, 166)]), _smooth([(330, 104), (333, 128), (340, 166)])
    pen.shape(a + b[::-1], _WATER, 255, 0)
    _strands(pen, a, b, 3, rng)
    # Pool under everything, then the two streams.
    pool = _smooth([(0, 424), (70, 414), (160, 420), (226, 436), (250, 470), (200, 506), (90, 516), (0, 512)])
    pen.shape(pool, _INK, 16, 130, 2)
    left = _smooth([(178, 190), (164, 226), (142, 290), (122, 352), (98, 414), (54, 456)], steps=14)
    right = _smooth([(202, 190), (194, 226), (182, 290), (174, 352), (172, 414), (190, 456)], steps=14)
    side_l, side_r = _smooth([(214, 206), (206, 236), (202, 268)]), _smooth([(236, 204), (232, 236), (226, 268)])
    pen.shape(side_l + side_r[::-1], _WATER, 255, 0)
    _strands(pen, side_l, side_r, 3, rng)
    pen.shape(left + right[::-1], _WATER, 255, 0)
    pen.line(left[:-12], 150, 2)
    pen.line(right[:-12], 150, 2)
    _strands(pen, left, right, 8, rng)
    for x, y, r in ((58, 458, 15), (184, 458, 15), (88, 464, 19), (156, 464, 19), (122, 470, 23)):  # spray
        for q, alpha in ((1.0, 150), (0.6, 110)):
            arc = [(x + r * q * np.cos(t), y - r * q * np.sin(t)) for t in np.linspace(0, np.pi, 16)]
            if q == 1.0:
                pen.fill(arc, _WATER, 255)
            pen.line(arc, alpha, 1.8)
    for x0, x1, y in ((34, 214, 482), (60, 190, 494), (92, 168, 505)):
        pen.line(_smooth([(x0, y), ((x0 * 2 + x1) / 3, y + 4), ((x0 + x1 * 2) / 3, y - 1), (x1, y + 3)]), 110, 1.8)
    # The mossy boulders in front.
    for rock in ([(222, 520), (236, 470), (288, 440), (340, 446), (390, 430)], [(96, 524), (150, 500), (232, 492), (300, 502), (390, 488)]):
        edge = _smooth(rock)
        pen.shape([*edge, (390, 530), (rock[0][0], 530)], _INK, 62, 0)
        pen.line(edge, 175, 2.2)
    pen.line(_smooth([(286, 456), (300, 474), (292, 488)]), 110, 1.7)
    img = pen.img
    # Fades out to the left, up and at the very bottom, as the hills do.
    alpha = np.asarray(img.getchannel("A"), np.float32)
    x0, y0 = (v * _ZOOM for v in pen.origin)
    xs, ys = np.arange(img.width) - x0, np.arange(img.height)[:, None] - y0
    fade = np.clip(xs / (46 * k * _ZOOM), 0, 1) * np.clip(ys / (90 * k * _ZOOM), 0, 1) * np.clip((img.height - ys - y0) / (34 * k * _ZOOM), 0, 1)
    img.putalpha(Image.fromarray((alpha * fade).astype(np.uint8)))
    return pen.done(size)


def draw(name: str, size: Tuple[int, int], k: float) -> Image.Image:
    """The whole page's decoration `name`, see-through where nothing is drawn; an unknown name draws nothing."""
    page = Image.new("RGBA", size, (0, 0, 0, 0))
    if name == "shipporyuji":
        page.alpha_composite(_temple(size, k))
        page.alpha_composite(_falls(size, k))
    return page
