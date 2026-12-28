# Notes: .agents/pymap/services/vdoprocessing/pydeckrecorder/pin_icons.md

from __future__ import annotations

import math
import urllib.parse
from html import escape
from typing import Dict, List, Optional, Tuple

import pydeck as pdk

from services import tuning
from services.mapfetcher.graphicengine.pinimage import deck_icon


_CLOSED_DOT_URL = "data:image/svg+xml;charset=utf-8," + urllib.parse.quote(
    '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
    f'<circle cx="32" cy="32" r="28" fill="{"#%02x%02x%02x" % tuple(reversed(tuning.CLOSED_PIN_COLOR))}" '
    'stroke="#ffffff" stroke-width="5"/>'
    '<path d="M21 21 L43 43 M43 21 L21 43" stroke="#ffffff" stroke-width="7" stroke-linecap="round"/></svg>'
)


def _landmark_layers(
    landmarks: List[Dict], id_prefix: str = "stopby", white_dot: bool = False,
    avoid: Optional[List[Tuple[float, float]]] = None, mpp: Optional[float] = None,
    space: Optional["LabelSpace"] = None,
) -> List[pdk.Layer]:
    if not landmarks:
        return []
    dots = [{"lon": lm["lon"], "lat": lm["lat"]} for lm in landmarks if not lm.get("inaccessible")]
    closed = [
        {"lon": lm["lon"], "lat": lm["lat"], "icon": {"url": _CLOSED_DOT_URL, "width": 64, "height": 64, "anchorY": 32}}
        for lm in landmarks if lm.get("inaccessible")
    ]
    # white_dot: residential's white-with-dark-ring marker (was the callout's dot).
    dot_layer = pdk.Layer(
        "ScatterplotLayer", id=f"{id_prefix}-dots", data=dots,
        get_position="[lon, lat]", get_fill_color=[255, 255, 255, 255],
        radius_units="'pixels'", get_radius=7,
        stroked=True, get_line_color=[51, 51, 51, 255], line_width_min_pixels=2, line_width_max_pixels=2,
    ) if white_dot else None
    layers = [dot_layer] if dot_layer else [
        pdk.Layer(
            "ScatterplotLayer", id=f"{id_prefix}-dots", data=dots,
            get_position="[lon, lat]", get_fill_color=[120, 80, 50, 255],
            get_radius=4, radius_min_pixels=6,
            stroked=True, get_line_color=[255, 255, 255, 220], line_width_min_pixels=1,
        ),
    ]
    if closed:  # a closed place (the editor's "Closed"): a red dot with a white ×
        layers.append(pdk.Layer(
            "IconLayer", id=f"{id_prefix}-closed", data=closed, get_icon="icon", get_position="[lon, lat]",
            get_size=22, size_units="'pixels'", pickable=False,
        ))
    layers.extend(
        _label_pill_layer(
            [
                {"lon": lm["lon"], "lat": lm["lat"], "text": lm.get("label") or ""}
                for lm in landmarks
            ],
            f"{id_prefix}-labels",
            size_px=NAME_PX,
            pixel_offset_y=10,
            avoid=avoid, clear_above=10, clear_side=12, mpp=mpp, space=space,
        )
    )
    return layers


_TEARDROP_PIN_W, _TEARDROP_PIN_H = 384, 512
_PIN_HOLE_R = 192 * 0.65


def _bgr_to_hex(bgr) -> str:
    b, g, r = (int(c) for c in bgr[:3])
    return f"#{r:02x}{g:02x}{b:02x}"


def _teardrop_pin_svg_url(fill_hex: str, glyph: str = "") -> str:
    glyph_svg = (
        '<text x="192" y="192" text-anchor="middle" dominant-baseline="central" '
        'font-family="Noto Sans JP, sans-serif" font-weight="700" '
        f'font-size="{150 if len(glyph) < 2 else 110}" '
        f'fill="{_bgr_to_hex(tuning.PIN_NUMBER_TEXT_COLOR)}">{glyph}</text>'
    ) if glyph else ""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 384 512" '
        f'width="{_TEARDROP_PIN_W}" height="{_TEARDROP_PIN_H}">'
        "<defs>"
        '<filter id="pinShadow" x="-60%" y="-60%" width="220%" height="220%">'
        '<feDropShadow dx="0" dy="6" stdDeviation="6" flood-color="#000" flood-opacity="0.4"/>'
        "</filter>"
        "</defs>"
        f'<path filter="url(#pinShadow)" fill="{fill_hex}" '
        'stroke="#ffffff" stroke-width="10" '
        'd="M172.268 501.67C26.97 291.031 0 269.413 0 192 0 85.961 85.961 0 192 0s192 85.961 '
        "192 192c0 77.413-26.97 99.031-172.268 309.67-9.535 13.774-29.93 13.774-39.464 "
        '0z"/>'
        f'<circle cx="192" cy="192" r="{_PIN_HOLE_R:.0f}" fill="#ffffff"/>'
        f"{glyph_svg}"
        "</svg>"
    )
    return "data:image/svg+xml;charset=utf-8," + urllib.parse.quote(svg)


_START_PIN_URL = _teardrop_pin_svg_url(_bgr_to_hex(tuning.START_PIN_COLOR), "S")
_DEST_PIN_URL = _teardrop_pin_svg_url(_bgr_to_hex(tuning.END_PIN_COLOR), "E")


def _leg_pin_url(pin: Optional[Dict], fallback: str) -> str:
    if not pin or not pin.get("glyph") or pin.get("color") is None:
        return fallback
    # The user's own pin picture (same 384x512 canvas, so the layer code is unchanged).
    icon = deck_icon(pin.get("image")) if pin.get("image") else None
    if icon:
        return icon["url"]
    return _teardrop_pin_svg_url(_bgr_to_hex(pin["color"]), str(pin["glyph"]))

NAME_PX = 60  # how tall every name pill is drawn
_LABEL_FONT_SIZE = 40
_LABEL_H = 72
_LABEL_PAD_X = 30


def _label_pill_svg_url(
    text: str, bg: str = "#FFFFFF", fg: str = "#A63737"
) -> Tuple[str, int]:
    def _glyph_w(ch: str) -> float:
        return 1.0 if ord(ch) > 0x2E7F else 0.55

    text_w = sum(_glyph_w(c) for c in text) * _LABEL_FONT_SIZE
    width = int(text_w + _LABEL_PAD_X * 2)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {_LABEL_H}" '
        f'width="{width}" height="{_LABEL_H}">'
        f'<rect x="2" y="2" width="{width - 4}" height="{_LABEL_H - 4}" rx="14" ry="14" '
        f'fill="{bg}" stroke="{fg}" stroke-width="3"/>'
        f'<text x="{width / 2:.0f}" y="{_LABEL_H / 2:.0f}" text-anchor="middle" '
        f'dominant-baseline="central" font-family="Noto Sans JP, sans-serif" '
        f'font-weight="700" font-size="{_LABEL_FONT_SIZE}" fill="{fg}">{escape(text)}</text>'
        "</svg>"
    )
    return "data:image/svg+xml;charset=utf-8," + urllib.parse.quote(svg), width


def _fit_meters_per_px(path: List[Tuple[float, float]]) -> float:
    """Roughly the leg camera's scale: it frames the whole path, north-up, in 1920x1080."""
    lats, lons = [p[0] for p in path], [p[1] for p in path]
    k = math.cos(math.radians(sum(lats) / len(lats)))
    w_m, h_m = (max(lons) - min(lons)) * 111320 * k, (max(lats) - min(lats)) * 110540
    return max(w_m / 1920, h_m / 1080, 0.05) * 1.25


class LabelSpace:

    GAP = 6  # px kept between two pills
    ROWS = 3  # how far out a pill may stack to find a free spot

    def __init__(self, lat: float, lon: float, mpp: float):
        self.lat, self.lon, self.mpp = lat, lon, mpp
        self.boxes: List[Tuple[float, float, float, float]] = []
        self._gaps: List[float] = []

    def at(self, lat: float, lon: float) -> Tuple[float, float]:
        k = math.cos(math.radians(self.lat))
        return ((lon - self.lon) * 111320 * k / self.mpp, (self.lat - lat) * 110540 / self.mpp)

    def hits(self, x0: float, y0: float, x1: float, y1: float) -> int:
        return sum(
            not (b[2] + g <= x0 or b[0] - g >= x1 or b[3] + g <= y0 or b[1] - g >= y1)
            for b, g in zip(self.boxes, self._gaps)
        )

    def add(self, box: Tuple[float, float, float, float], gap: Optional[float] = None) -> None:
        self.boxes.append(box)
        self._gaps.append(self.GAP if gap is None else gap)

    def pin(self, lat: float, lon: float, w: float, h: float, anchor_bottom: bool = False) -> None:
        """A marker a pill must not cover. No gap around it: a place's own pill is meant to sit right against it."""
        x, y = self.at(lat, lon)
        top = y - h if anchor_bottom else y - h / 2
        self.add((x - w / 2, top, x + w / 2, top + h), gap=0)


def label_offset(
    lat: float, lon: float, w: float, h: float, path: List[Tuple[float, float]], mpp: float,
    below: float, above: float, side: float, space: Optional[LabelSpace] = None,
) -> Tuple[float, float]:
    k = math.cos(math.radians(lat))
    pts = [((p_lon - lon) * 111320 * k / mpp, (lat - p_lat) * 110540 / mpp) for p_lat, p_lon in path]
    samples = []
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(bx - ax, by - ay) / 3))
        samples += [(ax + (bx - ax) * i / n, ay + (by - ay) * i / n) for i in range(n + 1)]
    rows = []
    for step in range(LabelSpace.ROWS if space else 1):
        dy = step * (h + LabelSpace.GAP)
        base = [
            (-w / 2, below + dy, w / 2, below + dy + h),
            (-w / 2, -above - dy - h, w / 2, -above - dy),
            *((x, y - h / 2, x + w, y + h / 2) for y in sorted({-dy, dy}) for x in (side, -side - w)),
        ]
        rows += [(step, b) for b in base]
        if step == 0 and space:
            nudge = LabelSpace.GAP * 3
            rows += [
                (0, (x0 + nx, y0 + ny, x1 + nx, y1 + ny))
                for x0, y0, x1, y1 in base
                for nx, ny in ((-nudge, 0), (nudge, 0), (0, -nudge), (0, nudge))
            ]
    m = 4  # the line's own width
    hits = [
        sum(x0 - m <= x <= x1 + m and y0 - m <= y <= y1 + m for x, y in samples) for _, (x0, y0, x1, y1) in rows
    ]
    if space is None:
        x0, y0, x1, y1 = rows[hits.index(min(hits))][1]
        return (x0 + x1) / 2, (y0 + y1) / 2
    ox, oy = space.at(lat, lon)
    taken = [space.hits(b[0] + ox, b[1] + oy, b[2] + ox, b[3] + oy) for _, b in rows]
    best = min(range(len(rows)), key=lambda i: (taken[i], rows[i][0], hits[i]))
    x0, y0, x1, y1 = rows[best][1]
    space.add((x0 + ox, y0 + oy, x1 + ox, y1 + oy))
    return (x0 + x1) / 2, (y0 + y1) / 2


def _label_pill_layer(
    entries: List[Dict], layer_id: str, size_px: int = NAME_PX, pixel_offset_y: int = 0,
    avoid: Optional[List[Tuple[float, float]]] = None, clear_above: int = 0, clear_side: int = 0,
    mpp: Optional[float] = None, space: Optional[LabelSpace] = None,
) -> List[pdk.Layer]:
    # `mpp`: the camera's real metres per pixel when the caller knows it (else estimated from the path).
    mpp = (mpp or _fit_meters_per_px(avoid)) if avoid and len(avoid) > 1 else None
    data = []
    for e in entries:
        text = str(e.get("text") or "").strip()
        if not text:
            continue
        url, width = _label_pill_svg_url(text)
        w = width * size_px / _LABEL_H
        offset = (
            label_offset(e["lat"], e["lon"], w, size_px, avoid, mpp, pixel_offset_y, clear_above, clear_side, space)
            if mpp else (0, pixel_offset_y + size_px / 2)
        )
        data.append({
            "lon": e["lon"], "lat": e["lat"], "offset": [round(offset[0]), round(offset[1])],
            "icon": {"url": url, "width": width, "height": _LABEL_H},
        })
    if not data:
        return []
    return [
        pdk.Layer(
            "IconLayer", id=layer_id, data=data,
            get_icon="icon", get_position="[lon, lat]",
            get_size=size_px, size_units="'pixels'", size_scale=1, pickable=False,
            get_pixel_offset="offset",
        )
    ]
