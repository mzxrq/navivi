# Notes: .agents/pymap/services/localization/route_brief.md

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from services import tuning
from services.gpsparser.gpscalculator import GPSMath

# 8-point compass, clockwise from north.
_COMPASS = ("北", "北東", "東", "南東", "南", "南西", "西", "北西")
# A leg this much longer than the straight line between its ends winds.
WINDING_RATIO = 1.4
# An unconnected stop-by at most this far from a leg's line is passed on it.
PASS_NEAR_KM = 0.3
CROSSING_HOP_KM = 0.1
CROSSING_MIN_HOPS = 6
CROSSING_MIN_KM = 1.5


def clean_label(waypoint: dict) -> str:
    label = (waypoint.get("label") or waypoint.get("name") or "").strip()
    return re.sub(r"\s*\((Return|return)\)\s*$", "", label)


_STOPBY_FACT_CHARS = 18
_ARRIVAL_ANNOUNCEMENT = re.compile(r"到着|たどり着")


def _is_bare_naming(sentence: str, label: str) -> bool:
    from services.localization.overview_cues import name_variants

    bare = re.sub(r"[『』「」]", "", sentence).strip()
    for variant in sorted(name_variants(label), key=len, reverse=True):
        if variant in bare and len(bare) - len(variant) <= 6:
            return True
    return False


def _balance_brackets(s: str) -> str:
    if s.count("『") > s.count("』"):
        s = s[: s.rfind("『")]
    return s.rstrip()


def _fit_fact_clause(first: str) -> str:
    """`first` cut down to the shared clause's length, at its last comma when it has one."""
    if len(first) <= _STOPBY_FACT_CHARS:
        return first
    within_budget = first[:_STOPBY_FACT_CHARS]
    cut_at = within_budget.rfind("、")
    return _balance_brackets(within_budget[:cut_at] if cut_at > 0 else within_budget)


def _short_fact(waypoint: dict) -> str:
    text = (waypoint.get("attractionNarration") or "").strip()
    if not text:
        return ""
    text = re.sub(r"\{[^}]*\}", "", text).strip()
    sentences = [s.strip() for s in re.split(r"[。！？\n]", text) if s.strip()]
    label = clean_label(waypoint)
    first = next(
        (s for s in sentences if not _ARRIVAL_ANNOUNCEMENT.search(s) and not _is_bare_naming(s, label)),
        "",
    )
    if not first:
        return ""
    candidate = _fit_fact_clause(first)
    return candidate if re.search(r"[でなの]$", candidate) else ""


def is_inaccessible(waypoint: dict) -> bool:
    return bool(waypoint.get("inaccessible"))


def on_route(waypoint: dict) -> bool:
    return not is_inaccessible(waypoint) and not (waypoint.get("isStopBy") and not waypoint.get("connectToRoute"))


def heading(from_lat: float, from_lng: float, to_lat: float, to_lng: float) -> str:
    """Compass direction from one point to another, as the 8-point name."""
    phi1, phi2 = math.radians(from_lat), math.radians(to_lat)
    dlng = math.radians(to_lng - from_lng)
    x = math.sin(dlng) * math.cos(phi2)
    y = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlng)
    degrees = (math.degrees(math.atan2(x, y)) + 360.0) % 360.0
    return _COMPASS[int((degrees + 22.5) // 45) % 8]


def _length_km(points: List[List[float]]) -> float:
    if len(points) < 2:
        return 0.0
    import numpy as np

    arr = np.asarray(points, dtype=float)
    return float(np.nansum(GPSMath.haversine_vectorized(arr[:-1, 0], arr[:-1, 1], arr[1:, 0], arr[1:, 1])))


def _nearest_km(points: List[List[float]], lat: float, lng: float) -> float:
    import numpy as np

    arr = np.asarray(points, dtype=float)
    return float(np.min(GPSMath.haversine_vectorized(arr[:, 0], arr[:, 1], lat, lng)))


def _hops_km(points: List[List[float]]):
    import numpy as np

    arr = np.asarray(points, dtype=float)
    return GPSMath.haversine_vectorized(arr[:-1, 0], arr[:-1, 1], arr[1:, 0], arr[1:, 1])


def split_crossings(points: List[List[float]], mode: str) -> List[dict]:
    whole = [{"mode": mode, "km": _length_km(points)}]
    if mode != "walking" or len(points) < CROSSING_MIN_HOPS + 1:
        return whole
    hops = [float(h) for h in _hops_km(points)]
    runs, start = [], None
    for i, h in enumerate(hops + [0.0]):
        if h >= CROSSING_HOP_KM and start is None:
            start = i
        elif h < CROSSING_HOP_KM and start is not None:
            runs.append((start, i))
            start = None
    runs = [(a, b) for a, b in runs if b - a >= CROSSING_MIN_HOPS and sum(hops[a:b]) >= CROSSING_MIN_KM]
    if not runs:
        return whole
    pieces, at = [], 0
    for a, b in runs:
        if a > at:
            pieces.append({"mode": "walking", "km": sum(hops[at:a])})
        pieces.append({"mode": "ferry", "km": sum(hops[a:b])})
        at = b
    if at < len(hops):
        pieces.append({"mode": "walking", "km": sum(hops[at:])})
    return pieces


def _terrain_ascent_m(from_wp: dict, to_wp: dict, cache: dict) -> Optional[float]:
    from services.vdoprocessing.videopipeline.helpers import _find_leg_cache_key

    metres, key = from_wp.get("legAscentM"), from_wp.get("legAscentKey")
    if isinstance(metres, bool) or not isinstance(metres, (int, float)) or not isinstance(key, str) or metres < 0:
        return None
    return float(metres) if _find_leg_cache_key(from_wp, to_wp, cache) == key else None


def _leg_ascent_m(from_wp: dict, to_wp: dict, cache: Optional[dict] = None) -> Optional[float]:
    from services.vdoprocessing.pydeckrecorder.elevation import cumulative_m, fill_gaps, smooth

    nodes = from_wp.get("customRoute") or []
    raw = from_wp.get("customRouteEle")
    ele = fill_gaps(raw) if isinstance(raw, list) and len(raw) == len(nodes) + 2 else None
    if ele is None:
        return _terrain_ascent_m(from_wp, to_wp, cache or {})
    line = [[from_wp["lat"], from_wp["lng"]], *[[float(p[0]), float(p[1])] for p in nodes], [to_wp["lat"], to_wp["lng"]]]
    ele = smooth(cumulative_m(line), ele)
    return sum(max(0.0, b - a) for a, b in zip(ele, ele[1:]))


def _leg_mode(from_wp: dict, to_wp: dict, cache: dict) -> str:
    """The leg's mode as the project set it ("draw" and "direct" included)."""
    from services.vdoprocessing.videopipeline.helpers import _resolve_leg_mode_from_cache

    mode = from_wp.get("routeMode") or _resolve_leg_mode_from_cache(from_wp, to_wp, cache) or "walking"
    return str(mode).lower()


def _leg_points(from_wp: dict, to_wp: dict, cache: dict) -> List[List[float]]:
    from services.vdoprocessing.videopipeline.helpers import _resolve_leg_geometry_from_cache

    geometry = _resolve_leg_geometry_from_cache(from_wp, to_wp, cache)
    if geometry:
        return [[float(p[0]), float(p[1])] for p in geometry]
    return [[from_wp["lat"], from_wp["lng"]], [to_wp["lat"], to_wp["lng"]]]


def _group_stopbys(waypoints: List[dict]) -> Tuple[Dict[int, int], Dict[int, List[str]], Dict[int, List[str]], Dict[int, List[List[float]]]]:
    """(stop-by count, names, facts, places) per host waypoint id: each real waypoint hosts the stop-bys after it."""
    groups: Dict[int, int] = {}
    names: Dict[int, List[str]] = {}
    facts: Dict[int, List[str]] = {}
    places: Dict[int, List[List[float]]] = {}
    host, first_of_run = None, False
    for w in waypoints:
        if w.get("skipAssetGeneration") and w is not waypoints[0] and w is not waypoints[-1]:
            continue  # passed with a pip card, never part of a batch (card_layout.py)
        if is_inaccessible(w):
            continue  # told on its own after the stop-bys ({closed}), not in a batch
        is_effectively_stopby = w.get("isStopBy") and not (w.get("connectToRoute") and w.get("pauseAtWaypoint") is not False)
        if not is_effectively_stopby:
            host, first_of_run = w, True
            groups[id(w)] = 0
            continue
        if host is not None and first_of_run and w.get("connectToRoute"):
            host, first_of_run = w, False
            groups[id(w)] = 0
            continue
        first_of_run = False
        if host is not None:
            groups[id(host)] += 1
            names.setdefault(id(host), []).append(clean_label(w))
            facts.setdefault(id(host), []).append(_short_fact(w))
            places.setdefault(id(host), []).append([w.get("lat"), w.get("lng")])
    return groups, names, facts, places


def stopby_holds(project: dict) -> Tuple[Dict[int, float], float]:
    settings = project.get("settings", {})
    post = float(settings.get("post_arrival_hold_seconds", 1.0))
    waypoints = [w for w in project.get("waypoints", []) if isinstance(w, dict)]
    groups, names, facts, places = _group_stopbys(waypoints)
    stopby_holds.names = names  # the stop-bys each host shows (see build_brief)
    stopby_holds.facts = facts  # each one's own short fact, "" when none written
    stopby_holds.places = places  # each one's [lat, lng] (the outro finds its photo by it)
    holds: Dict[int, float] = {}
    start = 0.0
    for w in waypoints:
        count = groups.get(id(w), 0)
        if not count:
            continue
        held = min(count, tuning.STOPBY_BATCH_MAX_HELD)
        if w is waypoints[0]:
            start = held * tuning.STOPBY_BATCH_SECONDS
            continue
        card = min(float(w.get("freeze_seconds", 2.0)), tuning.POPUP_FREEZE_SECONDS_MAX)
        holds[id(w)] = post + max(card, tuning.POPUP_MIN_DISPLAY_SECONDS) + held * tuning.STOPBY_BATCH_SECONDS
    return holds, start


def _leg_pieces(
    a: dict, b: dict, points: List[List[float]], km: float, set_mode: str, mode: str, cache: dict, speeds: Dict[str, float]
) -> Tuple[List[dict], Optional[float]]:
    """(the leg's pieces with their minutes, the climb in metres when it is a plain walk)."""
    raw_pieces = split_crossings(points, mode) if set_mode == mode else [{"mode": mode, "km": km}]
    # Climb is counted only for a plain walk (no boat pieces to share it with).
    ascent = _leg_ascent_m(a, b, cache) if mode == "walking" and len(raw_pieces) == 1 else None
    pieces = []
    for piece in raw_pieces:
        hours = piece["km"] / (speeds.get(piece["mode"]) or speeds.get("walking", 3.0))
        if ascent is not None:
            hours += ascent / tuning.WALKING_ASCENT_M_PER_HOUR
        pieces.append({
            "mode": piece["mode"],
            "km": round(piece["km"], 2),
            "minutes": max(1, int(round(hours * 60))),
        })
    return pieces, ascent


def _brief_leg(
    a: dict, b: dict, route: List[dict], cache: dict, speeds: Dict[str, float],
    numbers: Dict[int, int], holds: Dict[int, float],
) -> dict:
    """The brief's leg from stop `a` to stop `b` (with its `_points`, which build_brief drops again)."""
    set_mode = _leg_mode(a, b, cache)
    mode = tuning.MODE_ALIASES.get(set_mode, set_mode)
    points = _leg_points(a, b, cache)
    km = _length_km(points)
    straight = _length_km([[a["lat"], a["lng"]], [b["lat"], b["lng"]]])
    pieces, ascent = _leg_pieces(a, b, points, km, set_mode, mode, cache, speeds)
    return {
        "from": clean_label(a),
        "to": clean_label(b),
        "to_number": numbers.get(id(b)),
        "mode": mode,
        "km": round(km, 2),
        "minutes": sum(piece["minutes"] for piece in pieces),
        "pieces": pieces,
        **({"ascent_m": int(round(ascent))} if ascent is not None else {}),
        "heading": heading(a["lat"], a["lng"], b["lat"], b["lng"]),
        "winding": bool(straight > 0.05 and km / straight >= WINDING_RATIO),
        "passes": [],
        "is_return": b is route[-1] and "return" in (b.get("label") or "").lower(),
        "hold_at_to": round(holds.get(id(b), 0.0), 2),
        "batch": list(stopby_holds.names.get(id(b), [])),
        "batch_facts": list(stopby_holds.facts.get(id(b), [])),
        "batch_at": list(stopby_holds.places.get(id(b), [])),
        "from_id": a.get("id"),
        "to_id": b.get("id"),
        "from_at": [a["lat"], a["lng"]],
        "to_at": [b["lat"], b["lng"]],
        "_points": points,
    }


def _attach_passes(legs: List[dict], seen_only: List[dict]) -> None:
    """Each unconnected stop-by is passed on the leg whose line comes closest."""
    for w in seen_only:
        near = [(_nearest_km(leg["_points"], w["lat"], w["lng"]), leg) for leg in legs]
        near = [(d, leg) for d, leg in near if d <= PASS_NEAR_KM]
        if near:
            min(near, key=lambda item: item[0])[1]["passes"].append(clean_label(w))


def build_brief(project: dict, routing_cache: Optional[dict] = None) -> dict:
    from services.localization.overview_script import visible_waypoints

    cache = routing_cache or {}
    waypoints = [w for w in project.get("waypoints", []) if isinstance(w, dict) and "lat" in w]
    numbers = {id(w): n for n, w in enumerate(visible_waypoints(project), start=1)}
    speeds = {
        **tuning.REPORTED_MODE_SPEED_KMH,
        **{str(k).lower(): float(v) for k, v in (project.get("settings", {}).get("mode_speeds_kmh") or {}).items()},
    }
    route = [w for w in waypoints if on_route(w)]
    closed = [w for w in waypoints if is_inaccessible(w)]  # told at {closed}, never as passed
    seen_only = [w for w in waypoints if not on_route(w) and not is_inaccessible(w)]
    holds, start_hold = stopby_holds(project)

    legs = [_brief_leg(a, b, route, cache, speeds, numbers, holds) for a, b in zip(route, route[1:])]
    _attach_passes(legs, seen_only)
    for leg in legs:
        del leg["_points"]
    return {
        "start": clean_label(route[0]) if route else "",
        "start_hold": start_hold,
        # the stop-bys shown at the start pin, which no leg arrives at
        "start_batch": list(stopby_holds.names.get(id(route[0]), [])) if route else [],
        "start_batch_at": list(stopby_holds.places.get(id(route[0]), [])) if route else [],
        # the closed places (the editor's "Closed"), for the outro's own section after the stop-bys
        "closed": [clean_label(w) for w in closed],
        "closed_at": [[w.get("lat"), w.get("lng")] for w in closed],
        "closed_facts": [_short_fact(w) for w in closed],
        "legs": legs,
        "total_km": round(sum(l["km"] for l in legs), 2),
        "total_minutes": int(project.get("settings", {}).get("total_time_minutes") or sum(l["minutes"] for l in legs)),
    }


def load_brief(project_config_path: str) -> dict:
    """build_brief for a project on disk (its route cache in .navivi)."""
    from services.projectfiles import ROUTE_CACHE, meta_file

    config_path = Path(project_config_path)
    project = json.loads(config_path.read_text(encoding="utf-8"))
    try:
        cache = json.loads(meta_file(config_path.parent, ROUTE_CACHE).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        cache = {}
    return build_brief(project, cache)


def _merged_pieces(legs: List[dict]) -> List[dict]:
    """The pieces of `legs` in order, neighbours of the same mode joined into one."""
    pieces: List[dict] = []
    for leg in legs:
        for piece in leg.get("pieces") or [{"mode": leg["mode"], "km": leg["km"], "minutes": leg["minutes"]}]:
            if pieces and pieces[-1]["mode"] == piece["mode"]:
                pieces[-1] = {
                    "mode": piece["mode"],
                    "km": round(pieces[-1]["km"] + piece["km"], 2),
                    "minutes": pieces[-1]["minutes"] + piece["minutes"],
                }
            else:
                pieces.append(dict(piece))
    return pieces


def _trip(brief: dict, legs: List[dict], is_first: bool) -> dict:
    """One trip of `journeys`: `legs` told as a single leg, the places between them as `via`."""
    pieces = _merged_pieces(legs)
    by_mode: Dict[str, float] = {}
    for piece in pieces:
        by_mode[piece["mode"]] = by_mode.get(piece["mode"], 0.0) + piece["km"]
    first, last = legs[0], legs[-1]
    return {
        "from": first["from"],
        "to": last["to"],
        "to_number": last["to_number"],
        "mode": max(by_mode, key=by_mode.get),
        "km": round(sum(l["km"] for l in legs), 2),
        "minutes": sum(p["minutes"] for p in pieces),
        "pieces": pieces,
        "heading": heading(*first["from_at"], *last["to_at"]),
        "winding": any(l["winding"] for l in legs),
        "passes": [p for l in legs for p in l["passes"]],
        "via": [l["to"] for l in legs[:-1]],
        "via_numbers": [l["to_number"] for l in legs[:-1]],
        # km into the trip at which each via place is reached
        "via_km": [round(sum(x["km"] for x in legs[:k + 1]), 2) for k in range(len(legs) - 1)],
        "leg_facts": [(l["heading"], l["minutes"], l["km"]) for l in legs],
        "via_hold": round(
            sum(l.get("hold_at_to", 0.0) for l in legs[:-1])
            + (brief.get("start_hold", 0.0) if is_first else 0.0), 2
        ),
        "hold_at_to": last.get("hold_at_to", 0.0),
        "batch": list(last.get("batch", [])),
        "legs": len(legs),
        "via_batches": [
            (l["to"], l["batch"], l.get("batch_facts") or [""] * len(l["batch"]))
            for l in legs[:-1] if l.get("batch")
        ],
        "is_return": last["is_return"],
        "from_at": first["from_at"],
        "to_at": last["to_at"],
    }


def journeys(brief: dict, stops: Optional[set] = None) -> List[dict]:
    groups: List[List[dict]] = [[]]
    for leg in brief["legs"]:
        groups[-1].append(leg)
        if leg["to_number"] is not None and (stops is None or leg["to_number"] in stops):
            groups.append([])
    out: List[dict] = []
    for legs in (g for g in groups if g):
        out.append(_trip(brief, legs, is_first=not out))
    return out


def _minutes_phrase(minutes: int) -> str:
    return f"{minutes}分ほど" if minutes < 60 else f"{minutes // 60}時間{minutes % 60}分ほど" if minutes % 60 else f"{minutes // 60}時間ほど"


_WALK_WORDINGS = [
    ("次は{h}へ。", "{time}歩くと、{to}です。"),
    ("続いて{h}へ。", "{time}進むと、{to}に着きます。"),
    ("ここから{h}へ。", "{time}歩いて、{to}を目指します。"),
    ("道は{h}へと続きます。", "{time}で、{to}です。"),
]
LONGEST_LEG_MIN_MINUTES = 30


def _crossing_texts(leg: dict, pieces: List[dict], passes: str, arrive: str) -> List[str]:
    """Ways to tell a walk / boat / walk leg, longest first."""
    to = leg["to"]
    steps = []
    for piece in pieces:
        piece_time = _minutes_phrase(piece["minutes"])
        steps.append(f"船で{piece_time}渡り" if piece["mode"] == "ferry" else f"{piece_time}歩き")
    head = "最後は" if leg["is_return"] else "ここからは"
    boat = _minutes_phrase(next(p["minutes"] for p in pieces if p["mode"] == "ferry"))
    return [f"{head}、{passes}{'、'.join(steps)}、{to}{arrive}。",
            f"船で{boat}渡り、{to}{arrive}。", f"船で{to}{arrive}。"]


def transition_texts(leg: dict, variant: int = 0) -> List[str]:
    to = leg["to"]
    arrive = "へ戻ります" if leg["is_return"] else "へ向かいます"
    via = leg.get("via") or []
    passes = (
        f"{'や'.join(via)}に立ち寄りながら、" if via
        else f"{'や'.join(leg['passes'])}を眺めながら、" if leg["passes"] else ""
    )
    pieces = leg.get("pieces") or [{"mode": leg["mode"], "minutes": leg["minutes"]}]
    time = _minutes_phrase(leg["minutes"])
    short = f"{to}{arrive}。"
    if len(pieces) > 1:  # walk / boat / walk
        return _crossing_texts(leg, pieces, passes, arrive)
    if leg["mode"] == "ferry":
        return [f"{leg['from']}から船に乗り、{time}で{to}へ渡ります。", f"船で{time}、{to}へ。", f"船で{to}へ。"]
    if leg["mode"] in ("car", "driving"):
        return [f"ここからは車で{leg['heading']}へ。{passes}{time}走って、{to}{arrive}。",
                f"車で{time}、{to}{arrive}。", short]
    if leg["mode"] == "airplane":
        return [f"ここからは空の旅。{time}で{to}{arrive}。", f"空路で{to}へ。"]
    if leg["is_return"]:
        return [f"最後は、{passes}{time}歩いて{to}{arrive}。", f"{time}歩いて{to}{arrive}。", short]
    road = "曲がりくねった道を" if leg["winding"] else ""
    through = [f"{leg['heading']}へ。{'、'.join(via)}を通って、{time}で{to}へ。"] if len(via) > 1 else []
    lead, walk = _WALK_WORDINGS[variant % len(_WALK_WORDINGS)]
    lead = lead.format(h=leg["heading"])
    walk = walk.format(time=time, to=to)
    full = f"{lead}{passes}{road}{walk}"
    longest = [f"ここからが一番長い区間です。{full}"] if leg.get("longest") else []
    plain = [f"{lead}{passes}{walk}"] if road else []
    return [*longest, full, *plain, *through, f"{leg['heading']}へ{time}、{to}へ。", f"{to}へ。"]


def transition_text(leg: dict, limit: Optional[int] = None, variant: int = 0) -> str:
    texts = transition_texts(leg, variant)
    required = list(leg.get("via") or []) + list(leg.get("passes") or [])
    if required:
        named = [t for t in texts if all(name in t for name in required)]
        texts = named or texts
    if limit is None:
        return texts[0]
    fit = next((t for t in texts if len(t) <= limit * 1.15), None)
    if fit is not None:
        return fit
    if required:
        return f"{'、'.join(required)}を経て、{leg['to']}へ。"
    return texts[-1]
