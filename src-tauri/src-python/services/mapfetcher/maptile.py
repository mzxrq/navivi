# Notes: .agents/pymap/services/mapfetcher/maptile.md

# [I/O] Import libraries for map tile downloading and fetching
import re
import time
from pathlib import Path
from dotenv import load_dotenv
from services.projectfiles import tile_cache_dir
from PIL import Image
import math
from typing import Dict, NamedTuple, Optional, Tuple
import pandas as pd
import numpy as np

# [I/O] Import service dependencies for Integration
from services.logger.logger import setup_logger
from services import tuning
from services.mapfetcher.maplanguage import resolve_map_style, streets_lang
from services.mapbox_token import resolve_mapbox_token
from services.mapfetcher.webtiles import fetch_mosaic

# [Utility] Log setup for debugging and monitoring
logger = setup_logger("MapTile")

_src_python_dir = Path(__file__).resolve().parent
while _src_python_dir.name != "src-python" and _src_python_dir.parent != _src_python_dir:
    _src_python_dir = _src_python_dir.parent
load_dotenv(_src_python_dir / ".env")
load_dotenv(_src_python_dir.parent.parent / ".env")

_TILE_CACHE_MAX_AGE_DAYS = 30


def _evict_stale_tiles(cache_dir: Path, max_age_days: float = _TILE_CACHE_MAX_AGE_DAYS) -> None:
    try:
        cutoff = time.time() - (max_age_days * 86400)
        removed = 0
        for path in cache_dir.rglob("*"):
            if not path.is_file():
                continue
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
                    removed += 1
            except OSError:
                continue
        if removed:
            logger.info(
                "Evicted %d stale tile cache file(s) older than %d day(s) from %s.",
                removed, max_age_days, cache_dir,
            )
    except OSError as exc:
        logger.warning("Tile cache eviction skipped for %s: %s", cache_dir, exc)


_METERS_PER_DEG_LAT = 111_320.0
_RESIDENTIAL_BOX_PAD = 0.20


class _Pins(NamedTuple):
    """Latitude/longitude of a leg's start and end pins."""
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float


def _residential_half_extent(
    chunk_df: pd.DataFrame, pins: _Pins, bbox_multiplier: float, apply_min_zoom: bool,
) -> Tuple[float, float, float, float]:
    lat_min, lat_max = chunk_df["latitude"].min(), chunk_df["latitude"].max()
    lon_min, lon_max = chunk_df["longitude"].min(), chunk_df["longitude"].max()
    center_lat = chunk_df["latitude"].mean()
    center_lon = chunk_df["longitude"].mean()

    pin_dist_lon_scale = math.cos(math.radians((pins.start_lat + pins.end_lat) / 2.0))
    pin_distance_for_taper_m = math.hypot(
        (pins.end_lat - pins.start_lat) * 111_320.0,
        (pins.end_lon - pins.start_lon) * 111_320.0 * pin_dist_lon_scale,
    )
    if not apply_min_zoom and pin_distance_for_taper_m <= tuning.RESIDENTIAL_MIN_ZOOM_MAX_PIN_DISTANCE_M:
        bbox_multiplier = min(bbox_multiplier, tuning.RESIDENTIAL_WIDE_BBOX_MULTIPLIER_LOCAL)

    half_lat = max(center_lat - lat_min, lat_max - center_lat, 1e-9) * bbox_multiplier
    half_lon = max(center_lon - lon_min, lon_max - center_lon, 1e-9) * bbox_multiplier

    lon_scale_for_cap = math.cos(math.radians(center_lat))
    pin_diag = math.hypot(
        abs(pins.end_lat - pins.start_lat), abs(pins.end_lon - pins.start_lon) * lon_scale_for_cap
    )
    path_diag = math.hypot(half_lat, half_lon * lon_scale_for_cap)
    max_diag = max(
        pin_diag * tuning.RESIDENTIAL_LOOP_ZOOM_CAP,
        tuning.RESIDENTIAL_LOOP_ZOOM_CAP_MIN_DEGREES,
    )
    if path_diag > max_diag:
        shrink = max_diag / path_diag
        half_lat *= shrink
        half_lon *= shrink
    return center_lat, center_lon, half_lat, half_lon


def _fit_box_to_ratio(
    w: float, s: float, e: float, n: float, center_lat: float, target_ratio: float,
) -> Tuple[float, float, float, float]:
    """Widens or heightens the (w, s, e, n) box to the target aspect ratio."""
    lon_scale = math.cos(math.radians(center_lat))
    current_ratio = ((e - w) * lon_scale) / (n - s)
    if current_ratio < target_ratio:
        expansion = (((n - s) * target_ratio) / lon_scale - (e - w)) / 2.0
        return w - expansion, s, e + expansion, n
    expansion = (((e - w) * lon_scale) / target_ratio - (n - s)) / 2.0
    return w, s - expansion, e, n + expansion


def _bias_box_upward(s: float, n: float, center_lat: float) -> Tuple[float, float]:
    """Moves the box so the route's center sits in the upper part of the frame, leaving room for the summary bar."""
    lat_span = n - s
    target_fraction_from_top = 0.5 - tuning.RESIDENTIAL_MAP_BOTTOM_BAR_FRACTION / 2.0
    new_n = center_lat + target_fraction_from_top * lat_span
    return new_n - lat_span, new_n


def _clamp_box_to_pins(
    w: float, s: float, e: float, n: float, pins: _Pins,
) -> Tuple[float, float, float, float]:
    lat_span, lon_span = n - s, e - w
    margin = tuning.RESIDENTIAL_PIN_EDGE_MARGIN
    for pin_lat, pin_lon in ((pins.start_lat, pins.start_lon), (pins.end_lat, pins.end_lon)):
        lo, hi = s + lat_span * margin, n - lat_span * margin
        if pin_lat < lo:
            s, n = s - (lo - pin_lat), n - (lo - pin_lat)
        elif pin_lat > hi:
            s, n = s + (pin_lat - hi), n + (pin_lat - hi)
        lo, hi = w + lon_span * margin, e - lon_span * margin
        if pin_lon < lo:
            w, e = w - (lo - pin_lon), e - (lo - pin_lon)
        elif pin_lon > hi:
            w, e = w + (pin_lon - hi), e + (pin_lon - hi)
    return w, s, e, n


class TileDownloader:
    """Handles downloading map tiles and fetching map images for route visualization."""

    # [Final] Constants for map tile downloading and geometry processing
    PROVIDER = {
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    }
    MAPBOX_PROVIDER = {
        "url": "https://api.mapbox.com/styles/v1/{id}/tiles/{z}/{x}/{y}{r}?access_token={accessToken}",
        "tileSize": 512,
        "max_zoom": 18,
    }
    MAX_ZOOM_LEVEL = 19
    MAPBOX_DEFAULT_STYLE = "mapbox/streets-v12"

    TILE_FETCH_WAIT_SECONDS = 1.5
    TILE_FETCH_MAX_RETRIES = 3

    # [Initialization] Initialize the TileDownloader with job configuration
    def __init__(self, job_config, provider=None):
        self.job_config = job_config
        settings = (job_config.get("settings", {}) if job_config else {}) or {}

        if provider is not None:
            self.provider = provider
        else:
            self.provider = self._build_provider(settings)

        base_path = Path(self.job_config.get("directory_path", "data/caches/tiles"))
        cache_override = settings.get("tile_cache_dir")
        if cache_override:
            override_path = Path(cache_override)
            self.cache_dir = (
                (override_path if override_path.is_absolute() else base_path / override_path) / "navivi_tiles"
            ).resolve()
        else:
            self.cache_dir = tile_cache_dir().resolve()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        _evict_stale_tiles(self.cache_dir)

    def _build_provider(self, settings: Dict):
        token = resolve_mapbox_token(settings)
        if not token:
            return self.PROVIDER

        provider = dict(self.MAPBOX_PROVIDER)
        provider["accessToken"] = token
        lang = streets_lang(self.job_config.get("map_language") if self.job_config else None)
        provider["id"] = resolve_map_style(settings, self.MAPBOX_DEFAULT_STYLE, lang, raster=True)
        provider["r"] = "@2x" if settings.get("mapbox_retina", True) else ""
        self.MAX_ZOOM_LEVEL = min(self.MAX_ZOOM_LEVEL, provider.get("max_zoom", 20))
        logger.info(
            "Using Mapbox tiles (style=%s, retina=%s) for higher-resolution maps.",
            provider["id"],
            bool(provider["r"]),
        )
        return provider

    def _bounds2img_safe(self, w, s, e, n, zoom):
        try:
            return fetch_mosaic(
                self.provider, w, s, e, n, zoom, self.cache_dir,
                wait=self.TILE_FETCH_WAIT_SECONDS, max_retries=self.TILE_FETCH_MAX_RETRIES,
            )
        except Exception as e:
            if "429" in str(e) or "too many requests" in str(e).lower():
                logger.warning(
                    "Tile provider rate-limited us at zoom=%d; backing off %.1fs before falling back.",
                    zoom, self.TILE_FETCH_WAIT_SECONDS,
                )
                time.sleep(self.TILE_FETCH_WAIT_SECONDS)
            raise

    def _fetch_stepping_down(self, w, s, e, n, zoom: int, what: str):
        last = None
        while zoom > 0:
            try:
                return self._bounds2img_safe(w, s, e, n, zoom)
            except Exception as exc:
                last = re.sub(r"access_token=[^&\s']+", "access_token=...", f"{type(exc).__name__}: {exc}")[:300]
                if re.search(r"\b40[13] Client Error|Unauthorized|Forbidden", last):  # not a tile x/y that is 401
                    raise RuntimeError(f"The map provider refused the key ({last}). Check the Mapbox key in Settings.") from None
                zoom -= 1
        raise RuntimeError(f"Failed to download {what} ({last or 'no zoom level left'}).")

    # [Map/Util] Ensure an output path has a .png extension (the mosaic is saved as PNG)
    @staticmethod
    def _force_png_path(output_filename: str) -> str:
        path = Path(output_filename)
        return str(path) if path.suffix.lower() == ".png" else str(path.with_suffix(".png"))

    extents_only = False  # a walk's plan alone draws on the 3D map: where the flat picture would lie is enough

    @staticmethod
    def _extent_of(w: float, s: float, e: float, n: float) -> Tuple[float, float, float, float]:
        """The box in Web Mercator metres: (min_x, max_x, min_y, max_y)."""
        r = 6378137.0
        to_y = lambda lat: math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * r  # noqa: E731
        return math.radians(w) * r, math.radians(e) * r, to_y(s), to_y(n)

    _TILE_SIZE_PX = 256
    _EARTH_CIRCUMFERENCE_M = 2 * math.pi * 6378137.0
    _MAPBOX_TILESIZE512_RESOLUTION_RATIO = 2.537

    @classmethod
    def _optimal_zoom_for_span(
        cls,
        span_meters: float,
        output_px: int = 1920,
        retina: bool = False,
        tilesize_512_quirk: bool = False,
    ) -> int:
        if span_meters <= 0:
            return cls.MAX_ZOOM_LEVEL
        tile_px = cls._TILE_SIZE_PX
        if tilesize_512_quirk:
            tile_px *= cls._MAPBOX_TILESIZE512_RESOLUTION_RATIO
        if retina:
            tile_px *= 2
        exact = math.log2(
            cls._EARTH_CIRCUMFERENCE_M * output_px / (tile_px * span_meters)
        )
        return max(1, math.ceil(exact))

    # [Map] Fetch a single overview map image covering a whole bounding box
    def fetch_overview_image(
        self,
        bounding_box: Dict[str, float],
        output_filename: str,
        output_size: Tuple[int, int] = (1920, 1080),
        max_zoom: int = 18,
    ) -> Tuple[str, Tuple[float, float, float, float], Tuple[int, int]]:
        """Fetches a single map image covering `bounding_box`, cropped/resized to `output_size`."""
        w, s, e, n = (
            bounding_box["min_lon"],
            bounding_box["min_lat"],
            bounding_box["max_lon"],
            bounding_box["max_lat"],
        )

        out_w, out_h = output_size
        target_ratio = out_w / out_h
        center_lat = (s + n) / 2.0
        lon_scale = math.cos(math.radians(center_lat))
        current_ratio = ((e - w) * lon_scale) / (n - s)

        # [NOTE] [Map] Grows whichever axis (lon or lat span) is too narrow for the target aspect ratio, centered on the existing bbox, rather than cropping the wider axis down.
        if current_ratio < target_ratio:
            expansion = (((n - s) * target_ratio) / lon_scale - (e - w)) / 2.0
            w, e = w - expansion, e + expansion
        else:
            expansion = (((e - w) * lon_scale) / target_ratio - (n - s)) / 2.0
            s, n = s - expansion, n + expansion

        if self.extents_only:
            return self._force_png_path(output_filename), self._extent_of(w, s, e, n), output_size

        meters_per_deg_lat = 111_320.0
        meters_per_deg_lon = 111_320.0 * lon_scale
        span_meters = max((n - s) * meters_per_deg_lat, (e - w) * meters_per_deg_lon)
        is_retina = bool(self.provider.get("r")) if hasattr(self.provider, "get") else False
        tilesize_512_quirk = (
            hasattr(self.provider, "get") and self.provider.get("tileSize") == 512
        )
        zoom = min(
            max_zoom,
            self.MAX_ZOOM_LEVEL,
            self._optimal_zoom_for_span(
                span_meters, out_w, retina=is_retina,
                tilesize_512_quirk=tilesize_512_quirk,
            ),
        )
        img, extent = self._fetch_stepping_down(w, s, e, n, zoom, "overview map tiles")

        final_path = self._force_png_path(output_filename)
        cropped_img, new_extent = self._crop_to_box(img, extent, (w, s, e, n), target_ratio)

        Image.fromarray(cropped_img).resize(
            output_size, Image.Resampling.LANCZOS
        ).convert("RGB").save(final_path)

        return final_path, new_extent, output_size

    def _crop_to_box(self, img: np.ndarray, extent: Tuple, box: Tuple, target_ratio: float) -> Tuple[np.ndarray, Tuple]:
        w, s, e, n = box
        # Web Mercator (EPSG:3857) metres, `extent`'s own units (RouteGeometryProcessor.project_latlon_to_pixel's formula).
        r = 6378137.0
        to_x = lambda lon: lon * (r * math.pi / 180.0)
        to_y = lambda lat: math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * r
        img, extent = self._crop_to_window(img, extent, (to_x(w), to_x(e), to_y(s), to_y(n)))
        return self._crop_to_aspect_ratio(img, extent, target_ratio, target_center=(to_x((w + e) / 2.0), to_y((s + n) / 2.0)))

    @staticmethod
    def _crop_to_window(
        img: np.ndarray, ext: Tuple, window: Tuple
    ) -> Tuple[np.ndarray, Tuple]:
        h, w = img.shape[:2]
        min_x, max_x, min_y, max_y = ext
        wx0, wx1, wy0, wy1 = window
        mpp_x = (max_x - min_x) / w
        mpp_y = (max_y - min_y) / h
        # Row 0 is the NORTH edge (max_y); columns grow eastward.
        x0 = max(0, int(math.floor((wx0 - min_x) / mpp_x)))
        x1 = min(w, int(math.ceil((wx1 - min_x) / mpp_x)))
        y0 = max(0, int(math.floor((max_y - wy1) / mpp_y)))
        y1 = min(h, int(math.ceil((max_y - wy0) / mpp_y)))
        if x1 - x0 < 2 or y1 - y0 < 2:  # a degenerate window - leave the mosaic alone
            return img, ext
        return img[y0:y1, x0:x1], (
            min_x + x0 * mpp_x,
            min_x + x1 * mpp_x,
            max_y - y1 * mpp_y,
            max_y - y0 * mpp_y,
        )

    def _compute_residential_bbox(
        self,
        chunk_df: pd.DataFrame,
        output_size: Tuple[int, int],
        bbox_multiplier: float = 1.0,
        apply_min_zoom: bool = True,
    ) -> Tuple[float, float, float, float, int, float]:
        if chunk_df.empty:
            raise ValueError("Chunk DataFrame is empty.")

        pins = _Pins(
            chunk_df["latitude"].iloc[0], chunk_df["longitude"].iloc[0],
            chunk_df["latitude"].iloc[-1], chunk_df["longitude"].iloc[-1],
        )
        center_lat, center_lon, half_lat, half_lon = _residential_half_extent(
            chunk_df, pins, bbox_multiplier, apply_min_zoom
        )
        s, n = center_lat - half_lat * (1 + _RESIDENTIAL_BOX_PAD), center_lat + half_lat * (1 + _RESIDENTIAL_BOX_PAD)
        w, e = center_lon - half_lon * (1 + _RESIDENTIAL_BOX_PAD), center_lon + half_lon * (1 + _RESIDENTIAL_BOX_PAD)
        optimal_zoom = self._residential_zoom(
            (w, s, e, n), center_lat, pins, output_size[0], apply_min_zoom
        )

        out_w, out_h = output_size
        target_ratio = out_w / out_h
        w, s, e, n = _fit_box_to_ratio(w, s, e, n, center_lat, target_ratio)
        # The summary bar is only composited over the per-frame chunk tile, never the wide shot.
        if apply_min_zoom:
            s, n = _bias_box_upward(s, n, center_lat)
        w, s, e, n = _clamp_box_to_pins(w, s, e, n, pins)
        return w, s, e, n, optimal_zoom, target_ratio

    def _residential_zoom(
        self, box: Tuple[float, float, float, float], center_lat: float, pins: _Pins,
        out_w: int, apply_min_zoom: bool,
    ) -> int:
        w, s, e, n = box
        lat_span, lon_span = n - s, e - w
        meters_per_deg_lon = _METERS_PER_DEG_LAT * math.cos(math.radians(center_lat))
        span_meters = max(lat_span * _METERS_PER_DEG_LAT, lon_span * meters_per_deg_lon)

        is_retina = bool(self.provider.get("r")) if hasattr(self.provider, "get") else False
        tilesize_512_quirk = (
            hasattr(self.provider, "get") and self.provider.get("tileSize") == 512
        )
        optimal_zoom = self._optimal_zoom_for_span(
            span_meters, out_w, retina=is_retina, tilesize_512_quirk=tilesize_512_quirk
        )
        optimal_zoom = min(optimal_zoom, self.MAX_ZOOM_LEVEL, tuning.RESIDENTIAL_MAX_ZOOM)

        if apply_min_zoom:
            pin_distance_meters = math.hypot(
                (pins.end_lat - pins.start_lat) * _METERS_PER_DEG_LAT,
                (pins.end_lon - pins.start_lon) * meters_per_deg_lon,
            )
            if pin_distance_meters <= tuning.RESIDENTIAL_MIN_ZOOM_MAX_PIN_DISTANCE_M:
                optimal_zoom = max(
                    optimal_zoom, min(tuning.RESIDENTIAL_MIN_ZOOM, self.MAX_ZOOM_LEVEL)
                )
        return optimal_zoom

    def _fetch_and_save(
        self,
        w: float, s: float, e: float, n: float,
        zoom: int,
        target_ratio: float,
        output_filename: str,
        output_size: Tuple[int, int],
    ) -> Tuple[float, float, float, float]:
        if self.extents_only:
            return self._extent_of(w, s, e, n)
        img, extent = self._fetch_stepping_down(w, s, e, n, zoom, "map tiles for chunk")

        final_path = self._force_png_path(output_filename)
        # Centred on the box asked for, as the overview is: centred on the mosaic, a pin near an edge was cut off.
        cropped_img, new_extent = self._crop_to_box(img, extent, (w, s, e, n), target_ratio)

        Image.fromarray(cropped_img).resize(
            output_size, Image.Resampling.LANCZOS
        ).convert("RGB").save(final_path)

        return new_extent

    # [Map] Fetch a residential chunk image based on a DataFrame of lat/lon points
    def fetch_residential_chunk(
        self,
        chunk_df: pd.DataFrame,
        output_filename: str,
        output_size: Tuple[int, int] = (1920, 1080),
    ) -> Tuple[float, float, float, float]:
        """Fetches and crops map tiles for a specific route segment, ensuring proper aspect ratio."""
        w, s, e, n, zoom, target_ratio = self._compute_residential_bbox(chunk_df, output_size)
        return self._fetch_and_save(w, s, e, n, zoom, target_ratio, output_filename, output_size)

    def fetch_residential_wide(
        self,
        chunk_df: pd.DataFrame,
        output_filename: str,
        output_size: Tuple[int, int] = (1920, 1080),
    ) -> Tuple[float, float, float, float]:
        w, s, e, n, zoom, target_ratio = self._compute_residential_bbox(
            chunk_df,
            output_size,
            bbox_multiplier=tuning.RESIDENTIAL_WIDE_BBOX_MULTIPLIER,
            apply_min_zoom=False,
        )
        return self._fetch_and_save(w, s, e, n, zoom, target_ratio, output_filename, output_size)

    # [Map/Util] Crop an image to a specific aspect ratio and adjust the extent accordingly
    def _crop_to_aspect_ratio(
        self,
        img: np.ndarray,
        ext: Tuple,
        target_ratio: float,
        target_center: Optional[Tuple[float, float]] = None,
        **kwargs,
    ) -> Tuple[np.ndarray, Tuple]:
        h, w = img.shape[:2]
        min_x, max_x, min_y, max_y = ext
        current_ratio = w / h
        if abs(current_ratio - target_ratio) < 1e-6:
            return img, ext

        if current_ratio > target_ratio:
            target_w = int(round(h * target_ratio))
            meters_per_px_x = (max_x - min_x) / w
            if target_center is not None:
                cx_px = (target_center[0] - min_x) / meters_per_px_x
                x0 = int(round(cx_px - target_w / 2.0))
                x0 = max(0, min(w - target_w, x0))
            else:
                x0 = (w - target_w) // 2
            return img[:, x0 : x0 + target_w], (
                min_x + x0 * meters_per_px_x,
                max_x - (w - target_w - x0) * meters_per_px_x,
                min_y,
                max_y,
            )
        else:
            target_h = int(round(w / target_ratio))
            meters_per_px_y = (max_y - min_y) / h
            if target_center is not None:
                # Row 0 is the NORTH edge (max_y); row increases southward.
                cy_px = (max_y - target_center[1]) / meters_per_px_y
                y0 = int(round(cy_px - target_h / 2.0))
                y0 = max(0, min(h - target_h, y0))
            else:
                y0 = (h - target_h) // 2
            return img[y0 : y0 + target_h, :], (
                min_x,
                max_x,
                min_y + (h - target_h - y0) * meters_per_px_y,
                max_y - y0 * meters_per_px_y,
            )