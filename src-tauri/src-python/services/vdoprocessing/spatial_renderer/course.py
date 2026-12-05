"""The "course" overview (settings.overview_style "course"): the whole route is
shown at once, then traced from the start while each stop's photo card pops in
beside it and stays, a stats card slides in with the totals, and the stop-bys
appear last. Timed by the course script's cues: {start} (the trace starts),
{n} (stop n reached; with {go} cues, only {go} stops are timed, at their {go}),
{end} (trace done, stats card) and {extras} (stop-bys).
"""

import math
import tempfile
from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Set, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from services import tuning
from services.vdoprocessing.route_inputs import same_place
from services.mapfetcher.graphicengine.hud import rail_left
from services.mapfetcher.graphicengine.glyphs import drawable
from services.mapfetcher.graphicengine.popup_box import fill_card_shape
from services.logger.progress import tracker
from services.vdoprocessing.storyboard import of as storyboard_of
from services.vdoprocessing.vdoexporter import VideoExporter

from .course_themed import ThemedPanels, themed_panels
from .notice_callouts import NoticeCallouts
from .base import logger
from .card_spots import densify
from .overview_pacing import mode_at_fraction
from .permit import PermitCallout
from .cluster_zoom import (
    cluster_views, moved_to, pin_width, smoothstep as _smoothstep,
    crop_zoom as _crop_zoom, pin_in_view as _pin_in_view, view_key as _view_key)
from . import spotlight
from .layout_geometry import zoom_card_alphas
from services.vdoprocessing.overview_model import CardSpot, CardStyle, Place, PlaceTiming, known

_STORYBOARD = storyboard_of("course")  # this module renders the course storyboard
_TIMINGS = _STORYBOARD.timings
_MIN_ANCHOR_GAP_SECONDS = 0.4
_LAST_LEG_MAX_SECONDS = 4.0  # the walk to the last stop never takes longer than this
_TRACE_TAIL_SECONDS = 0.6  # the transport icon fades out over this once the trace is done
_NOTICE_FADE_SECONDS = 0.5
_LABEL_GAP_PX = 6  # between a stop-by's pin and the name beside it
_EXTRAS_TAIL_SECONDS = 1.5  # the last kind's last pin is up at least this long before the end
_RIPPLE_SECONDS = 0.9  # the ring a pin sends out as it comes up
_BADGE_DIM = 0.0  # the walked stops' badges go once the stop-bys come up: half-seen, they muddied the new ones


def trace_anchors(
    stop_dists: List[Tuple],
    total_dist: float,
    route_at: float,
    end_at: Optional[float],
    legs: int,
) -> List[Tuple]:
    """(seconds, distance along the route) the trace passes through, in order.
    `stop_dists` is (cue seconds or None, distance[, stops]) per place in route
    order; places without a cue are passed on the way. A cued place with
    stops=False (named mid-sentence, no {go}) becomes (seconds, distance, False):
    the trace goes through it without slowing. (seconds, distance, True, until)
    arrives at `seconds` and waits there until `until`. Without any cue the trace runs
    COURSE_SECONDS_PER_LEG per leg, within COURSE_TRACE_MIN..MAX_SECONDS."""
    anchors: List[Tuple] = [(route_at, 0.0)]
    for cue, dist, *rest in stop_dists:
        if cue is None or dist <= anchors[-1][1]:
            continue
        if cue < anchors[-1][0] + _MIN_ANCHOR_GAP_SECONDS:
            until = rest[1] if len(rest) > 1 else None
            if until is None or until < anchors[-1][0] + 3 * _MIN_ANCHOR_GAP_SECONDS:
                continue
            # "{go}{n}": named the moment the walker leaves the stop before; it still goes there and waits.
            cue = anchors[-1][0] + min(1.0, (until - anchors[-1][0]) / 2)
        anchors.append((float(cue), float(dist)) if not rest or rest[0] else (float(cue), float(dist), False))
        if len(rest) > 1 and rest[1] is not None and rest[1] > cue + _MIN_ANCHOR_GAP_SECONDS:
            anchors.append((float(rest[1]), float(dist)))
    if end_at is not None and end_at > anchors[-1][0] + _MIN_ANCHOR_GAP_SECONDS:
        arrive = float(end_at)
        if len(anchors) > 1 and anchors[-1][1] < total_dist:
            # The last stretch goes at the pace so far (2..LAST_LEG_MAX_SECONDS) and rests at the end;
            # stretching it to the end cue made a short walk crawl while the voice talked on.
            pace = anchors[-1][1] / max(1e-6, anchors[-1][0] - route_at)
            take = min(_LAST_LEG_MAX_SECONDS, max(2.0, (total_dist - anchors[-1][1]) / max(1e-6, pace)))
            arrive = min(arrive, anchors[-1][0] + take)
        anchors.append((arrive, total_dist))
    elif anchors[-1][1] < total_dist:
        if len(anchors) > 1:
            # the rest at the pace so far
            speed = anchors[-1][1] / max(1e-6, anchors[-1][0] - route_at)
            rest = (total_dist - anchors[-1][1]) / max(1e-6, speed)
        else:
            rest = min(tuning.COURSE_TRACE_MAX_SECONDS,
                       max(tuning.COURSE_TRACE_MIN_SECONDS, legs * tuning.COURSE_SECONDS_PER_LEG))
        anchors.append((anchors[-1][0] + max(2.0, rest), total_dist))
    return hold_before_slow_stretches(relax_anchors(anchors))


def hold_before_slow_stretches(anchors: List[Tuple], share: float = tuning.COURSE_MIN_PACE_SHARE) -> List[Tuple]:
    """A stretch slower than `share` of the trace's average pace (places close together, named seconds apart)
    waits where it starts and then goes at that pace, still arriving on time, instead of crawling."""
    span = anchors[-1][0] - anchors[0][0] if len(anchors) > 1 else 0.0
    if span <= 0 or share <= 0:
        return anchors
    floor = share * (anchors[-1][1] - anchors[0][1]) / span
    out = [anchors[0]]
    for b in anchors[1:]:
        a = out[-1]
        dd, dt = b[1] - a[1], b[0] - a[0]
        need = dd / floor if floor > 0 else dt
        if dd > 0 and dt - need > _MIN_ANCHOR_GAP_SECONDS:
            out[-1] = (a[0], a[1])  # it now stops there
            out.append((b[0] - need, a[1]))
        out.append(b)
    return out


def stop_distances(path: np.ndarray, cum: np.ndarray, places: List[Tuple[float, float]], tol: float = 6.0) -> List[float]:
    """Distance along `path` of each place, in route order: the first point after the previous place's where
    the path passes it (within `tol` px of its closest pass from there on)."""
    out, last = [], 0
    for x, y in places:
        rest = path[last:]
        if len(rest):
            d = np.hypot(rest[:, 0] - x, rest[:, 1] - y)
            last += int(np.flatnonzero(d <= d.min() + tol)[0])
        out.append(float(cum[last]))
    return out


def _pin_of(ap: Dict) -> Tuple[float, float]:
    px, py = Place.from_popup(ap).pin
    return float(px), float(py)


def _card_box(scene, graphics, ap: Dict) -> Optional[Tuple[float, float, float, float]]:
    """The drawn box of a stop's card, or None when the course shows no card for it."""
    if ap["index"] not in scene.cards:
        return None
    return CardSpot.from_popup(ap).footprint_box(graphics.cards.beside_card_footprint)


def pin_reveal_time(reached: float, said: float, route_at: float, window: float = tuning.COURSE_CUE_WINDOW_SECONDS) -> float:
    """When a stop's pin shows: when the voice names it (`said`), or when the trace gets there
    if that is within `window` seconds after; never earlier than the voice, never later than the window."""
    said = max(route_at, float(said))
    return min(max(reached, said), said + window)


def relax_anchors(anchors: List[Tuple], window: float = tuning.COURSE_CUE_WINDOW_SECONDS, passes: int = 30) -> List[Tuple]:
    """Eases the pace between cues: a place the trace only passes may be reached up to
    `window` seconds AFTER its cue (never before: a pin should not show ahead of the voice),
    which evens out the speed before and after it. Settling stops, the start and the end keep
    their times, so every cue still lands within 0..window seconds."""
    times = [float(a[0]) for a in anchors]
    cues = list(times)
    for _ in range(passes):
        for i in range(1, len(anchors) - 1):
            if len(anchors[i]) == 2:
                continue  # a stop the trace settles on keeps its cue
            (_, d0), (_, d1), (_, d2) = (a[:2] for a in anchors[i - 1:i + 2])
            if d2 <= d0:
                continue
            even = times[i - 1] + (times[i + 1] - times[i - 1]) * (d1 - d0) / (d2 - d0)
            low = max(cues[i], times[i - 1] + _MIN_ANCHOR_GAP_SECONDS)
            high = min(cues[i] + window, times[i + 1] - _MIN_ANCHOR_GAP_SECONDS)
            if high >= low:
                times[i] = min(high, max(low, even))
    return [(t, *a[1:]) for t, a in zip(times, anchors)]


def _ease(s: float, settle_from: bool, settle_to: bool) -> float:
    s = min(1.0, max(0.0, s))
    if settle_from and settle_to:
        return _smoothstep(s)
    if settle_from:
        return s * s * (2 - s)  # sets off from rest, arrives at speed
    if settle_to:
        return 1 - (1 - s) * (1 - s) * (1 + s)  # arrives at speed, settles
    return s


def distance_at(anchors: List[Tuple], t: float) -> float:
    """How far the trace has got at `t` seconds: it settles on each stop and
    sets off again, and goes straight through a passed place (a 3-tuple anchor)."""
    if t <= anchors[0][0]:
        return anchors[0][1]
    for a, b in zip(anchors, anchors[1:]):
        (t0, d0), (t1, d1) = a[:2], b[:2]
        if t <= t1:
            return d0 + (d1 - d0) * _ease((t - t0) / max(1e-6, t1 - t0), len(a) == 2, len(b) == 2)
    return anchors[-1][1]


class _Timing(NamedTuple):
    """When things happen, in seconds. extras_at / closed_at are None when there is nothing of that kind."""
    anchors: List[Tuple]
    route_at: float
    trace_end: float
    stats_at: float
    extras_at: Optional[float]
    closed_at: Optional[float]
    end_at: float
    stopbys: List[Dict]
    closed: List[Dict]
    sub_at: Optional[float] = None  # when the sub course takes over the picture
    permit_at: Optional[float] = None  # when the permit warning comes in


class _Panels(NamedTuple):
    """The fixed furniture of the frame (stats card, top bar, rail) and the boxes the cards keep clear of."""
    summary_card: Optional[np.ndarray]
    title: Optional[str]
    total_km: Optional[float]
    total_seconds: Optional[float]
    margin: int
    stats_y: int
    rail_marks: List[Tuple[float, str, Tuple]]
    closed_offset: int
    reserved: List[Tuple[float, float, float, float]]
    rail_notices: List[Tuple[float, int]]  # (up from, right edge) of each notice, left to right
    themed: Optional[ThemedPanels] = None  # a themed design draws all the furniture itself


class _Trace(NamedTuple):
    """The drawn route: its points, cumulative length, travel mode per point and line style."""
    path: np.ndarray
    cum: np.ndarray
    pts: List[Tuple[int, int]]
    modes: List[str]
    color: Tuple
    thick: int
    border: int


class _Scene(NamedTuple):
    """What the cards-and-pins layer is drawn from."""
    on_route: List[Dict]
    extras: List[Dict]
    laid_out: List[Dict]
    cards: Dict[int, Dict]
    returns: Set[int]
    labels: Dict[int, Optional[np.ndarray]]
    label_at: Dict[int, Tuple[int, int]]
    total_points: int
    fps: int
    draw_marker: Callable


class _FadeFrom:
    """A video writer whose first `count` frames cross-fade from `still` into what is written."""

    def __init__(self, video, still: np.ndarray, count: int):
        self._video, self._still, self._count, self._n = video, still.copy(), count, 0

    def __getattr__(self, name):
        return getattr(self._video, name)

    def write(self, frame: np.ndarray) -> None:
        if self._n < self._count and frame.shape == self._still.shape:
            a = _smoothstep((self._n + 1) / (self._count + 1))
            frame = cv2.addWeighted(frame, a, self._still, 1.0 - a, 0)
        self._n += 1
        self._video.write(frame)


_SPOT_SCHEDULES: Dict[int, List[Tuple[int, float, float]]] = {}


class _Heading:
    """The transport icon's smoothed heading and the last head position it was measured from."""

    def __init__(self, angle: float):
        self.angle = angle
        self.x: Optional[int] = None
        self.y: Optional[int] = None


def zoom_view(
    t: float, zooms: List[Tuple[float, float, float, float, float]], w: int, h: int,
) -> Optional[Tuple[float, float, float]]:
    """(zoom, crop x, crop y) of the camera at `t` in base-frame pixels, or None at the whole map. The opening
    eases out from the route's own framing (the middle 1/COURSE_OPEN_ZOOM of the wider map, see
    overview_framing._widen); later it eases in on each group of stops while the trace runs through it
    (dense_zooms). The GL map is captured at this view, or the base frame is cropped to it (_crop_zoom)."""
    open_seconds = _TIMINGS["open_zoom_seconds"]
    if t < open_seconds:
        s = tuning.COURSE_OPEN_ZOOM + (1.0 - tuning.COURSE_OPEN_ZOOM) * _smoothstep(t / open_seconds)
        return s, (w - w / s) / 2, (h - h / s) / 2
    ease = tuning.COURSE_DENSE_EASE_SECONDS
    for t_in, t_out, s, x0, y0 in zooms:
        if t_in - ease < t < t_out + ease:
            e = _zoom_ease(t, t_in, t_out)
            return 1.0 + (s - 1.0) * e, x0 * e, y0 * e
    return None


def _zoom_ease(t: float, t_in: float, t_out: float) -> float:
    """0..1: how far in the camera is at `t` for the zoom held from `t_in` to `t_out`, eased in and out."""
    ease = tuning.COURSE_DENSE_EASE_SECONDS
    return _smoothstep(min((t - t_in + ease) / ease, (t_out + ease - t) / ease, 1.0))


def dense_zooms(
    stops: List[Tuple[float, float, float]], path: np.ndarray, cum: np.ndarray, anchors: List[Tuple], w: int, h: int,
    within: float, max_zoom: float = tuning.COURSE_DENSE_ZOOM_MAX, min_stops: int = _STORYBOARD.cluster_min_stops,
) -> List[Tuple[float, float, float, float, float]]:
    """(time in, time out, zoom, crop x, crop y) per cluster of stops along the route (cluster_views): the trace
    reaches the cluster's first stop at `time in` and leaves its last at `time out`. A cluster the camera cannot
    ease into after the opening (or after the zoom before it) stays on the whole map."""
    ease = tuning.COURSE_DENSE_EASE_SECONDS
    out: List[Tuple[float, float, float, float, float]] = []
    for d0, d1, s, cx, cy in cluster_views(stops, path, cum, w, h, within, min_stops, max_zoom):
        t_in, t_out = _reveal_time(anchors, d0), _leave_time(anchors, d1)
        if t_in - ease >= max(_TIMINGS["open_zoom_seconds"], out[-1][1] + ease if out else 0.0):
            out.append((t_in, t_out, s, cx, cy))
    return out


def _first_exit(
    t0: float, s: float, x0: float, y0: float, path: np.ndarray, cum: np.ndarray, anchors: List[Tuple],
    w: int, h: int, margin: float,
) -> Optional[float]:
    """The first time from `t0` the trace head is outside the zoomed view (zoom s at x0, y0), or None."""
    t = t0
    while t < anchors[-1][0]:
        d = distance_at(anchors, t)
        x, y = np.interp(d, cum, path[:, 0]), np.interp(d, cum, path[:, 1])
        if not (x0 + margin <= x <= x0 + w / s - margin and y0 + margin <= y <= y0 + h / s - margin):
            return t
        t += 1 / 30
    return None


def zoom_exit_limits(
    zooms: List[Tuple[float, float, float, float, float]], path: np.ndarray, cum: np.ndarray, anchors: List[Tuple],
    w: int, h: int, margin: float = 90.0,
) -> List[float]:
    """Per zoom, the latest time its zoom-out may end: the trace head's exit from the view less the ease (inf when
    it never leaves), searched from the group's own end."""
    ease = tuning.COURSE_DENSE_EASE_SECONDS
    out = []
    for _t_in, t_out, s, x0, y0 in zooms:
        t_exit = _first_exit(t_out, s, x0, y0, path, cum, anchors, w, h, margin)
        out.append(math.inf if t_exit is None else t_exit - ease)
    return out


def release_zooms_before_exit(
    zooms: List[Tuple[float, float, float, float, float]], path: np.ndarray, cum: np.ndarray, anchors: List[Tuple],
    w: int, h: int, margin: float = 90.0,
) -> List[Tuple[float, float, float, float, float]]:
    """`zooms` with each one let go early enough that its zoom-out is done before the trace head (a ferry
    leaving the pier) leaves the zoomed view, but never before the group's last stop is reached."""
    limits = zoom_exit_limits(zooms, path, cum, anchors, w, h, margin)
    return [(t_in, max(t_in, min(t_out, limit)), s, x0, y0)
            for (t_in, t_out, s, x0, y0), limit in zip(zooms, limits)]


def _drawn_path(smooth_path) -> Tuple[np.ndarray, np.ndarray, float]:
    """(path, cumulative length per point, total length) of the drawn route."""
    path = np.asarray(smooth_path, dtype=float)
    seg = np.hypot(np.diff(path[:, 0]), np.diff(path[:, 1]))
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    return path, cum, float(cum[-1]) or 1.0


def _is_loose(ap: Dict) -> bool:
    """Every stop-by, connected or not, pops up with the others at {extras}, not on the traced route."""
    return bool(ap["data"].get("is_stopby"))


def _split_popups(
    active_popups: List[Dict], total_points: int, path: np.ndarray, cum: np.ndarray, total: float,
) -> Tuple[List[Dict], List[Dict], Optional[Dict]]:
    """(on_route, extras, stop_popup); stamps each on-route stop's `course_dist` along the drawn path."""
    on_route = [ap for ap in active_popups if not _is_loose(ap)]
    extras = [ap for ap in active_popups if _is_loose(ap)]
    stop_popup = next((ap for ap in active_popups if ap["index"] == total_points - 1), None)

    # [NOTE] [Course] In route order, the first place after the previous stop where the path passes it (within a
    # few px of its closest pass). Estimating it from its share of the raw route first put the island loop's
    # stops (and a pier passed twice) at the wrong pass.
    for ap, dist in zip(on_route, stop_distances(path, cum, [(ap["x"], ap["y"]) for ap in on_route])):
        PlaceTiming.stamp(ap, course_dist=0.0 if ap["index"] == 0 else dist)
    if stop_popup is not None:
        PlaceTiming.stamp(stop_popup, course_dist=total)
    # A return stop shows an earlier stop's number: the voice's second {n} is its cue ("4#2", see cues.py).
    visits: Dict[str, int] = {}
    for ap in on_route:
        if ap["index"] != 0:
            number = str(ap.get("order"))
            visits[number] = visits.get(number, 0) + 1
            ap["cue_key"] = number if visits[number] == 1 else f"{number}#{visits[number]}"
    return on_route, extras, stop_popup


def _return_stops(numbered: List[Dict], on_route: List[Dict], stop_popup: Optional[Dict], is_loop: bool) -> Set[int]:
    """ids of the stops that draw no pin or card of their own. A return stop ("Add return stop": a copy of an
    earlier stop, same place) is still walked to on its cue, but not drawn over the original."""
    returns = {
        id(ap) for ap in numbered
        if any(same_place(ap["data"], b["data"]) for b in on_route[:on_route.index(ap)])
    }
    if is_loop and stop_popup is not None:
        returns.add(id(stop_popup))  # the start pin already shows a loop's end (half green, half red)
    return returns


def _arrive_cue(ap: Dict, cues: Dict, any_go: bool) -> Tuple:
    """A {go} stop is reached when its name is said and the walker waits there until {go} (arriving at {go}
    spread the walk over the whole description: a crawl between close stops). A stop named without a {go} is
    passed at the second its name is said."""
    name = cues.get(ap["cue_key"])
    if not any_go:
        return (name, PlaceTiming.from_popup(ap).course_dist)
    go = cues.get(f"go{ap['cue_key']}")
    if go is None or ap["data"].get("pause_at_waypoint") is False:  # "Pause at Location" off: passed
        return (name, PlaceTiming.from_popup(ap).course_dist, False)
    if name is not None and float(name) < float(go):
        return (float(name), PlaceTiming.from_popup(ap).course_dist, True, float(go))
    return (float(go), PlaceTiming.from_popup(ap).course_dist)


def _course_timing(
    cues: Dict, audio_seconds: float, numbered: List[Dict], extras: List[Dict], total: float,
    recap_hold: float = tuning.OVERVIEW_RECAP_HOLD_SECONDS, sub_seconds: float = 0.0,
) -> _Timing:
    """`sub_seconds`: how long the sub course plays (0: there is none)."""
    # The trace sets off at {start}, but never before the map has finished opening.
    route_at = max(float(cues.get("start", 0.0)), _TIMINGS["open_zoom_seconds"])
    any_go = any(str(k).startswith("go") for k in cues)
    anchors = trace_anchors(
        [_arrive_cue(ap, cues, any_go) for ap in numbered],
        total, route_at, cues.get("end"), max(1, len(numbered) + 1),
    )
    said_totals, said_goal = cues.get("distance"), cues.get("end")
    dists = [PlaceTiming.from_popup(ap).course_dist for ap in numbered]
    last_stop = max((d for d in dists if d < total - 1.0), default=0.0)
    if (sub_seconds <= 0 and last_stop > 0 and said_totals is not None and said_goal is not None
            and route_at + 1.0 < said_totals < said_goal - 1.0):
        anchors = hold_for_goal(anchors, last_stop, float(said_totals), float(said_goal), total)
    trace_end = anchors[-1][0]
    # The totals card comes in at {distance} ("…キロの旅でした"), else when the trace ends.
    stats_at = float(cues.get("distance", cues.get("end", trace_end + 0.5)))
    # Stop-bys come at {extras}, closed places (red ×) at {closed}. A group whose cue the script lacks is not shown.
    extras_at = float(cues["extras"]) if "extras" in cues else None
    closed_at = float(cues["closed"]) if "closed" in cues else None
    stopbys = [ap for ap in extras if extras_at is not None and not ap["data"].get("inaccessible")]
    closed = [ap for ap in extras if closed_at is not None and ap["data"].get("inaccessible")]
    sub_at, sub_end = None, 0.0
    if sub_seconds > 0:  # after the totals card; stop-bys and closed places wait until it is over
        sub_at = stats_at + recap_hold
        sub_end = sub_at + sub_seconds
        first = min((at for at in (extras_at, closed_at) if at is not None), default=sub_end)
        wait = max(0.0, sub_end - first)
        extras_at = None if extras_at is None else extras_at + wait
        closed_at = None if closed_at is None else closed_at + wait
    end_at = max(
        sub_end,
        audio_seconds + 0.3 if audio_seconds else trace_end + 6.0,
        stats_at + (max(2.0, recap_hold) if "distance" in cues else 2.0),
        (extras_at + 3.0) if extras_at is not None else 0.0,
        (closed_at + 3.0) if closed_at is not None else 0.0,
    )
    permit_at = None
    if any(ap["data"].get("permit_note") for ap in stopbys):  # without {permit}: a moment after the pins are up
        permit_at = float(cues["permit"]) if "permit" in cues else extras_at + 2.0
    return _Timing(
        anchors, route_at, trace_end, stats_at, extras_at, closed_at, end_at, stopbys, closed, sub_at, permit_at)


def hold_for_goal(
    anchors: List[Tuple], last_stop: float, totals_at: float, goal_at: float, total: float,
) -> List[Tuple]:
    """The voice gives the totals before it names the goal: the trace is at the last stop by then (at its own cue,
    if it has an earlier one), waits there, and runs the last stretch as the goal is said."""
    arrive = totals_at - 0.5
    arrive = next((a[0] for a in anchors if abs(a[1] - last_stop) < 1e-6 and a[0] < arrive), arrive)
    before = [a for a in anchors if a[1] < last_stop - 1e-6 and a[0] < arrive - _MIN_ANCHOR_GAP_SECONDS]
    return before + [(arrive, last_stop), (goal_at, last_stop), (goal_at + tuning.COURSE_GOAL_LEG_SECONDS, total)]


def _reveal_time(anchors: List[Tuple], dist: float) -> float:
    """The first moment the trace has reached `dist`."""
    for (t0, _d0, *_), (t1, d1, *_) in zip(anchors, anchors[1:]):
        if dist <= d1 + 1e-6:
            lo, hi = t0, t1
            for _ in range(30):  # distance_at is monotonic: bisect
                mid = (lo + hi) / 2
                if distance_at(anchors, mid) >= dist - 1e-6:
                    hi = mid
                else:
                    lo = mid
            return hi
    return anchors[-1][0]


def _leave_time(anchors: List[Tuple], dist: float) -> float:
    """The last moment the trace is still at `dist` (it waits there until {go}); the trace's end for the route's."""
    lo, hi = anchors[0][0], anchors[-1][0]
    for _ in range(40):  # distance_at is monotonic: bisect
        mid = (lo + hi) / 2
        if distance_at(anchors, mid) <= dist + 1e-6:
            lo = mid
        else:
            hi = mid
    return lo


def _set_reveal_times(
    on_route: List[Dict], stop_popup: Optional[Dict], cues: Dict, timing: _Timing, fps: int,
) -> None:
    """Stamps `course_at` on every stop (and `pop_frame` on the stop-bys and closed places)."""
    for ap in on_route:
        PlaceTiming.stamp(ap, course_at=timing.route_at if ap["index"] == 0
                          else _reveal_time(timing.anchors, PlaceTiming.from_popup(ap).course_dist))
        # A pin and its card appear when the voice names the stop: never before, and
        # at most COURSE_CUE_WINDOW_SECONDS after, wherever the trace is by then.
        said = cues.get(ap.get("cue_key"))
        if said is not None and ap["index"] != 0 and ap is not stop_popup:
            PlaceTiming.stamp(ap, course_at=pin_reveal_time(PlaceTiming.from_popup(ap).course_at, said, timing.route_at))
    # Each kind's pins come one at a time across their own sentence (to the next kind's cue, or the end),
    # so the still map after the trace keeps moving with the voice instead of popping all at once.
    spans = ((timing.stopbys, timing.extras_at, timing.closed_at), (timing.closed, timing.closed_at, None))
    for group, at, until in spans:
        start = at if at is not None else timing.end_at
        room = max(0.0, (until if until is not None else timing.end_at - _EXTRAS_TAIL_SECONDS) - start)
        step = min(tuning.COURSE_STOPBY_MAX_STEP_SECONDS,
                   max(tuning.COURSE_STOPBY_STAGGER_SECONDS, room * 0.8 / max(1, len(group))))
        for k, ap in enumerate(group):
            at = start + k * step
            PlaceTiming.stamp(ap, course_at=at, pop_frame=int(round(at * fps)))


def _log_timing(timing: _Timing, cards: int) -> None:
    logger.info(
        "Course overview: %.1fs (route from %.1fs, traced by %.1fs, stats at %.1fs%s); %d card(s).",
        timing.end_at, timing.route_at, timing.trace_end, timing.stats_at,
        f", stop-bys at {timing.extras_at:.1f}s" if timing.extras_at is not None else "", cards,
    )


class CourseOverview:
    """The "course" overview: the whole route first, then the trace (SpatialRenderer.course)."""

    def __init__(self, renderer) -> None:
        self.renderer = renderer

    def _render_course_overview(
        self,
        current_bg: np.ndarray,
        w: int,
        h: int,
        fps: int,
        points: List,
        smooth_path,
        mode_breakpoints,
        cum_smooth_dist: Optional[np.ndarray],
        total_smooth_dist: float,
        active_popups: List[Dict],
        route_obstacle_arr: np.ndarray,
        summary: Optional[Dict],
        overview_path: str,
        bounding_box: Optional[Dict[str, float]] = None,
        preview_only: bool = False,
    ) -> str:
        """Renders the course overview video; with `preview_only`, just its last frame (laid out exactly as the video
        is) to a PNG beside `overview_path`, no GL captures and no video, for a quick look at the badges."""
        # An earlier render's spots: a new scene can get a dead one's id().
        _SPOT_SCHEDULES.clear()
        self.__dict__.pop("_spot_centers", None)
        self.__dict__.pop("_zoom_card_sides", None)
        cues = dict(self.renderer.config.get("overview_cue_seconds") or {})
        audio_seconds = float(self.renderer.config.get("overview_audio_seconds") or 0.0)
        total_points = len(points)

        path, cum, total = _drawn_path(smooth_path)
        on_route, extras, stop_popup = _split_popups(active_popups, total_points, path, cum, total)
        modes = self._course_modes(points, on_route, total, cum, mode_breakpoints)
        numbered = [ap for ap in on_route if ap["index"] != 0 and ap is not stop_popup]
        returns = _return_stops(numbered, on_route, stop_popup, self.renderer._is_loop_route)
        timing = _course_timing(
            cues, audio_seconds, numbered, extras, total,
            float(self.renderer.config.get("overview_recap_hold_seconds", tuning.OVERVIEW_RECAP_HOLD_SECONDS)),
            self.renderer.walk._sub_course_frames(fps) / fps)
        extras = sorted(timing.stopbys + timing.closed, key=lambda ap: ap["index"])  # only those with a cue
        panels = self._course_panels(
            summary, w, h, on_route, timing, total_points, total_smooth_dist, cum, modes)
        # The drawn path resampled every few px: a ferry leg is one long segment whose raw points are
        # only its ends, so a badge or card on the middle of it counted as covering no route.
        dense = densify(path)
        self._course_route_px = dense  # zoomed cards keep off the route too (_zoom_card_place)
        obstacles = dense if route_obstacle_arr is None or not len(route_obstacle_arr) else np.vstack(
            [dense, route_obstacle_arr])
        # The stop-by / closed notices are callouts on the map now (notice_callouts.py), not banners at the foot: their
        # old places are given back to the cards.
        themed = panels.themed
        notices_wanted = themed is None or themed.show_notices
        if themed is not None and themed.show_notices:
            del panels.reserved[len(themed.cards):]  # reserved is the HUD cards' boxes, then the banners'
            themed.show_notices = False
        self._course_reserved = list(panels.reserved)
        laid_out, cards = self._course_cards(
            on_route, extras, returns, stop_popup, panels.reserved, obstacles, w, h, route_line=dense)
        _set_reveal_times(on_route, stop_popup, cues, timing, fps)
        from services.mapbox_token import resolve_mapbox_token

        gl = bounding_box is not None and bool(resolve_mapbox_token((self.renderer._get_job_config() or {}).get("settings")))
        self._course_zooms = dense_zooms(
            # where each stop really is, not where pins.declutter nudged its pin
            [(PlaceTiming.from_popup(ap).course_dist, ap["x"], ap["y"]) for ap in on_route if id(ap) not in returns],
            path, cum, timing.anchors, w, h, pin_width(self.renderer.graphics),
            tuning.COURSE_DENSE_ZOOM_MAX_GL if gl else tuning.COURSE_DENSE_ZOOM_MAX
        ) if _STORYBOARD.cluster_zoom else []
        self._course_zooms = release_zooms_before_exit(self._course_zooms, path, cum, timing.anchors, w, h)

        route_bg, trace = self._course_route_plate(current_bg, path, cum, modes)
        labels, label_at = self._course_extra_labels(extras, cards, laid_out, on_route, w, h)
        # Every stop its numbered teardrop: a plain dot for the few cards beside theirs read as a missing pin.
        draw_marker = self.renderer.pins.draw
        scene = _Scene(on_route, extras, laid_out, cards, returns, labels, label_at, total_points, fps, draw_marker)
        self._course_warning = self._course_permit(scene, timing, dense, panels.reserved, w, h)
        self._course_callouts = (
            self._course_notice_callouts(scene, timing, panels, dense, w, h) if notices_wanted else None)

        _log_timing(timing, len(laid_out))
        if preview_only:
            n = max(0, int(math.ceil(timing.end_at * fps)) - 1)
            state = self._course_plate_state(scene, n / fps, timing.extras_at, timing.trace_end)
            keep, layer = self._course_overlay(scene, state, route_bg)
            frame = self._course_frame(n, n / fps, route_bg, keep, layer, trace, timing, panels,
                                       _Heading(self.renderer._initial_heading(trace.path)), total_smooth_dist)
            png = overview_path.rsplit(".", 1)[0] + "_recap.png"
            cv2.imencode(".png", frame)[1].tofile(png)  # imwrite fails on non-ASCII Windows paths
            return png
        views = [v for i in range(int(math.ceil(timing.end_at * fps)))
                 if (v := zoom_view(i / fps, self._course_zooms, w, h)) is not None]
        with tempfile.TemporaryDirectory(prefix="navivi_course_zoom_") as gl_dir:
            self._course_gl = self.renderer.zoom._gl_view_frames(views, bounding_box, w, h, gl_dir)
            self._zoom_card_sides = {}
            video = VideoExporter(overview_path, w, h, fps)
            tracker.begin_substeps(max(1, int(timing.end_at)))
            self._course_play(video, scene, route_bg, trace, timing, panels, total_smooth_dist, current_bg)
            self._course_gl = {}

        # After the voice, the walk overview's ending: the GL zoom to the start and its photo.
        hard_ended = False
        if stop_popup is not None and self.renderer.config.get("enable_ending_highlight", True):
            hard_ended = self._course_ending(
                video, w, h, fps, route_bg, trace, scene, stop_popup, active_popups, bounding_box)

        for ap in active_popups:
            ap["data"]["triggered"] = False
            ap["data"]["arrived"] = False
        self.renderer.last_rendered_seconds = video.frames_written / fps
        self.renderer.last_ending_hard_ended = hard_ended
        return video.release(overview_path)

    def _course_route_plate(
        self, current_bg: np.ndarray, path: np.ndarray, cum: np.ndarray, modes: List[str],
    ) -> Tuple[np.ndarray, _Trace]:
        """The planned route under everything, drawn once, and the style the trace is drawn over it in."""
        route_bg = current_bg.copy()
        pts = [(int(x), int(y)) for x, y in path]
        self.renderer.graphics.draw.draw_path(route_bg, pts, modes)
        on_black = np.zeros_like(route_bg)  # where the route is, so the leader lines can pass behind it
        self.renderer.graphics.draw.draw_path(on_black, pts, modes)
        self._course_route_mask = on_black.any(axis=2)
        return route_bg, _Trace(
            path, cum, pts, modes,
            tuple(self.renderer.config.get("course_trace_color") or tuning.COURSE_TRACE_COLOR),
            max(3, int(round(self.renderer.graphics.line_thickness * 1.4))),
            self.renderer.graphics.line_border_thickness,
        )

    def _course_modes(
        self, points: List, on_route: List[Dict], total: float, cum: np.ndarray, mode_breakpoints,
    ) -> List[str]:
        """Travel mode along the drawn path: each stop pinned to its own place on it, the raw route's mode read in
        between (by share of the whole route; the island walk showed the boat until the return)."""
        raw = np.hypot(np.diff([p[0] for p in points]), np.diff([p[1] for p in points]))
        raw_cum = np.concatenate([[0.0], np.cumsum(raw)])
        raw_total = float(raw_cum[-1]) or 1.0
        knots = sorted({(0.0, 0.0), (total, 1.0)} | {
            (PlaceTiming.from_popup(ap).course_dist, float(raw_cum[min(ap["index"], len(raw_cum) - 1)]) / raw_total)
            for ap in on_route
        })
        xs, fs = [k[0] for k in knots], np.maximum.accumulate([k[1] for k in knots])
        return [mode_at_fraction(mode_breakpoints, float(np.interp(c, xs, fs))) for c in cum]

    def _course_panels(
        self, summary: Optional[Dict], w: int, h: int, on_route: List[Dict], timing: _Timing,
        total_points: int, total_smooth_dist: float, cum: Sequence[float] = (), modes: Sequence[str] = (),
    ) -> _Panels:
        """Everything fixed on the frame, and `reserved`: the boxes the cards are laid out clear of (the
        top bar, the stats card, the progress rail and the stop-by notices)."""
        summary = self.renderer.config.get("course_summary") or summary  # the numbers the script speaks
        leg_stops = self._course_leg_stops(on_route, total_points)
        margin = int(h * 0.03)
        hud = self.renderer.config.get("hud")
        if hud:  # the travel-mode figures go top right here (the bottom left holds the stop-by notices)
            hud = {**hud, "layout": {"modes": {"anchor": "top-right"}, **(hud.get("layout") or {})}}
        themed = themed_panels(
            self.renderer.graphics, hud, w, h, summary, leg_stops, cum, modes, self.renderer._is_loop_route,
            bool(timing.stopbys), bool(timing.closed)) if hud else None
        if themed is not None:
            return _Panels(None, None, None, None, margin, 0, [], themed.closed_offset, themed.reserved, [], themed)
        summary_card = None
        if summary:
            # The discs-and-chips template unless the theme names a design: the corners already hold the top bar's
            # panels, and a third accent panel there was one too many (summary_card_style is the walk's).
            themed = tuning.overview_theme(self.renderer.config.get("overview_theme")).get("card_style")
            draw = self.renderer.graphics.summary.render_summary_card if themed else self.renderer.graphics.summary.create_summary_card_circles
            summary_card = draw(
                distance_km=summary.get("total_distance_km", 0.0),
                duration_seconds=summary.get("total_duration_seconds", 0.0),
                mode_breakdown=summary.get("mode_breakdown"),
                mode_duration=summary.get("mode_duration"),
            )
        title = getattr(self.renderer, "_hud_title", None)
        total_km, total_seconds = (summary or {}).get("total_distance_km"), (summary or {}).get("total_duration_seconds")
        margin = int(h * 0.03)
        reserved: List[Tuple[float, float, float, float]] = []

        # The top bar at its widest (nothing of the route traced yet).
        left, right = self.renderer.graphics.hud.overview_hud_panels(
            w, title, total_km, total_seconds, total_km, total_seconds)
        if left is not None:
            reserved.append((0.0, 0.0, float(margin * 2 + left.size[0]), float(margin * 2 + left.size[1])))
        if right is not None:
            reserved.append((float(w - margin - right.size[0]), 0.0, float(w), float(margin * 2 + right.size[1])))
        # The stats card hangs under the right panel: the foot of the frame is the progress rail's.
        stats_y = margin + ((right.size[1] + 12) if right is not None else 0)
        if summary_card is not None:
            ch, cw = summary_card.shape[:2]
            reserved.append((w - cw - float(margin), float(stats_y), float(w), float(stats_y + ch)))
        rail_marks = self._course_rail_marks(on_route, total_points, total_smooth_dist)
        rail_h = self.renderer.graphics.hud.route_progress_rail_height(h) if rail_marks else 0
        if rail_h:
            reserved.append((0.0, float(h - margin - rail_h), float(w), float(h)))
        before = len(reserved)
        closed_offset = self._reserve_notices(reserved, timing, w, h)
        shown = [at for at, group in ((timing.extras_at, timing.stopbys), (timing.closed_at, timing.closed)) if group]
        rail_notices = [(at, int(box[2])) for at, box in zip(shown, reserved[before:])]  # (up from, right edge)
        return _Panels(summary_card, title, total_km, total_seconds, margin, stats_y,
                       rail_marks, closed_offset, reserved, rail_notices)

    def _course_leg_stops(self, on_route: List[Dict], total_points: int) -> List[Tuple[float, str, str]]:
        """(distance, glyph, name) per named stop, in route order: the themed design's progress strip."""
        leg_stops: List[Tuple[float, str, str]] = []
        for ap in on_route:
            name = str(ap.get("label") or "").strip()
            course_dist = PlaceTiming.from_popup(ap).course_dist
            if name and (not leg_stops or course_dist > leg_stops[-1][0]):
                glyph, _, _ = self.renderer.pins.label_and_color(ap, total_points)
                leg_stops.append((float(course_dist), str(glyph or ""), name))
        return leg_stops

    def _course_rail_marks(
        self, on_route: List[Dict], total_points: int, total_smooth_dist: float,
    ) -> List[Tuple[float, str, Tuple]]:
        """The progress rail's ticks: the whole route as one line across the foot, a tick per stop."""
        rail_marks = []
        for ap in on_route:
            glyph, color, _ = self.renderer.pins.label_and_color(ap, total_points)
            if glyph == "E":  # loop routes give "E" the start's green; the rail's goal mark is always red
                color = tuning.RAIL_END_COLOR
            # pins.color returns None for a stop not yet reached, meaning "the default".
            rail_marks.append((
                float(PlaceTiming.from_popup(ap).course_dist) / max(1e-6, total_smooth_dist),
                str(glyph if glyph is not None else ""),
                tuple(color or self.renderer.graphics.marker_color)[:3],
            ))
        return rail_marks

    def _reserve_notices(self, reserved: List, timing: _Timing, w: int, h: int) -> int:
        """Adds the stop-by notice (bottom left) and the closed-place one beside it to `reserved`;
        returns the closed notice's x offset."""
        closed_offset = 0
        if timing.stopbys:
            box = self.renderer.graphics.hud.stopby_notice_box(w, h)
            reserved.append(tuple(float(v) for v in box))
            closed_offset = box[2] - box[0] + int(24 * h / 1080)
        if timing.closed:
            reserved.append(tuple(float(v) for v in self.renderer.graphics.hud.stopby_notice_box(
                w, h, "closed", closed_offset)))
        return closed_offset

    def _course_cards(
        self, on_route: List[Dict], extras: List[Dict], returns: Set[int], stop_popup: Optional[Dict],
        reserved: List, route_obstacle_arr: np.ndarray, w: int, h: int, route_line: Optional[np.ndarray] = None,
    ) -> Tuple[List[Dict], Dict[int, Dict]]:
        """(laid_out, cards by index): one card per place with a photo, at its one spot and size for the whole video
        ("stay_box" / "stay_scale", laid out as the walk's: _layout_ring_cards), clear of the headline, the stats card
        and the stop-by notice. A stop-by's card pops in with its pin at {extras}."""
        card_popups = [ap for ap in on_route + extras if ap["data"].get("popup_image") and id(ap) not in returns]
        if self.renderer._is_loop_route and stop_popup is not None:
            card_popups = [ap for ap in card_popups if ap is not stop_popup]
        carded = {id(ap) for ap in card_popups}
        bare = [Place.from_popup(ap).pin for ap in on_route + extras if id(ap) not in carded]
        laid_out = self.renderer.layout._layout_ring_cards(card_popups, w, h, reserved_boxes=reserved,
                                           route_obstacles=route_obstacle_arr, others=bare, route_line=route_line)
        for ap in laid_out:
            laid = CardSpot.from_popup(ap)
            CardSpot.stamp(ap, stay_box=laid.beside_box, stay_scale=laid.card_scale)
        return laid_out, {ap["index"]: ap for ap in laid_out}

    def _course_extra_labels(
        self, extras: List[Dict], cards: Dict[int, Dict], laid_out: List[Dict], on_route: List[Dict],
        w: int, h: int,
    ) -> Tuple[Dict[int, Optional[np.ndarray]], Dict[int, Tuple[int, int]]]:
        """(sprites, positions) of the names beside the stop-by pins. A name goes beside the pin only where
        no card names it, on the first side clear of the cards, pins and earlier labels."""
        labels = {
            id(ap): None if ap["index"] in cards else self._course_label_sprite(ap.get("label") or "")
            for ap in extras
        }
        r = int(self.renderer.graphics.marker_radius)
        taken = [
            (bx, by, bx + cw, by + ch)
            for ap in laid_out
            for (bx, by), (cw, ch) in [(CardSpot.from_popup(ap).stay_box,
                                        self.renderer.graphics.cards.beside_card_footprint(CardSpot.from_popup(ap).stay_scale))]
        ] + [
            (px - r, py - r, px + r, py + r)
            for px, py in (Place.from_popup(ap).pin for ap in on_route + extras)
        ]
        label_at = {}
        gap = r + _LABEL_GAP_PX
        for ap in extras:
            sprite = labels[id(ap)]
            if sprite is None:
                continue
            sh, sw = sprite.shape[:2]
            pin_x, pin_y = Place.from_popup(ap).pin
            px, py = int(pin_x), int(pin_y)
            sides = [(px + gap, py - sh // 2), (px - gap - sw, py - sh // 2),
                     (px - sw // 2, py - gap - sh), (px - sw // 2, py + gap)]
            free = [
                (x, y) for x, y in sides
                if 0 <= x and x + sw <= w and 0 <= y and y + sh <= h
                and not any(x < b[2] and b[0] < x + sw and y < b[3] and b[1] < y + sh for b in taken)
            ]
            def overlap(c):
                return sum(max(0, min(c[0] + sw, b[2]) - max(c[0], b[0])) * max(0, min(c[1] + sh, b[3]) - max(c[1], b[1]))
                           for b in taken)
            x, y = free[0] if free else min(sides, key=overlap)
            label_at[id(ap)] = (x, y)
            taken.append((x, y, x + sw, y + sh))
        return labels, label_at

    def _course_plate_state(
        self, scene: _Scene, t: float, extras_at: Optional[float] = None, back_at: float = math.inf,
    ):
        """What is on the cards-and-pins layer at `t`; the layer is only rebuilt when this changes.
        A card fades in when the trace reaches its place and stays. With "Cards stay up" off it closes when the next
        one pops, and every card is back at its spot from `back_at` (the trace is done).
        From `extras_at` the walked stops' cards fade back to _BADGE_DIM."""
        pop = tuning.COURSE_CARD_POP_SECONDS
        stays = self.renderer.layout._cards_stay()
        times = sorted(PlaceTiming.from_popup(ap).course_at for ap in scene.laid_out)
        shown, anim = [], []
        for ap in scene.laid_out:
            at = since = PlaceTiming.from_popup(ap).course_at
            left = math.inf  # seconds before it closes
            if not stays and at < back_at:
                if t >= back_at:
                    since = back_at
                else:
                    closes = max(at + tuning.COURSE_CARD_MIN_SECONDS, next((n for n in times if n > at), back_at))
                    if closes < back_at:
                        left = closes - t
            if t < since or left <= 0:
                continue
            shown.append(ap["index"])
            u = min(t - since, left) / pop
            if u < 1:
                anim.append((ap["index"], round(u, 2)))
        spot = None  # (index, 0..1) of the card in its spotlight now
        waiting = set()  # cards whose turn has not come: not drawn at all while an earlier one is still big
        for index, start, end in self._spot_schedule(scene):
            if t < start and self.renderer.layout._cards_stay():  # (closing cards keep their own turn-taking)
                waiting.add(index)
            elif t < end and index in shown:
                x, ease = t - start, min(tuning.SPOTLIGHT_EASE_SECONDS, (end - start) / 4)
                # never 0: the card first appears already growing, not as its small self for a frame
                spot = (index, max(0.01, round(min(1.0, x / ease, (end - t) / ease), 2)))
        shown = tuple(i for i in shown if i not in waiting)
        anim = tuple(a for a in anim if a[0] not in waiting)
        bumps = tuple(
            (ap["index"], round((t - PlaceTiming.from_popup(ap).course_at) / pop, 2))
            for ap in scene.on_route if 0 <= t - PlaceTiming.from_popup(ap).course_at < pop
        )
        arrived = tuple(ap["index"] for ap in scene.on_route if t >= PlaceTiming.from_popup(ap).course_at)
        extra_on = tuple(
            (ap["index"], round(self.renderer.pins.pop_scale(ap, int(round(t * scene.fps)), scene.fps), 2))
            for ap in scene.extras if t >= PlaceTiming.from_popup(ap).course_at
        )
        dim = 1.0 if extras_at is None or t < extras_at else round(
            1.0 - (1.0 - _BADGE_DIM) * _smoothstep((t - extras_at) / _NOTICE_FADE_SECONDS), 2)
        return shown, anim, bumps, arrived, extra_on, dim, spot

    def _course_layer(self, scene: _Scene, state, base: np.ndarray, parts: str = "all") -> np.ndarray:
        """The cards and pins drawn over `base`; `parts` "lines" is only the leader lines, "rest" all but them."""
        shown, anim, bumps, arrived, extra_on, dim, spot = state
        alpha = dict(anim)
        walked = {ap["index"] for ap in scene.on_route}
        for ap in scene.on_route:
            ap["data"]["arrived"] = ap["index"] in arrived
        plate = base.copy()

        def strength(index: int) -> float:
            return _smoothstep(alpha.get(index, 1.0)) * (dim if index in walked else 1.0)

        huds = self.renderer.layout._recap_cards([scene.cards[i] for i in shown if strength(i) > 0])
        for hud in huds:  # the pin's number on its card: a card too small to carry its name still matches its pin
            label = self.renderer.pins.label_and_color(hud, scene.total_points)
            if str(label[0]) not in ("・", ""):
                CardStyle.stamp(hud, card_badge=(str(label[0]), tuple(label[1] or self.renderer.graphics.marker_color)[:3]))
        if parts != "rest":
            for hud in huds:
                if spot is not None and spot[1] > 0 and hud["index"] == spot[0]:
                    continue  # its small card is away (in the spotlight): its leader would point at nothing
                plate = self.renderer.graphics.cards.render_popup_box(plate, hud, alpha=strength(hud["index"]), line_only=True)
        if parts == "lines":
            return plate
        bump = dict(bumps)
        for ap in scene.on_route:
            if id(ap) in scene.returns:
                continue
            u = bump.get(ap["index"])
            scale = 1.0 + 0.3 * math.sin(math.pi * u) if u is not None else 1.0
            scene.draw_marker(plate, ap, scene.total_points, scale=scale)
        scales = dict(extra_on)
        for ap in scene.extras:
            if ap["index"] in scales:
                scene.draw_marker(plate, ap, scene.total_points, scale=scales[ap["index"]])
        for hud in huds:
            if spot is not None and spot[1] > 0 and hud["index"] == spot[0]:
                continue  # its big card stands in for it while it is up
            plate = self.renderer.graphics.cards.render_popup_box(plate, hud, alpha=strength(hud["index"]), skip_line=True)
        if spot is not None and spot[1] > 0:
            plate = self._draw_spotlight(scene, plate, huds, spot, min(1.0, spot[1] * 3.0) * (dim if spot[0] in walked else 1.0))
        for ap in scene.extras:  # above the cards, should no side be free
            if id(ap) in scene.label_at and scales.get(ap["index"], 0.0) >= 0.99:
                self.renderer.graphics.sprites.blit_sprite(plate, scene.labels[id(ap)], (0, 0), *scene.label_at[id(ap)])
        return plate

    @staticmethod
    def _spot_schedule(scene: _Scene) -> List[Tuple[int, float, float]]:
        """(index, from, to) of every spotlight, one at a time: a card's turn starts at its voice cue, or when the one
        before it has finished (its card stays hidden until then). Every card gets a turn; a crowd shortens the turns."""
        cache = _SPOT_SCHEDULES
        if id(scene) not in cache:
            free, out = -math.inf, []
            cards = sorted(scene.laid_out, key=lambda a: PlaceTiming.from_popup(a).course_at)
            for n, ap in enumerate(cards):
                start = max(PlaceTiming.from_popup(ap).course_at, free)
                room = PlaceTiming.from_popup(cards[n + 1]).course_at - start if n + 1 < len(cards) else math.inf
                free = start + min(tuning.SPOTLIGHT_SECONDS, max(tuning.SPOTLIGHT_MIN_SECONDS, room))
                out.append((ap["index"], start, free))
            late = [start - PlaceTiming.from_popup(ap).course_at for ap, (_, start, _) in zip(cards, out)]
            logger.info("Spotlights: %d, at most %.1f s behind their cue, the last done at %.1f s.",
                        len(out), max(late, default=0.0), free if out else 0.0)
            cache.clear()  # one scene is rendered at a time
            cache[id(scene)] = out
        return cache[id(scene)]

    def _spot_center(self, scene: _Scene, hud: Dict, w: int, h: int) -> Tuple[float, float]:
        """Where the spotlight card of `hud` comes to rest (found once per stop; the card slides there as it grows)."""
        cache = self.__dict__.setdefault("_spot_centers", {})
        key = (id(scene), hud["index"])
        if key not in cache:
            mask = getattr(self, "_course_route_mask", None)
            integral = None
            if mask is not None and mask.shape == (h, w):
                held = self.__dict__.get("_spot_integral")
                if held is None or held[0] is not mask:
                    held = (mask, spotlight.route_integral(mask))
                    self._spot_integral = held
                integral = held[1]
            r = self.renderer.graphics.marker_radius
            pins = [(px - r, py - 2.5 * r, px + r, py + r)
                    for px, py in (Place.from_popup(a).pin for a in scene.on_route + scene.extras)]
            others = []
            for i, c in scene.cards.items():
                spot = CardSpot.from_popup(c)
                if i != hud["index"] and known(spot.stay_box):
                    (bx, by), (cw, ch) = spot.stay_box, self.renderer.graphics.cards.beside_card_footprint(spot.stay_scale)
                    others.append((bx, by, bx + cw, by + ch))
            bx, by, tw, th = self.renderer.graphics.cards.popup_card_geometry(hud, w, h)
            cache[key] = spotlight.pick_center(
                (bx + tw / 2, by + th / 2), spotlight.big_size(self.renderer.graphics, hud, w, h), (w, h), pins, others,
                list(getattr(self, "_course_reserved", ())), integral)
        return cache[key]

    def _draw_spotlight(
        self, scene: _Scene, plate: np.ndarray, huds: List[Dict], spot: Tuple[int, float], alpha: float,
    ) -> np.ndarray:
        """The card of the stop being spoken of, `spot` = (index, 0..1) through its spotlight (see spotlight.py)."""
        hud = next((c for c in huds if c["index"] == spot[0]), None)
        if hud is None:
            return plate
        h, w = plate.shape[:2]
        grown = spotlight.grown_hud(
            self.renderer.graphics, hud, _smoothstep(spot[1]), self._spot_center(scene, hud, w, h), w, h)
        x, y, gw, gh = self.renderer.graphics.cards.popup_card_geometry(grown, w, h)
        self._spot_rect = (x, y, x + gw, y + gh)  # kept bright through a notice's dim
        return self.renderer.graphics.cards.render_popup_box(plate, grown, alpha=alpha, skip_line=True)

    def _course_overlay(self, scene: _Scene, state, route_bg: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Cards and pins as their own layer: drawn over black and over white,
        whose difference is each pixel's opacity. Blended over the traced
        route, so the trace shows through their soft shadows (pasting every
        changed pixel used to bring back the untraced line around each card)."""
        self._spot_rect = None
        self._course_shown = frozenset(state[0]) - ({state[6][0]} if state[6] else set())

        def layer(parts: str):
            on_black = self._course_layer(scene, state, np.zeros_like(route_bg), parts).astype(np.float32)
            on_white = self._course_layer(scene, state, np.full_like(route_bg, 255), parts).astype(np.float32)
            return on_black, np.clip(1.0 - (on_white - on_black).mean(axis=2, keepdims=True) / 255.0, 0.0, 1.0)

        # The leader lines go UNDER the route line (cut out where it runs) and under every pin and card.
        lines, a_lines = layer("lines")
        route = getattr(self, "_course_route_mask", None)
        if route is not None and route.shape == a_lines.shape[:2]:
            keep_line = (~route)[..., None]
            lines, a_lines = lines * keep_line, a_lines * keep_line
        cut = np.zeros(a_lines.shape[:2], dtype=np.uint8)  # no line shows through a photo (a dimmed one is see-through)
        gone = {ap["index"] for ap in scene.on_route} if state[5] <= 0 else set()
        for hud in self.renderer.layout._recap_cards([scene.cards[i] for i in state[0] if i not in gone]):
            # The card AS DRAWN: the layout's footprint leaves room for a two-line name, and cut the lines short.
            fill_card_shape(cut, *self.renderer.graphics.cards.popup_card_geometry(hud, a_lines.shape[1], a_lines.shape[0]))
        keep = (cut == 0)[..., None]
        lines, a_lines = lines * keep, a_lines * keep
        rest, a_rest = layer("rest")
        on_black, opacity = rest + lines * (1.0 - a_rest), a_rest + a_lines * (1.0 - a_rest)
        # 3 channels and the rounding folded in, for the per-frame cv2 blend (3.5x numpy's).
        return np.repeat(1.0 - opacity, 3, axis=2), on_black + 0.5

    def _course_ripples(self, scene: _Scene, timing: _Timing) -> List[Tuple[float, int, int, Tuple]]:
        """(time, x, y, color) of each ring: every stop-by and closed place as it comes up, the start as the trace
        gets back to it, and from the permit warning to the end, again and again, the places it is about."""
        starts = [ap for ap in scene.on_route if ap["index"] == 0]
        goal_at = max(timing.stats_at, timing.trace_end)
        rings = [(goal_at, ap) for ap in starts] + [(PlaceTiming.from_popup(ap).course_at, ap) for ap in scene.extras]
        # The goal keeps ringing while the map stands still, from when it is reached until the stop-bys come.
        t = goal_at + tuning.COURSE_GOAL_RIPPLE_STEP_SECONDS
        while timing.extras_at is not None and t + _RIPPLE_SECONDS <= timing.extras_at:
            rings += [(t, ap) for ap in starts]
            t += tuning.COURSE_GOAL_RIPPLE_STEP_SECONDS
        # A stop-by's pin rings for as long as its big card is up: bunched pins can be told apart.
        stopbys = {ap["index"]: ap for ap in timing.stopbys}
        for index, start, end in self._spot_schedule(scene):
            t = start + _RIPPLE_SECONDS  # its first ring is the one it came up with
            while index in stopbys and t + _RIPPLE_SECONDS <= end:
                rings.append((t, stopbys[index]))
                t += _RIPPLE_SECONDS
        if timing.permit_at is not None:
            permit = [ap for ap in timing.stopbys if ap["data"].get("permit_note")]
            t = max([timing.permit_at] + [PlaceTiming.from_popup(ap).course_at + _RIPPLE_SECONDS for ap in permit])
            while t + _RIPPLE_SECONDS <= timing.end_at:
                rings += [(t, ap) for ap in permit]
                t += tuning.COURSE_PERMIT_RIPPLE_STEP_SECONDS
        out = []
        for at, ap in rings:
            _, color, _ = self.renderer.pins.label_and_color(ap, scene.total_points)
            out.append((float(at), int(Place.from_popup(ap).pin[0]), int(Place.from_popup(ap).pin[1]),
                        tuple(color or self.renderer.graphics.marker_color)[:3]))
        return out

    def _course_permit(
        self, scene: _Scene, timing: _Timing, path: np.ndarray, reserved: List, w: int, h: int,
    ) -> Optional[PermitCallout]:
        """The permit warning for the stop-bys with a note, or None."""
        if timing.permit_at is None:
            return None

        places = [(_pin_of(ap), ap["data"]["permit_note"], _card_box(scene, self.renderer.graphics, ap))
                  for ap in timing.stopbys if ap["data"].get("permit_note")]
        r = self.renderer.graphics.marker_radius
        cards = [box for ap in timing.stopbys + timing.closed if (box := _card_box(scene, self.renderer.graphics, ap))]
        pins = [(x - r, y - 2.5 * r, x + r, y + r) for x, y in map(_pin_of, scene.on_route + scene.extras)]
        route = [(x - 6, y - 6, x + 6, y + 6) for x, y in path[::2]]  # the banner keeps off the line where it can
        return PermitCallout(
            self.renderer.graphics, places, list(reserved) + cards + pins, w, h, timing.permit_at, route)

    def _course_notice_callouts(
        self, scene: _Scene, timing: _Timing, panels: _Panels, path: np.ndarray, w: int, h: int,
    ) -> Optional[NoticeCallouts]:
        """The stop-by and closed-place callouts, or None when the video has neither. Their banners are added to the
        boxes the spotlight keeps off."""
        # A notice waits for the first of its own places to show its card (its big red x; the pin dot alone is easy to
        # miss): up any earlier, the closed one read as being about the stop-bys appearing just then.
        turns = {index: start for index, start, _ in self._spot_schedule(scene)}
        kinds = [(kind, max(at, min(turns.get(ap["index"], PlaceTiming.from_popup(ap).course_at) for ap in group)),
                  [(ap["index"], _pin_of(ap), _card_box(scene, self.renderer.graphics, ap)) for ap in group]) for kind, at, group in (
            ("stopby", timing.extras_at, timing.stopbys), ("closed", timing.closed_at, timing.closed))
            if at is not None and group]
        if not kinds:
            return None
        kinds.sort(key=lambda kind: kind[1])
        r = self.renderer.graphics.marker_radius
        # The walked stops' cards are gone by the time a notice comes; these cards and every pin stay.
        out = spotlight.badge_overhang(h)
        avoid = list(panels.reserved)
        avoid += [(box[0] - out, box[1] - out, box[2], box[3])
                  for _, _, places in kinds for _, _, box in places if box is not None]
        avoid += [(x - r, y - 2.5 * r, x + r, y + r) for x, y in map(_pin_of, scene.on_route + scene.extras)]
        route = [(x - 6, y - 6, x + 6, y + 6) for x, y in path[::2]]
        themed = panels.themed
        callouts = NoticeCallouts(
            self.renderer.graphics, kinds, avoid, route, w, h,
            **({} if themed is None else {"banners": themed.banners}))
        self._course_reserved += callouts.boxes
        return callouts

    def _draw_ripple(self, frame: np.ndarray, x: int, y: int, color: Tuple, u: float) -> None:
        """One ring growing out of a pin and fading, `u` 0..1 through it."""
        r = int(self.renderer.graphics.marker_radius * (0.6 + 2.4 * _smoothstep(u)))
        pad = r + 4
        x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(frame.shape[1], x + pad), min(frame.shape[0], y + pad)
        if x1 <= x0 or y1 <= y0:
            return
        patch = frame[y0:y1, x0:x1]
        ring = patch.copy()
        cv2.circle(ring, (x - x0, y - y0), r, color, 3, cv2.LINE_AA)
        cv2.addWeighted(ring, 1.0 - u, patch, u, 0, dst=patch)

    def _zoom_at(self, t: float) -> Optional[Tuple[float, float, float, float, float]]:
        """The dense zoom `t` falls in, its easing included, or None."""
        ease = tuning.COURSE_DENSE_EASE_SECONDS
        return next((z for z in getattr(self, "_course_zooms", ()) if z[0] - ease < t < z[1] + ease), None)

    def _zoom_card_place(
        self, card: Dict, scene: _Scene, t: float, view: Tuple[float, float, float], reserved, w: int, h: int,
    ) -> Tuple[int, int, float]:
        """(x, y, scale) of a card's spot while zoomed, at the zoom's closest view (kept for the whole zoom, so the card
        follows its pin without jumping). Every card in view during one zoom is placed together (_place_zoom_cards)."""
        zoom = self._zoom_at(t)
        hold = tuple(zoom[2:]) if zoom else view
        cache = self.__dict__.setdefault("_zoom_card_sides", {})
        key = (card["index"], hold)
        if key not in cache:
            end = zoom[1] + tuning.COURSE_DENSE_EASE_SECONDS if zoom else t
            group = [c for c in scene.cards.values()
                     if PlaceTiming.from_popup(c).course_at <= end and _pin_in_view(c, hold, w, h)]
            if not any(c is card for c in group):
                group.append(card)
            order = sorted(range(len(group)), key=lambda i: PlaceTiming.from_popup(group[i]).course_at)
            spots = self.renderer.zoom._place_zoom_cards(
                group, order, scene.on_route, hold, getattr(self, "_course_route_px", None), reserved, w, h)
            cache.update({(index, hold): spot for index, spot in spots.items()})
        return cache[key]

    def _course_zoomed_map(
        self, i: int, t: float, view: Tuple[float, float, float], gl_bg: np.ndarray, scene: _Scene, state,
        trace: _Trace, timing: _Timing, heading: _Heading, k: int, head, reserved=(),
    ) -> np.ndarray:
        """The map layer of a zoomed frame, drawn on the map at `view` instead of cropped from the base frame: the
        route, trace, pins and walker at their zoomed places but their own size, and the cards at their own size,
        fading from their spots to clear ones by their zoomed pins and back; a card whose pin is out of the zoomed
        view is gone meanwhile (zoom_card_alphas)."""
        s, x0, y0 = view
        h, w = gl_bg.shape[:2]

        def at(x: float, y: float) -> Tuple[int, int]:
            return int(round((x - x0) * s)), int(round((y - y0) * s))

        shown, anim, bumps, arrived, extra_on, dim, _ = state
        alpha, walked = dict(anim), {ap["index"] for ap in scene.on_route}
        zoom = self._zoom_at(t)
        at_spot, by_pin = zoom_card_alphas(_zoom_ease(t, zoom[0], zoom[1]) if zoom is not None else 0.0)
        cards = []  # (hud, alpha) per card to draw
        for index in shown:
            card = scene.cards[index]
            box, fade = CardSpot.from_popup(card).stay_box, at_spot
            if by_pin > 0:
                if not _pin_in_view(card, tuple(zoom[2:]), w, h):
                    continue
                box, fade = self._zoom_card_place(card, scene, t, view, reserved, w, h)[:2], by_pin
            hud = dict(self.renderer.layout.walk_card_hud(moved_to(card, view), 0, 0, None, None), beside_box=box)
            cards.append((hud, fade * _smoothstep(alpha.get(index, 1.0)) * (dim if index in walked else 1.0)))

        frame = gl_bg.copy()
        for hud, a in cards:  # the leader lines go under the route
            frame = self.renderer.graphics.cards.render_popup_box(frame, hud, alpha=a, line_only=True)
        path = (trace.path - np.array([x0, y0])) * s
        zoomed = trace._replace(path=path, pts=[(int(x), int(y)) for x, y in path])
        self.renderer.graphics.draw.draw_path(frame, zoomed.pts, trace.modes)
        head_at = np.array(at(*head), dtype=float)
        if t >= timing.route_at and k > 0:
            self._draw_trace_line(frame, zoomed, k, head_at)
        if timing.route_at <= t < timing.trace_end + _TRACE_TAIL_SECONDS:  # under the pins and cards drawn next
            self._draw_walker(frame, i, t, k, head_at, zoomed, timing, heading)

        bump = dict(bumps)
        for ap in scene.on_route:
            ap["data"]["arrived"] = ap["index"] in arrived
            if id(ap) not in scene.returns:
                u = bump.get(ap["index"])
                scene.draw_marker(frame, moved_to(ap, view), scene.total_points,
                                  scale=1.0 + 0.3 * math.sin(math.pi * u) if u is not None else 1.0)
        for index, scale in extra_on:
            ap = next(a for a in scene.extras if a["index"] == index)
            scene.draw_marker(frame, moved_to(ap, view), scene.total_points, scale=scale)
        for hud, a in cards:
            frame = self.renderer.graphics.cards.render_popup_box(frame, hud, alpha=a, skip_line=True)

        return frame

    def _course_play(
        self, video: VideoExporter, scene: _Scene, route_bg: np.ndarray, trace: _Trace, timing: _Timing,
        panels: _Panels, total_smooth_dist: float, base_map: np.ndarray,
    ) -> None:
        """Writes every frame of the overview; leaves the last one in `self.renderer.last_frame`."""
        fps = scene.fps
        total_frames = int(math.ceil(timing.end_at * fps))
        state, keep, layer = None, None, None
        frame = route_bg
        heading = _Heading(self.renderer._initial_heading(trace.path))
        ripples = self._course_ripples(scene, timing)
        gl_last = (None, None)  # (path, image) of the GL map view last read
        sub_frame = None if timing.sub_at is None else int(round(timing.sub_at * fps))

        i = -1
        while i + 1 < total_frames:
            i += 1
            if sub_frame is not None and i >= sub_frame:
                before, sub_frame = video.frames_written, None
                self.renderer.walk._render_sub_course_part(video, fps, base_map, frame)  # in place of that many course frames
                i += video.frames_written - before - 1
                continue
            t = i / fps
            new_state = self._course_plate_state(scene, t, timing.extras_at, timing.trace_end)
            if new_state != state:
                state = new_state
                keep, layer = self._course_overlay(scene, state, route_bg)
            view = zoom_view(t, getattr(self, "_course_zooms", ()), *route_bg.shape[1::-1])
            gl_path = getattr(self, "_course_gl", {}).get(_view_key(view)) if view else None
            if gl_path and gl_path != gl_last[0]:  # frames holding one view share its image
                gl_last = (gl_path, cv2.imread(gl_path))
            map_there = gl_last[1] if gl_path else None
            if view and map_there is None and self._zoom_at(t) is not None:
                map_there = _crop_zoom(base_map, *view)  # no GL map: the cards are redrawn on it, not cropped with it
            zoomed = (view, map_there, scene, state, panels.reserved) if map_there is not None else None
            frame = self._course_frame(
                i, t, route_bg, keep, layer, trace, timing, panels, heading, total_smooth_dist, view, zoomed)
            for at, x, y, color in ripples:
                if 0 <= t - at < _RIPPLE_SECONDS:
                    self._draw_ripple(frame, x, y, color, (t - at) / _RIPPLE_SECONDS)
            video.write(frame)
            if i % fps == 0:
                tracker.show_item(i // fps + 1, f"Rendering course overview {i // fps}/{int(timing.end_at)}s")
        self.renderer.last_frame = frame

    def _course_frame(
        self, i: int, t: float, route_bg: np.ndarray, keep: np.ndarray, layer: np.ndarray, trace: _Trace,
        timing: _Timing, panels: _Panels, heading: _Heading, total_smooth_dist: float,
        view: Optional[Tuple[float, float, float]] = None, zoomed=None,
    ) -> np.ndarray:
        """One frame: the map layer, then the panels. At a zoomed `view`, `zoomed` (view, GL map, scene, plate
        state) redraws the map layer on the real map there; without it the whole-map layer is cropped to `view`."""
        path = trace.path
        dist = distance_at(timing.anchors, t)
        k = int(np.searchsorted(trace.cum, dist))
        head = path[min(k, len(path) - 1)]
        if t >= timing.route_at and 0 < k < len(path):
            d0, d1 = trace.cum[k - 1], trace.cum[k]
            u = (dist - d0) / max(1e-6, d1 - d0)
            head = path[k - 1] + (path[k] - path[k - 1]) * u
        if zoomed is not None:
            gl_view, gl_bg, scene, state, reserved = zoomed
            frame = self._course_zoomed_map(
                i, t, gl_view, gl_bg, scene, state, trace, timing, heading, k, head, reserved)
        else:
            frame = route_bg.copy()
            if t >= timing.route_at and k > 0:
                self._draw_trace_line(frame, trace, k, head)
            # Under the cards-and-pins layer: the walker or ferry passes BEHIND a badge, not over it.
            if timing.route_at <= t < timing.trace_end + _TRACE_TAIL_SECONDS:
                self._draw_walker(frame, i, t, k, head, trace, timing, heading)
            blended = cv2.add(cv2.multiply(frame, keep, dtype=cv2.CV_32F), layer)
            frame = np.clip(blended, 0, 255, out=blended).astype(np.uint8)
            if view is not None:
                frame = _crop_zoom(frame, *view)
        warning = getattr(self, "_course_warning", None)
        callouts = getattr(self, "_course_callouts", None)
        if callouts is not None and view is None:
            # a permit warning takes over from whichever notice is up when it comes (not from a closed one after it)
            handover = warning is not None and (
                timing.closed_at is None or timing.closed_at <= warning.at or t < timing.closed_at)
            frame = callouts.draw(
                frame, t, getattr(self, "_course_shown", frozenset()), getattr(self, "_spot_rect", None),
                _smoothstep((t - warning.at) / tuning.PERMIT_FADE_SECONDS) if handover else 0.0,
                marker_color=self.renderer.pins.stopby_color)
        if warning is not None and view is None:  # its spots are the whole map's
            frame = warning.draw(frame, t)
        return self._composite_course_panels(frame, i, t, dist, k, trace, timing, panels, total_smooth_dist)

    def _draw_trace_line(self, frame: np.ndarray, trace: _Trace, k: int, head) -> None:
        """The traced part of the route, up to `head`."""
        line = np.array(trace.pts[:k] + [(int(head[0]), int(head[1]))], dtype=np.int32)
        if trace.border:
            cv2.polylines(frame, [line], False, self.renderer.graphics.line_border_color,
                          trace.thick + 2 * trace.border, cv2.LINE_AA)
        cv2.polylines(frame, [line], False, trace.color, trace.thick, cv2.LINE_AA)

    def _draw_walker(
        self, frame: np.ndarray, i: int, t: float, k: int, head, trace: _Trace, timing: _Timing,
        heading: _Heading,
    ) -> None:
        """The transport icon at the trace's head; it fades out after the trace is done."""
        modes = trace.modes
        mode = modes[min(max(0, k - 1), len(modes) - 1)]
        head = head if t < timing.trace_end else trace.path[-1]
        fade = 1.0 if t < timing.trace_end else max(0.0, 1.0 - (t - timing.trace_end) / _TRACE_TAIL_SECONDS)
        cx, cy = int(head[0]), int(head[1])
        heading.angle = self.renderer._smoothed_heading(heading.angle, cx, cy, heading.x, heading.y)
        heading.x, heading.y = cx, cy

        if fade >= 1.0:
            self.renderer.graphics.sprites.draw_transport_icon(frame, cx, cy, i, heading.angle, mode)
            return
        overlay = frame.copy()
        self.renderer.graphics.sprites.draw_transport_icon(overlay, cx, cy, i, heading.angle, mode)
        cv2.addWeighted(overlay, fade, frame, 1.0 - fade, 0, dst=frame)

    def _composite_course_panels(
        self, frame: np.ndarray, i: int, t: float, dist: float, k: int, trace: _Trace,
        timing: _Timing, panels: _Panels, total_smooth_dist: float,
    ) -> np.ndarray:
        """The top bar, progress rail, stats card and stop-by notices over the frame."""
        if panels.themed is not None:
            mode = trace.modes[min(max(0, k - 1), len(trace.modes) - 1)] if t >= timing.route_at else None
            return panels.themed.compose(frame, i, t, dist, mode, timing, _TIMINGS["stats_slide_seconds"])
        margin = panels.margin
        live = {}
        if panels.total_km is not None and panels.total_seconds is not None:
            left = max(0.0, 1.0 - dist / max(1e-6, float(trace.cum[-1])))  # of the route, still to be traced
            live = {"remaining_km": panels.total_km * left, "remaining_seconds": panels.total_seconds * left}
        frame = self.renderer.graphics.hud.render_overview_hud(
            frame, title=panels.title, total_km=panels.total_km, total_seconds=panels.total_seconds,
            top_margin=margin, side_margin=margin, **live)
        if panels.summary_card is not None and t >= timing.stats_at:
            u = _smoothstep((t - timing.stats_at) / _TIMINGS["stats_slide_seconds"])
            frame = self.renderer.graphics.summary.composite_card_on_frame(
                frame, panels.summary_card, alpha=u, margin=margin, corner="top_right",
                margin_y=panels.stats_y, slide_offset_y=-(1 - u) * 80)
        if getattr(self, "_course_callouts", None) is not None:
            return frame  # the notices are on the map
        if timing.extras_at is not None and timing.stopbys and t >= timing.extras_at:
            frame = self.renderer.graphics.hud.render_stopby_notice(
                frame, alpha=_smoothstep((t - timing.extras_at) / _NOTICE_FADE_SECONDS))
        if timing.closed and timing.closed_at is not None and t >= timing.closed_at:
            frame = self.renderer.graphics.hud.render_stopby_notice(
                frame, alpha=_smoothstep((t - timing.closed_at) / _NOTICE_FADE_SECONDS), kind="closed",
                x_offset=panels.closed_offset)
        return frame

    @staticmethod
    def _course_rail_left(t: float, timing: _Timing, panels: _Panels) -> Optional[int]:
        """Where the rail starts at `t`: the margin, until the stop-by / closed notices come up at the
        bottom left; then it shrinks, as each fades in, to the room right of the last one."""
        return rail_left(panels.margin, [
            (right, _smoothstep((t - at) / _NOTICE_FADE_SECONDS)) for at, right in panels.rail_notices if t >= at])

    def _course_ending(
        self, video: VideoExporter, w: int, h: int, fps: int, route_bg: np.ndarray, trace: _Trace,
        scene: _Scene, stop_popup: Dict, active_popups: List[Dict], bounding_box: Optional[Dict[str, float]],
    ) -> bool:
        """The walk overview's ending: the GL zoom to the start and its photo. True if it hard-cut out."""
        clean = route_bg.copy()
        whole = np.array(trace.pts, dtype=np.int32)
        if trace.border:
            cv2.polylines(clean, [whole], False, self.renderer.graphics.line_border_color,
                          trace.thick + 2 * trace.border, cv2.LINE_AA)
        cv2.polylines(clean, [whole], False, trace.color, trace.thick, cv2.LINE_AA)
        for ap in scene.on_route + scene.extras:
            if id(ap) not in scene.returns:
                scene.draw_marker(clean, ap, scene.total_points)  # the same markers the video just held on
        start_popup = next((ap for ap in active_popups if ap["index"] == 0), None)
        if self.renderer.last_frame is not None:  # the banners and cards fade away instead of vanishing at once
            video = _FadeFrom(video, self.renderer.last_frame, int(tuning.COURSE_END_UI_FADE_SECONDS * fps))
        return self.renderer.ending._render_ending_highlight(
            video, w, h, fps, stop_popup, start_popup,
            clean_map_frame=clean, bounding_box=bounding_box,
        )

    def _closed_obstacle_points(self, step: float = 8.0) -> np.ndarray:
        """Layout obstacles over each closed place's pin and its name (drawn right of the pin at the end)."""
        closed = getattr(self.renderer, "_closed_popups", None) or []
        points = [self.renderer.pins.obstacle_points(closed)] if closed else []
        r = int(self.renderer.graphics.marker_radius)
        for ap in closed:
            sprite = self._course_label_sprite(ap.get("label") or "")
            if sprite is None:
                continue
            x0, y0 = float(ap["x"]) + r + 6, float(ap["y"]) - sprite.shape[0] / 2
            xs = np.arange(x0, x0 + sprite.shape[1] + step, step)
            ys = np.arange(y0, y0 + sprite.shape[0] + step, step)
            points.append(np.array([(x, y) for x in xs for y in ys], dtype=float))
        return np.vstack(points) if points else np.empty((0, 2), dtype=float)

    def _course_label_sprite(self, text: str) -> Optional[np.ndarray]:
        """A stop-by's name beside its dot: white text with a dark outline (BGRA)."""
        text = drawable((text or "").strip())
        if not text:
            return None
        font = self.renderer.graphics._card_font(self.renderer.graphics.FONT_CANDIDATES_BOLD, 22)
        box = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textbbox((0, 0), text, font=font, stroke_width=3)
        img = Image.new("RGBA", (box[2] - box[0] + 4, box[3] - box[1] + 4), (0, 0, 0, 0))
        ImageDraw.Draw(img).text((2 - box[0], 2 - box[1]), text, font=font, fill=(40, 30, 25, 255),
                                 stroke_width=3, stroke_fill=(255, 255, 255, 255))
        return np.array(img)[:, :, [2, 1, 0, 3]]
    