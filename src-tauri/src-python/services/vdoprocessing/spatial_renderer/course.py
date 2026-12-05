"""The "course" overview (settings.overview_style "course"): the whole route is
shown at once, then traced from the start while each stop's photo card pops in
beside it and stays, a stats card slides in with the totals, and the stop-bys
appear last. Timed by the course script's cues: {start} (the trace starts),
{n} (stop n reached; with {go} cues, only {go} stops are timed, at their {go}),
{end} (trace done, stats card) and {extras} (stop-bys).
"""

import math
import tempfile
from typing import Dict, List, Optional, Sequence, Set, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from services import tuning
from services.mapfetcher.graphicengine.hud import rail_left
from services.mapfetcher.graphicengine.glyphs import drawable
from services.mapfetcher.graphicengine.popup_box import fill_card_shape
from services.logger.progress import tracker
from services.vdoprocessing.overview_settings import OverviewSettings
from services.vdoprocessing.vdoexporter import VideoExporter

from .course_themed import themed_panels
from .base import logger
from .card_spots import densify
from .overview_pacing import mode_at_fraction
from .cluster_zoom import (
    pin_width, smoothstep as _smoothstep,
    crop_zoom as _crop_zoom, view_key as _view_key)
from . import spotlight
from services.vdoprocessing.overview_model import CardSpot, CardStyle, Place, PlaceTiming, known
from services.vdoprocessing.spatial_renderer.course_timing import (_FadeFrom, _Heading, _Panels, _RIPPLE_SECONDS, _STORYBOARD, _Scene, _TIMINGS, _TRACE_TAIL_SECONDS, _Timing, _Trace, _course_timing, _return_stops, _set_reveal_times, _split_popups, dense_zooms, distance_at, release_zooms_before_exit, zoom_view)
from functools import cached_property
from services.vdoprocessing.spatial_renderer.course_marks import CourseMarks

_NOTICE_FADE_SECONDS = 0.5
_LABEL_GAP_PX = 6  # between a stop-by's pin and the name beside it
_BADGE_DIM = 0.0  # the walked stops' badges go once the stop-bys come up: half-seen, they muddied the new ones


_SPOT_SCHEDULES: Dict[int, List[Tuple[int, float, float]]] = {}


def _drawn_path(smooth_path) -> Tuple[np.ndarray, np.ndarray, float]:
    """(path, cumulative length per point, total length) of the drawn route."""
    path = np.asarray(smooth_path, dtype=float)
    seg = np.hypot(np.diff(path[:, 0]), np.diff(path[:, 1]))
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    return path, cum, float(cum[-1]) or 1.0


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

    @cached_property
    def marks(self) -> CourseMarks:
        return CourseMarks(self)

    @property
    def settings(self) -> OverviewSettings:
        return OverviewSettings(self.renderer.config)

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
        cues = self.settings.cue_seconds
        audio_seconds = self.settings.audio_seconds
        total_points = len(points)

        path, cum, total = _drawn_path(smooth_path)
        on_route, extras, stop_popup = _split_popups(active_popups, total_points, path, cum, total)
        modes = self._course_modes(points, on_route, total, cum, mode_breakpoints)
        numbered = [ap for ap in on_route if ap["index"] != 0 and ap is not stop_popup]
        returns = _return_stops(numbered, on_route, stop_popup, self.renderer._is_loop_route)
        timing = _course_timing(
            cues, audio_seconds, numbered, extras, total,
            self.settings.recap_hold_seconds,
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
        self._course_warning = self.marks._course_permit(scene, timing, dense, panels.reserved, w, h)
        self._course_callouts = (
            self.marks._course_notice_callouts(scene, timing, panels, dense, w, h) if notices_wanted else None)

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
        if stop_popup is not None and self.settings.ending_highlight:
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
            self.settings.course_trace_color,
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
        summary = self.settings.course_summary or summary  # the numbers the script speaks
        leg_stops = self._course_leg_stops(on_route, total_points)
        margin = int(h * 0.03)
        hud = self.settings.hud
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
            themed = tuning.overview_theme(self.settings.theme).get("card_style")
            draw = self.renderer.graphics.summary.render_summary_card if themed else self.renderer.graphics.summary.columns.create_summary_card_circles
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
        laid_out = self.renderer.layout.ring._layout_ring_cards(card_popups, w, h, reserved_boxes=reserved,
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
        ripples = self.marks._course_ripples(scene, timing)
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
            if view and map_there is None and self.marks._zoom_at(t) is not None:
                map_there = _crop_zoom(base_map, *view)  # no GL map: the cards are redrawn on it, not cropped with it
            zoomed = (view, map_there, scene, state, panels.reserved) if map_there is not None else None
            frame = self._course_frame(
                i, t, route_bg, keep, layer, trace, timing, panels, heading, total_smooth_dist, view, zoomed)
            for at, x, y, color in ripples:
                if 0 <= t - at < _RIPPLE_SECONDS:
                    self.marks._draw_ripple(frame, x, y, color, (t - at) / _RIPPLE_SECONDS)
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
            frame = self.marks._course_zoomed_map(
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
    
