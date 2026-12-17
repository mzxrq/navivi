# Notes: .agents/pymap/services/vdoprocessing/spatial_renderer/base.md

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

from services.mapfetcher.graphicengine import GraphicsEngine
from services.logger.logger import setup_logger
from services import tuning

from .pins import PinPainter

logger = setup_logger("SpatialRenderer")


class _SpatialRendererBase:
    _DEFAULT_MODE_SPEED_KMH = tuning.REPORTED_MODE_SPEED_KMH
    _DEFAULT_ANIMATION_SPEED_KMH = tuning.ANIMATION_SPEED_KMH
    _REFERENCE_KMH = tuning.REFERENCE_SPEED_KMH

    _MIN_SPEED_FACTOR = 0.3
    _MAX_SPEED_FACTOR = 60.0

    _MIN_HEADING_SAMPLE_DIST_PX = 1.5

    @classmethod
    def _clamp_speed_factor(cls, factor: float) -> float:
        return max(cls._MIN_SPEED_FACTOR, min(cls._MAX_SPEED_FACTOR, factor))

    @classmethod
    def _reported_mode_speeds(cls, config: Dict[str, Any]) -> Dict[str, float]:
        """Real-world km/h per mode: the defaults plus settings.mode_speeds_kmh."""
        return {
            **cls._DEFAULT_MODE_SPEED_KMH,
            **{str(k).lower(): float(v) for k, v in (config.get("mode_speeds_kmh") or {}).items()},
        }

    @classmethod
    def _animation_speed_factors(
        cls, config: Dict[str, Any], mode_speed_kmh: Dict[str, float]
    ) -> Dict[str, float]:
        animation_overrides = {
            str(k).lower(): float(v)
            for k, v in (config.get("animation_speeds_kmh") or {}).items()
        }
        walking_default_kmh = cls._DEFAULT_ANIMATION_SPEED_KMH * tuning.WALKING_ANIMATION_SPEED_FACTOR
        default_kmh_by_mode = {
            "walking": walking_default_kmh,
            "ferry": walking_default_kmh * tuning.FERRY_ANIMATION_SPEED_FACTOR,
        }
        animation_speed_kmh = {
            **{
                mode: default_kmh_by_mode.get(mode, cls._DEFAULT_ANIMATION_SPEED_KMH)
                for mode in mode_speed_kmh
            },
            **animation_overrides,
        }
        return {
            mode: cls._clamp_speed_factor(kmh / cls._REFERENCE_KMH)
            for mode, kmh in animation_speed_kmh.items()
        }

    def __init__(self, config: Dict[str, Any], graphics: GraphicsEngine, out_dir: Path):
        self.config = config
        self.graphics = graphics
        self.out_dir = out_dir

        self.mode_speed_kmh = self._reported_mode_speeds(config)
        self._mode_speed_factor = self._animation_speed_factors(config, self.mode_speed_kmh)
        self._default_mode_speed_factor = self._clamp_speed_factor(
            self._DEFAULT_ANIMATION_SPEED_KMH / self._REFERENCE_KMH
        )

        self.trigger_radius_padding = {
            **tuning.TRIGGER_RADIUS_PADDING_DEFAULTS,
            **config.get("trigger_radius_padding", {}),
        }
        self.transition_cfg = {
            **tuning.FULLSCREEN_TRANSITION_DEFAULTS,
            **config.get("fullscreen_transition", {}),
        }
        self.post_arrival_hold_seconds: float = config.get(
            "post_arrival_hold_seconds", 1.0
        )
        self.enable_fullscreen_popups: bool = bool(
            config.get("enable_fullscreen_popups", True)
        )
        self.hide_route_on_popup: bool = bool(config.get("hide_route_on_popup", False))
        self.hide_upcoming_pins_on_popup: bool = bool(
            config.get("hide_upcoming_pins_on_popup", False)
        )
        self.pins = PinPainter(graphics, config, lambda: self._is_loop_route)

        self.last_frame = None
        self.last_ending_hard_ended = False

    @property
    def _is_loop_route(self) -> bool:
        cached = getattr(self, "_is_loop_route_cache", None)
        if cached is not None:
            return cached
        job_config = self._get_job_config() or {}
        start = job_config.get("start_point") or {}
        end = job_config.get("end_point") or {}
        s_lat, s_lng = start.get("lat"), start.get("lng", start.get("lon"))
        e_lat, e_lng = end.get("lat"), end.get("lng", end.get("lon"))
        result = False
        if None not in (s_lat, s_lng, e_lat, e_lng):
            result = (
                abs(s_lat - e_lat) <= tuning.LOOP_ROUTE_MATCH_DEGREES
                and abs(s_lng - e_lng) <= tuning.LOOP_ROUTE_MATCH_DEGREES
            )
        self._is_loop_route_cache = result
        return result

    @staticmethod
    def _initial_heading(path: List) -> float:
        if len(path) < 2:
            return 0.0
        x0, y0 = path[0][0], path[0][1]
        for pt in path[1:]:
            if math.hypot(pt[0] - x0, pt[1] - y0) >= _SpatialRendererBase._MIN_HEADING_SAMPLE_DIST_PX:
                return math.degrees(math.atan2(pt[1] - y0, pt[0] - x0))
        x1, y1 = path[-1][0], path[-1][1]
        return math.degrees(math.atan2(y1 - y0, x1 - x0))

    @staticmethod
    def _smoothed_heading(
        prev_angle: float,
        cx: int,
        cy: int,
        prev_cx: Optional[int],
        prev_cy: Optional[int],
        min_dist: float = _MIN_HEADING_SAMPLE_DIST_PX,
        alpha: float = 0.35,
    ) -> float:
        if prev_cx is None or prev_cy is None:
            return prev_angle
        dist = math.hypot(cx - prev_cx, cy - prev_cy)
        if dist < min_dist:
            return prev_angle
        raw_angle = math.degrees(math.atan2(cy - prev_cy, cx - prev_cx))
        angle_diff = abs(((raw_angle - prev_angle + 180) % 360) - 180)
        turn_confidence = min(1.0, dist / max(min_dist * 3, 4.0))
        turn_alpha = min(1.0, alpha + (angle_diff / 180.0) * (1.0 - alpha) * turn_confidence)
        prev_rad, raw_rad = math.radians(prev_angle), math.radians(raw_angle)
        x = math.cos(prev_rad) * (1 - turn_alpha) + math.cos(raw_rad) * turn_alpha
        y = math.sin(prev_rad) * (1 - turn_alpha) + math.sin(raw_rad) * turn_alpha
        return math.degrees(math.atan2(y, x))

    def _get_job_config(self) -> Optional[Dict]:
        for search_dir in [self.out_dir] + list(self.out_dir.parents):
            potential_path = search_dir / "job_config.json"
            if potential_path.exists():
                try:
                    with open(potential_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                except Exception:
                    continue
                if not data.get("directory_path"):
                    data["directory_path"] = str(search_dir)
                return data
        return None

    def _get_job_waypoints(self) -> List[Dict]:
        return (self._get_job_config() or {}).get("waypoints", [])
