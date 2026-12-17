# Notes: .agents/pymap/services/mapfetcher/mappacing.md

# [I/O] Import libraries for map pacing and time interpolation
from typing import List, Dict, Optional
import numpy as np
import pandas as pd

# [I/O] Import service dependencies for Integration
from services.gpsparser.gpscalculator import GPSMath
from services.logger.logger import setup_logger

# [Utility] Log setup for debugging and monitoring
logger = setup_logger("MapPacing")

class RoutePacingProcessor:
    """Processes route pacing and time interpolation for map rendering."""

    # [Map] Interpolate timestamps for a route based on distance and speed
    @staticmethod
    def compute_segment_durations(
        wp_indices: List[int],
        route_df: pd.DataFrame,
        target_avg_seconds: float = 10.0,
        min_segment_seconds: float = 3.0,
        max_segment_seconds: Optional[float] = None,
        seg_modes: Optional[List[str]] = None,
        mode_speeds_kmh: Optional[Dict[str, float]] = None,
    ) -> List[float]:

        n_segments = len(wp_indices) - 1
        if n_segments <= 0: return []

        seg_distances = []

        for i in range(n_segments):
            start_idx, end_idx = wp_indices[i], wp_indices[i + 1]
            chunk = route_df.iloc[start_idx : end_idx + 1]
            if len(chunk) > 1:
                lat1, lon1 = (
                    chunk["latitude"].to_numpy()[:-1],
                    chunk["longitude"].to_numpy()[:-1],
                )
                lat2, lon2 = (
                    chunk["latitude"].to_numpy()[1:],
                    chunk["longitude"].to_numpy()[1:],
                )

                seg_distances.append(float(np.nansum(GPSMath.haversine_vectorized(lat1, lon1, lat2, lon2))))

            else:
                seg_distances.append(0.0)

        if seg_modes and mode_speeds_kmh and len(seg_modes) == n_segments:
            fallback_speed = mode_speeds_kmh.get("walking", 5.0) or 5.0
            seg_weights = [
                d / max(0.1, mode_speeds_kmh.get(str(m).lower(), fallback_speed) or fallback_speed)
                for d, m in zip(seg_distances, seg_modes)
            ]
        else:
            seg_weights = seg_distances

        total_weight = sum(seg_weights)
        total_target_time = n_segments * target_avg_seconds

        if total_weight <= 0:
            return [target_avg_seconds] * n_segments

        durations = [
            max(min_segment_seconds, total_target_time * (wt / total_weight))
            for wt in seg_weights
        ]
        if max_segment_seconds is not None:
            durations = [min(d, max_segment_seconds) for d in durations]
        return durations
