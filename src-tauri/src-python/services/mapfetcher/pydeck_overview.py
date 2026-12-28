# Notes: .agents/pymap/services/mapfetcher/pydeck_overview.md

import asyncio
import math
import os
import tempfile
from collections.abc import Sequence
from functools import lru_cache
from typing import Callable, Dict, List, NamedTuple, Optional, Tuple

import cv2
import numpy as np
import pydeck as pdk

from services.logger.logger import setup_logger

logger = setup_logger("PydeckOverview")

from services.mapfetcher.mapgeometry import (
    _EARTH_CIRCUMFERENCE_M, _TILE_SIZE_PX, EARTH_RADIUS_METERS as _R, _inverse_mercator_y, _mercator_x, _mercator_y,
    choose_route_focus_view, extent_for_view as _extent_for_view, meters_per_pixel,
)
from services.vdoprocessing.pydeckrecorder.common import MAPBOX_API_KEY
from services.vdoprocessing.pydeckrecorder.browser import open_page as open_settled_page, open_quick_page as open_page
from services.vdoprocessing.pydeckrecorder.popupsequence import _wait_for_paint
from services.vdoprocessing.pydeckrecorder.routedata import patch_pydeck_html


def _fit_bbox_to_aspect(
    bounding_box: Dict[str, float], output_size: Tuple[int, int]
) -> Tuple[float, float, float, float]:
    w, s, e, n = (
        bounding_box["min_lon"], bounding_box["min_lat"],
        bounding_box["max_lon"], bounding_box["max_lat"],
    )
    out_w, out_h = output_size
    target_ratio = out_w / out_h
    center_lat = (s + n) / 2.0
    lon_scale = math.cos(math.radians(center_lat))
    current_ratio = ((e - w) * lon_scale) / (n - s)
    if current_ratio < target_ratio:
        expansion = (((n - s) * target_ratio) / lon_scale - (e - w)) / 2.0
        w, e = w - expansion, e + expansion
    else:
        expansion = (((e - w) * lon_scale) / target_ratio - (n - s)) / 2.0
        s, n = s - expansion, n + expansion
    return w, s, e, n


def compute_pydeck_view(
    bounding_box: Dict[str, float], output_size: Tuple[int, int]
) -> Tuple[float, float, float, Tuple[float, float, float, float]]:
    w, s, e, n = _fit_bbox_to_aspect(bounding_box, output_size)
    out_w, out_h = output_size

    min_x, max_x = _mercator_x(w), _mercator_x(e)
    min_y, max_y = _mercator_y(s), _mercator_y(n)
    extent = (min_x, max_x, min_y, max_y)

    center_lon = (w + e) / 2.0
    center_lat = _inverse_mercator_y((min_y + max_y) / 2.0)

    zoom = math.log2(_EARTH_CIRCUMFERENCE_M / (_TILE_SIZE_PX * (max_x - min_x) / out_w))

    return center_lon, center_lat, zoom, extent


async def _capture_static_deck(
    html_path: str, html_dir: str, output_size: Tuple[int, int], output_path: str
) -> None:
    async with open_settled_page(html_path, html_dir, output_size) as (page, _):
        await page.screenshot(path=output_path)


def fetch_overview_image_pydeck(
    bounding_box: Dict[str, float],
    output_filename: str,
    output_size: Tuple[int, int] = (1920, 1080),
    mapbox_key: str | None = None,
    map_style: str = "mapbox://styles/mapbox/streets-v12",
) -> Tuple[str, Tuple[float, float, float, float], Tuple[int, int]]:
    center_lon, center_lat, zoom, extent = compute_pydeck_view(bounding_box, output_size)

    view_state = pdk.ViewState(
        longitude=center_lon, latitude=center_lat, zoom=zoom, pitch=0, bearing=0,
    )
    deck = pdk.Deck(
        layers=[],
        initial_view_state=view_state,
        map_provider="mapbox",
        map_style=map_style,
        api_keys={"mapbox": mapbox_key or MAPBOX_API_KEY},
        views=[pdk.View(type="MapView", controller=False)],
    )

    os.makedirs(os.path.dirname(output_filename) or ".", exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="navivi_pydeck_overview_") as html_dir:
        html_path = os.path.join(html_dir, "overview.html")
        deck.to_html(html_path)
        patch_pydeck_html(html_path)
        asyncio.run(_capture_static_deck(html_path, html_dir, output_size, output_filename))

    return output_filename, extent, output_size


def _center_for_fixed_screen_point(
    target_lon: float, target_lat: float,
    target_px: float, target_py: float,
    zoom: float, output_size: Tuple[int, int],
) -> Tuple[float, float]:
    out_w, out_h = output_size
    mpp = meters_per_pixel(zoom)
    tx, ty = _mercator_x(target_lon), _mercator_y(target_lat)
    center_mx = tx - (target_px - out_w / 2.0) * mpp
    center_my = ty + (target_py - out_h / 2.0) * mpp
    return center_mx / (_R * math.pi / 180.0), _inverse_mercator_y(center_my)


_VIEWS_FOR_TWO = 12  # fewer are taken before a second browser is ready
_TILES_MS = 350
# Resolves once the map shows this view with all its labels: now, when it is idle, or after `most` ms.
_LOADED_JS = """(most) => new Promise((resolve) => {
    const map = window.deckgl && window.deckgl.getMapboxMap && window.deckgl.getMapboxMap();
    if (!map) return setTimeout(resolve, most);
    map._fadeDuration = 0;
    if (map.loaded() && !map._placementDirty) return resolve();
    const late = setTimeout(resolve, most);
    map.once('idle', () => { clearTimeout(late); resolve(); });
})"""


async def _capture_zoom_frames(
    html_path: str,
    html_dir: str,
    output_size: Tuple[int, int],
    view_states: List[Tuple[float, float, float]],
    out_frames: List[bytes],
) -> None:
    async with open_page(html_path, html_dir, output_size, map_ready=True, device_scale_factor=2) as (page, _):
        for lon, lat, zoom in view_states:
            await page.evaluate(
                """([lon, lat, zoom]) => {
                    if (window.deckgl) {
                        window.deckgl.setProps({
                            viewState: {
                                longitude: lon, latitude: lat, zoom,
                                pitch: 0, bearing: 0, transitionDuration: 0
                            }
                        });
                    }
                }""",
                [lon, lat, zoom],
            )
            await _wait_for_paint(page)
            await page.evaluate(_LOADED_JS, _TILES_MS)
            out_frames.append(await page.screenshot(type="jpeg", quality=95))


class LazyFrames(Sequence):
    """A read-only list whose items are made when asked for; only the last one is kept."""

    def __init__(self, count: int, make: Callable[[int], object]):
        self._range = range(count)
        self._make = lru_cache(maxsize=1)(make)

    def __len__(self) -> int:
        return len(self._range)

    def __getitem__(self, i):
        picked = self._range[i]
        return LazyFrames(len(picked), lambda k: self[picked[k]]) if isinstance(i, slice) else self._make(picked)


def capture_pydeck_zoom_sequence(
    bounding_box: Dict[str, float],
    output_size: Tuple[int, int],
    target_lat: float,
    target_lon: float,
    num_frames: int,
    zoom_boost: float = 1.6,
    mapbox_key: str | None = None,
    map_style: str = "mapbox://styles/mapbox/streets-v12",
    route_latlon=None,
    next_lat: float | None = None,
    next_lon: float | None = None,
    must_fit_latlon=None,
    end_view: Optional[Tuple[float, float, float]] = None,
) -> LazyFrames:
    base_lon, base_lat, base_zoom, base_extent = compute_pydeck_view(bounding_box, output_size)
    out_w, out_h = output_size

    from services.mapfetcher.mapgeometry import RouteGeometryProcessor

    target_px, target_py = RouteGeometryProcessor.project_latlon_to_pixel(
        target_lat, target_lon, base_extent, out_w, out_h
    )
    target_zoom = base_zoom + zoom_boost

    end_target_px, end_target_py = target_px, target_py
    if end_view is None and route_latlon:
        end_view = choose_route_focus_view(
            route_latlon, target_lat, target_lon, output_size,
            min_zoom=base_zoom, max_zoom=target_zoom,
            next_lat=next_lat, next_lon=next_lon,
            must_fit_latlon=must_fit_latlon,
        )
    if end_view is not None:
        end_extent = _extent_for_view(end_view[0], end_view[1], end_view[2], output_size)
        end_target_px, end_target_py = RouteGeometryProcessor.project_latlon_to_pixel(
            target_lat, target_lon, end_extent, out_w, out_h
        )
    logger.info(
        "Ending highlight zoom: base=%.2f ceiling=%.2f (boost=%.2f) achieved=%.2f "
        "(pulled back=%.2f levels)",
        base_zoom, target_zoom, zoom_boost,
        end_view[2] if end_view is not None else target_zoom,
        target_zoom - (end_view[2] if end_view is not None else target_zoom),
    )

    push = _ZoomPush(
        base_zoom, target_zoom, end_view, (target_px, target_py), (end_target_px, end_target_py),
        target_lat, target_lon, output_size,
    )
    view_states, extents = _zoom_push_view_states(push, num_frames)
    raw_frames = _capture_zoom_raw(
        (base_lon, base_lat, base_zoom), output_size, view_states, map_style, mapbox_key
    )
    return _decode_zoom_frames(raw_frames, extents, output_size)


class _ZoomPush(NamedTuple):
    """The ends of a zoom push (base zoom/pixel to end zoom/pixel) plus the target it keeps on screen."""
    base_zoom: float
    target_zoom: float
    end_view: Optional[Tuple[float, float, float]]
    target_px: Tuple[float, float]
    end_target_px: Tuple[float, float]
    target_lat: float
    target_lon: float
    output_size: Tuple[int, int]


def _zoom_push_view_states(push: _ZoomPush, num_frames: int):
    """Per-frame deck.gl view states and their extents for the eased push-in."""
    base_zoom, target_zoom, end_view = push.base_zoom, push.target_zoom, push.end_view
    target_px, target_py = push.target_px
    end_target_px, end_target_py = push.end_target_px
    target_lat, target_lon, output_size = push.target_lat, push.target_lon, push.output_size
    view_states: List[Tuple[float, float, float]] = []
    extents: List[Tuple[float, float, float, float]] = []
    for i in range(max(1, num_frames)):
        t = i / max(1, num_frames - 1)
        t = t * t * (3 - 2 * t)  # eased: the push starts and settles gently
        if end_view is not None:
            end_lon, end_lat, end_zoom = end_view
            zoom = base_zoom + (end_zoom - base_zoom) * t
            px = target_px + (end_target_px - target_px) * t
            py = target_py + (end_target_py - target_py) * t
            c_lon, c_lat = _center_for_fixed_screen_point(
                target_lon, target_lat, px, py, zoom, output_size
            )
        else:
            zoom = base_zoom + (target_zoom - base_zoom) * t
            c_lon, c_lat = _center_for_fixed_screen_point(
                target_lon, target_lat, target_px, target_py, zoom, output_size
            )
        view_states.append((c_lon, c_lat, zoom))
        extents.append(_extent_for_view(c_lon, c_lat, zoom, output_size))
    return view_states, extents


def _capture_zoom_raw(
    base_view: Tuple[float, float, float], output_size: Tuple[int, int],
    view_states: List[Tuple[float, float, float]], map_style: str, mapbox_key: str | None, sink=None,
) -> List[bytes]:
    base_lon, base_lat, base_zoom = base_view
    view_state = pdk.ViewState(
        longitude=base_lon, latitude=base_lat, zoom=base_zoom, pitch=0, bearing=0,
    )
    deck = pdk.Deck(
        layers=[],
        initial_view_state=view_state,
        map_provider="mapbox",
        map_style=map_style,
        api_keys={"mapbox": mapbox_key or MAPBOX_API_KEY},
        views=[pdk.View(type="MapView", controller=False)],
    )

    raw_frames = sink if sink is not None else []
    with tempfile.TemporaryDirectory(prefix="navivi_pydeck_zoom_") as html_dir:
        html_path = os.path.join(html_dir, "zoom.html")
        deck.to_html(html_path)
        patch_pydeck_html(html_path)
        asyncio.run(_capture_shared(html_path, html_dir, output_size, view_states, raw_frames))
    return raw_frames


async def _capture_shared(html_path: str, html_dir: str, output_size: Tuple[int, int], view_states: list, out_frames) -> None:
    """The views shared out over two browsers; `out_frames` still gets their pictures in order."""
    half = (len(view_states) + 1) // 2 if len(view_states) >= _VIEWS_FOR_TWO else len(view_states)
    later: List[bytes] = []
    parts = [(view_states[:half], out_frames), (view_states[half:], later)]
    await asyncio.gather(*(
        _capture_zoom_frames(html_path, html_dir, output_size, views, into) for views, into in parts if views))
    for frame in later:
        out_frames.append(frame)


def _decode_zoom_frames(
    raw_frames: List[bytes], extents: List[Tuple[float, float, float, float]], output_size: Tuple[int, int],
) -> LazyFrames:
    def decode(i: int) -> Tuple[np.ndarray, Tuple[float, float, float, float]]:
        arr = cv2.imdecode(np.frombuffer(raw_frames[i], dtype=np.uint8), cv2.IMREAD_COLOR)
        if (arr.shape[1], arr.shape[0]) != tuple(output_size):
            arr = cv2.resize(arr, tuple(output_size), interpolation=cv2.INTER_AREA)
        return arr, extents[i]

    return LazyFrames(min(len(raw_frames), len(extents)), decode)
