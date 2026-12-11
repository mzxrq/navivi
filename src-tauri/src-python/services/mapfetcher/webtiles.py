"""XYZ web map tiles downloaded, cached and stitched into one Web Mercator image."""

import hashlib
import io
import math
import time
from http.client import responses
from pathlib import Path

import numpy as np
import requests
from PIL import Image

from services.projectfiles import write_atomic

_EARTH_CIRCUMFERENCE_M = 2 * math.pi * 6378137.0
_MAX_LAT = 85.051129
_TIMEOUT_SECONDS = 30


def _tile_at(lon: float, lat: float, zoom: int) -> tuple[int, int]:
    n = 2 ** zoom
    sin_lat = math.sin(math.radians(lat))
    x = (lon + 180.0) / 360.0
    y = 0.5 - math.log((1 + sin_lat) / (1 - sin_lat)) / (4 * math.pi)
    return tuple(min(n - 1, max(0, int(math.floor((v + 1e-14) * n)))) for v in (x, y))


def tile_range(w: float, s: float, e: float, n: float, zoom: int) -> tuple[int, int, int, int]:
    """(x0, x1, y0, y1) of the tiles touching the lon/lat box. An east/south edge on a tile line adds no tile."""
    w, e = max(-180.0, w), min(180.0, e)
    s, n = max(-_MAX_LAT, s), min(_MAX_LAT, n)
    x0, y0 = _tile_at(w, n, zoom)
    x1, y1 = _tile_at(e - 1e-11, s + 1e-11, zoom)
    return x0, x1, y0, y1


def _decode(data: bytes) -> Image.Image:
    with Image.open(io.BytesIO(data)) as image:
        return image.convert("RGBA")


def _fetch_tile(url: str, path: Path, where: str, wait: float, max_retries: int) -> Image.Image:
    """One tile from the cache or the provider. Errors name the tile, never the URL: it carries the key."""
    try:
        return _decode(path.read_bytes())
    except OSError:  # not cached, or a damaged file
        pass
    for attempt in range(max_retries + 1):
        try:
            reply = requests.get(url, headers={"User-Agent": "Navivi"}, timeout=_TIMEOUT_SECONDS)
        except requests.RequestException as exc:
            raise RuntimeError(f"{type(exc).__name__} for tile {where}") from None
        code = reply.status_code
        if code == 200:
            try:
                image = _decode(reply.content)
            except OSError:
                problem = "unreadable image"
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                write_atomic(path, reply.content)
                return image
        else:
            problem = f"HTTP {code} {responses.get(code, '')}"
            if code != 429 and code < 500:
                break
        if attempt < max_retries:
            time.sleep(wait)
    raise RuntimeError(f"{problem} for tile {where}")


def fetch_mosaic(
    provider: dict, w: float, s: float, e: float, n: float, zoom: int, cache_dir: Path,
    wait: float, max_retries: int,
) -> tuple[np.ndarray, tuple[float, float, float, float]]:
    """(RGBA image, (min_x, max_x, min_y, max_y) in mercator metres) of the whole tiles covering the lon/lat box.

    `provider` is a dict with a "url" template; its other entries fill the template's fields.
    """
    # Everything that picks the picture, but not the key: a new key keeps the cache.
    style = provider["url"].format_map({**provider, "accessToken": "", "x": "", "y": "", "z": ""})
    folder = Path(cache_dir) / hashlib.sha256(style.encode()).hexdigest()[:16]
    x0, x1, y0, y1 = tile_range(w, s, e, n, zoom)
    mosaic = None
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            tile = _fetch_tile(
                provider["url"].format_map({**provider, "x": x, "y": y, "z": zoom}),
                folder / str(zoom) / str(x) / f"{y}.tile", f"{zoom}/{x}/{y}", wait, max_retries,
            )
            if mosaic is None:
                width, height = tile.size
                mosaic = Image.new("RGBA", (width * (x1 - x0 + 1), height * (y1 - y0 + 1)))
            mosaic.paste(tile, ((x - x0) * width, (y - y0) * height))

    span = _EARTH_CIRCUMFERENCE_M / 2 ** zoom
    half = _EARTH_CIRCUMFERENCE_M / 2
    extent = (x0 * span - half, (x1 + 1) * span - half, half - (y1 + 1) * span, half - y0 * span)
    return np.asarray(mosaic), extent
