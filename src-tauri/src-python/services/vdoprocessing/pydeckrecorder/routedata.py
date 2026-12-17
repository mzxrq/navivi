# Notes: .agents/pymap/services/vdoprocessing/pydeckrecorder/routedata.md
"""Route interpolation and pydeck HTML patching helpers."""

import math

import numpy as np
import pandas as pd
from scipy.interpolate import interp1d

from services.mapfetcher.maplanguage import current_map_language, style_localizer_script


def arrival_time_fraction(frac: float, seconds: float, slow_seconds: float, end_speed: float = 0.4) -> float:
    if slow_seconds <= 0 or seconds <= 0 or frac <= 0 or frac >= 1:
        return min(1.0, max(0.0, frac))
    a = max(0.5, 1.0 - slow_seconds / seconds)  # time fraction where slowing starts
    k = (1.0 - end_speed) / (2.0 * (1.0 - a))
    whole = 1.0 - (1.0 - end_speed) * (1.0 - a) / 2.0  # distance at u=1, in full-speed units
    target = min(1.0, max(0.0, frac)) * whole
    if target <= a:
        return target
    x = (1.0 - math.sqrt(max(0.0, 1.0 - 4.0 * k * (target - a)))) / (2.0 * k)
    return min(1.0, a + x)


def interpolate_route_data(
    df_raw: pd.DataFrame,
    leg_duration: float,
    total_frames: int,
    total_leg_km: float,
    leg_dist_km: list,
    segment_plan: "list[tuple[int, float]] | None" = None,
    arrival_slow_seconds: float = 0.0,
) -> pd.DataFrame:
    if segment_plan and total_leg_km > 0:
        times = []
        seg = 0
        seg_start_idx, seg_start_time = 0, 0.0
        for i, d in enumerate(leg_dist_km):
            while seg < len(segment_plan) - 1 and i > segment_plan[seg][0]:
                seg_start_idx, seg_start_time = segment_plan[seg][0], seg_start_time + segment_plan[seg][1]
                seg += 1
            end_idx, seconds = segment_plan[seg][:2]
            slow = max(arrival_slow_seconds, segment_plan[seg][2] if len(segment_plan[seg]) > 2 else 0.0)  # 3rd: this one's own
            d0, d1 = leg_dist_km[seg_start_idx], leg_dist_km[min(end_idx, len(leg_dist_km) - 1)]
            frac = 1.0 if d1 <= d0 else min(1.0, max(0.0, (d - d0) / (d1 - d0)))
            times.append(seg_start_time + arrival_time_fraction(frac, seconds, slow) * seconds)
        df_raw["time_sec"] = times
    elif total_leg_km > 0:
        df_raw["time_sec"] = [
            arrival_time_fraction(d / total_leg_km, leg_duration, arrival_slow_seconds) * leg_duration
            for d in leg_dist_km
        ]
    else:
        df_raw["time_sec"] = np.linspace(0, leg_duration, num=len(df_raw))

    df_raw = df_raw.drop_duplicates(subset=["time_sec"], keep="first").reset_index(
        drop=True
    )

    interp_lon = interp1d(
        df_raw["time_sec"],
        df_raw["lon"],
        kind="linear",
        fill_value="extrapolate",
        bounds_error=False,
    )
    interp_lat = interp1d(
        df_raw["time_sec"],
        df_raw["lat"],
        kind="linear",
        fill_value="extrapolate",
        bounds_error=False,
    )

    frame_times = np.linspace(0, leg_duration, num=total_frames)
    return pd.DataFrame(
        {
            "frame_id": range(total_frames),
            "lon": interp_lon(frame_times),
            "lat": interp_lat(frame_times),
        }
    )


def patch_pydeck_html(html_path: str):
    """Exposes deckgl to window. No more Mapbox/OSM hacks here."""
    with open(html_path, "r", encoding="utf-8") as f:
        content = f.read()

    content = content.replace("const deckgl =", "window.deckgl =")
    content = content.replace("let deckgl =", "window.deckgl =")
    content = content.replace(
        "const deckInstance = createDeck(",
        "const deckInstance = window.deckgl = createDeck(",
    )

    if "mapbox-gl.js" in content and "mapbox-gl.css" not in content:
        content = content.replace(
            "</head>",
            '<link rel="stylesheet" href="https://api.tiles.mapbox.com/mapbox-gl-js/v1.13.0/mapbox-gl.css" />\n</head>',
            1,
        )

    localizer = style_localizer_script(current_map_language())
    if localizer:
        content = content.replace("<head>", "<head>\n" + localizer, 1)

    content = content.replace(
        "</head>",
        '<style>.mapboxgl-ctrl-attrib, .mapboxgl-ctrl-logo, '
        '.maplibregl-ctrl-attrib, .maplibregl-ctrl-logo { display: none !important; }</style>\n</head>',
        1,
    )

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(content)
