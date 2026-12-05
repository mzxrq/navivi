"""The course overview's permit warning ({permit}, a stop's `permitNote`): the map dims around the places that need
one and a banner beside them says what to get."""
from typing import List, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from services import tuning, video_text
from services.mapfetcher.graphicengine.glyphs import drawable

from .notice_callouts import _free_spot

Point = Tuple[float, float]
Box = Tuple[float, float, float, float]


def _ease(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def _wrap(draw, text: str, font, width: float) -> List[str]:
    # Words where the text has spaces, single characters for Japanese.
    units = [w + " " for w in text.split(" ")] if " " in text else list(text)
    lines, line = [], ""
    for unit in units:
        if line and draw.textlength((line + unit).rstrip(), font=font) > width:
            lines.append(line.rstrip())
            line = ""
        line += unit
    return lines + [line.rstrip()]


def _shadow_px(s: float) -> int:
    return int(24 * s)


def banner_sprite(graphics, note: str, s: float) -> np.ndarray:
    """The warning banner (BGRA), drawn like the stop-by notices: an amber titled ribbon over a card with a double
    amber frame, a warning sign and the note. `s` is the frame height / 1080."""
    title_font = graphics._card_font(graphics.FONT_CANDIDATES_BOLD, int(tuning.PERMIT_TITLE_FONT_PX * s))
    font = graphics._card_font(graphics.FONT_CANDIDATES_BOLD, int(tuning.PERMIT_NOTE_FONT_PX * s))
    title = drawable(video_text.current_labels()["permit_notice_title"])
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    lines = _wrap(probe, drawable(note), font, tuning.PERMIT_NOTE_MAX_WIDTH_PX * s)
    line_h, icon = int(font.size * 1.4), int(54 * s)
    pad, gap, shadow, fold = int(26 * s), int(18 * s), _shadow_px(s), int(10 * s)
    ribbon_h, overlap = int(46 * s), int(14 * s)
    title_w = int(probe.textlength(title, font=title_font)) + int(48 * s)
    text_w = int(max(probe.textlength(line, font=font) for line in lines))
    body_w = max(pad + icon + gap + text_w + pad, title_w + int(40 * s))
    body_h = overlap + 2 * int(20 * s) + max(icon, line_h * len(lines))
    x0, y0 = shadow + fold, shadow + ribbon_h - overlap
    body = (x0, y0, x0 + body_w, y0 + body_h)
    ribbon = (x0 - fold, shadow, x0 - fold + title_w, shadow + ribbon_h)
    size = (body[2] + shadow, body[3] + shadow)

    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    under = Image.new("RGBA", size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(under)
    sd.rounded_rectangle((body[0], body[1] + 6, body[2], body[3] + 8), radius=int(20 * s), fill=(0, 0, 0, 90))
    sd.rounded_rectangle((ribbon[0], ribbon[1] + 4, ribbon[2], ribbon[3] + 6), radius=int(12 * s), fill=(0, 0, 0, 60))
    layer.alpha_composite(under.filter(ImageFilter.GaussianBlur(radius=10 * s)))
    d = ImageDraw.Draw(layer)

    amber = tuple(reversed(tuning.PERMIT_PIN_COLOR))
    fill, text = getattr(graphics.hud, "stopby_notice_colors", None) or ((255, 251, 240, 255), (50, 38, 20, 255))
    d.rounded_rectangle(body, radius=int(18 * s), fill=fill, outline=amber + (255,), width=max(2, int(5 * s)))
    inset = int(10 * s)
    d.rounded_rectangle((body[0] + inset, body[1] + inset, body[2] - inset, body[3] - inset), radius=int(10 * s),
                        outline=amber + (110,), width=max(1, int(2 * s)))

    cy = (body[1] + overlap + body[3]) // 2
    ix = body[0] + pad
    sign = [(ix + icon // 2, cy - icon // 2), (ix + icon, cy + icon // 2 - 2), (ix, cy + icon // 2 - 2)]
    d.polygon(sign, fill=amber + (255,))
    d.line(sign + sign[:2], fill=amber + (255,), width=max(2, int(6 * s)), joint="curve")  # rounds the corners
    mid, bar = ix + icon // 2, max(2, int(3.5 * s))
    d.rounded_rectangle((mid - bar, cy - int(11 * s), mid + bar, cy + int(9 * s)), radius=bar, fill=(255, 255, 255, 255))
    d.ellipse((mid - bar, cy + int(14 * s), mid + bar, cy + int(14 * s) + 2 * bar), fill=(255, 255, 255, 255))

    tx, ty = ix + icon + gap, cy - line_h * len(lines) // 2
    for line in lines:
        box = d.textbbox((0, 0), line, font=font)
        d.text((tx, ty + (line_h - box[3] - box[1]) // 2), line, font=font, fill=text)
        ty += line_h

    dark = tuple(int(c * 0.6) for c in amber)
    d.polygon([(ribbon[0], ribbon[3]), (ribbon[0] + fold, ribbon[3]), (ribbon[0] + fold, ribbon[3] + fold)],
              fill=dark + (255,))
    d.rounded_rectangle(ribbon, radius=int(10 * s), fill=amber + (255,))
    box = d.textbbox((0, 0), title, font=title_font)
    d.text((ribbon[0] + int(24 * s), (ribbon[1] + ribbon[3]) // 2 - (box[1] + box[3]) // 2), title, font=title_font,
           fill=(255, 255, 255, 255), stroke_width=max(1, int(s)), stroke_fill=dark + (255,))
    return np.array(layer)[:, :, [2, 1, 0, 3]]


def banner_spot(
    pin: Point, size: Tuple[int, int], taken: List[Box], route: List[Box], w: int, h: int, gap: float, edge: int,
) -> Tuple[int, int]:
    """The spot for a `size` banner nearest `pin`, `edge` px or more inside the frame, that covers the least of
    `taken` (none, where there is room) and, among those, the least of the route."""
    bw, bh = size
    best = None
    for step in range(1, 31):  # far enough to get past a card to open water
        r = gap * step
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)):
            x = min(max(pin[0] + dx * (r + bw / 2) - bw / 2, edge), w - bw - edge)
            y = min(max(pin[1] + dy * (r + bh / 2) - bh / 2, edge), h - bh - edge)
            covered = [
                sum(max(0.0, min(x + bw, b[2]) - max(x, b[0])) * max(0.0, min(y + bh, b[3]) - max(y, b[1]))
                    for b in boxes) for boxes in (taken, route)]
            score = (*covered, (x + bw / 2 - pin[0]) ** 2 + (y + bh / 2 - pin[1]) ** 2)
            if best is None or score < best[0]:
                best = (score, (int(x), int(y)))
    return best[1]


class PermitCallout:
    """`places`: (pin, note, card box or None) per place needing a permit; `at`: when the warning comes in."""

    def __init__(
        self, graphics, places: List[Tuple], taken: List[Box], w: int, h: int, at: float, route: List[Box] = (),
    ):
        self.graphics, self.at, self.k = graphics, at, h / 1080.0
        spot = int(tuning.PERMIT_SPOT_RADIUS_PX * self.k)
        mask = np.zeros((h, w), np.uint8)
        for pin, _note, card in places:
            cv2.circle(mask, (int(pin[0]), int(pin[1])), spot, 255, -1)
            if card is not None:
                cv2.rectangle(mask, (int(card[0]), int(card[1])), (int(card[2]), int(card[3])), 255, -1)
        edge, clear = _shadow_px(self.k), tuning.PERMIT_CLEARANCE_PX * self.k
        taken = [(x0 - clear, y0 - clear, x1 + clear, y1 + clear) for x0, y0, x1, y1 in taken]
        self.banners = []
        self.radius = float(graphics.marker_radius)
        self.pins = [p[0] for p in places]
        r, apart = self.radius, 60 * self.k  # room round each pin for its pulsing ring
        taken += [(px - r - apart, py - 2.5 * r - apart, px + r + apart, py + r + apart) for px, py in self.pins]
        for note in dict.fromkeys(p[1] for p in places):  # one banner per distinct note, by its first place
            pin = next(p[0] for p in places if p[1] == note)
            sprite = banner_sprite(graphics, note, self.k)
            bh, bw = sprite.shape[:2]
            seen = (bw - 2 * edge, bh - 2 * edge)  # without the shadow's margin, which may lie over anything
            x, y = _free_spot(pin, seen, taken, route, w, h, edge, 0)
            taken.append((x - clear, y - clear, x + seen[0] + clear, y + seen[1] + clear))
            self.banners.append((sprite, x - edge, y - edge))
            cv2.rectangle(mask, (x, y), (x + seen[0], y + seen[1]), 255, -1)
        blur = 2 * int(spot * 0.6) + 1
        self.outside = (1.0 - cv2.GaussianBlur(mask, (blur, blur), 0).astype(np.float32) / 255.0)[..., None]

    def _point_at_places(self, frame: np.ndarray, t: float, u: float) -> None:
        """A ring pulsing out of the pin of every place needing the permit, faded in by `u`."""
        amber = tuple(int(c) for c in tuning.PERMIT_PIN_COLOR)
        beat = ((t - self.at) / tuning.PERMIT_PULSE_SECONDS) % 1.0
        ring = frame.copy()
        for px, py in self.pins:
            cv2.circle(ring, (int(px), int(py - 1.8 * self.radius)), int(self.radius * (1.3 + 1.7 * beat)), amber,
                       max(2, int(7 * self.k)), cv2.LINE_AA)
        fade = u * (1.0 - beat)
        cv2.addWeighted(ring, fade, frame, 1.0 - fade, 0, dst=frame)

    def draw(self, frame: np.ndarray, t: float) -> np.ndarray:
        u = _ease((t - self.at) / tuning.PERMIT_FADE_SECONDS)
        if u <= 0:
            return frame
        frame = (frame * (1.0 - u * tuning.PERMIT_DIM * self.outside)).astype(np.uint8)
        self._point_at_places(frame, t, u)
        for sprite, x, y in self.banners:
            shown = sprite.copy()
            shown[:, :, 3] = (shown[:, :, 3] * u).astype(np.uint8)
            self.graphics.sprites.blit_sprite(frame, shown, (0, 0), x, int(y + (1 - u) * 14 * self.k))
        return frame
