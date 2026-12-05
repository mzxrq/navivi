"""When things happen in the course overview: the trace, the zooms and the reveals."""

import math
from typing import Callable, Dict, List, NamedTuple, Optional, Set, Tuple
import cv2
import numpy as np
from services import tuning
from services.vdoprocessing.route_inputs import same_place
from services.vdoprocessing.storyboard import of as storyboard_of
from .course_themed import ThemedPanels
from .cluster_zoom import (
    cluster_views, smoothstep as _smoothstep)
from services.vdoprocessing.overview_model import CardSpot, Place, PlaceTiming


_STORYBOARD = storyboard_of("course")  # this module renders the course storyboard


_TIMINGS = _STORYBOARD.timings


_MIN_ANCHOR_GAP_SECONDS = 0.4


_LAST_LEG_MAX_SECONDS = 4.0  # the walk to the last stop never takes longer than this


_TRACE_TAIL_SECONDS = 0.6  # the transport icon fades out over this once the trace is done


_EXTRAS_TAIL_SECONDS = 1.5  # the last kind's last pin is up at least this long before the end


_RIPPLE_SECONDS = 0.9  # the ring a pin sends out as it comes up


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
