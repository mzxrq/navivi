"""The course overview's rings, permit notice and zoomed map."""

import math
from typing import Dict, List, Optional, Tuple
import cv2
import numpy as np
from services import tuning
from .notice_callouts import NoticeCallouts
from .permit import PermitCallout
from .cluster_zoom import (
    moved_to, smoothstep as _smoothstep,
    pin_in_view as _pin_in_view)
from . import spotlight
from .layout_geometry import zoom_card_alphas
from services.vdoprocessing.overview_model import CardSpot, Place, PlaceTiming
from services.vdoprocessing.spatial_renderer.course_timing import (_Heading, _Panels, _RIPPLE_SECONDS, _Scene, _TRACE_TAIL_SECONDS, _Timing, _Trace, _card_box, _pin_of, _zoom_ease)


class CourseMarks:
    """The course overview's rings, permit notice and zoomed map."""

    def __init__(self, owner) -> None:
        self.owner = owner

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
        for index, start, end in self.owner._spot_schedule(scene):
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
            _, color, _ = self.owner.renderer.pins.label_and_color(ap, scene.total_points)
            out.append((float(at), int(Place.from_popup(ap).pin[0]), int(Place.from_popup(ap).pin[1]),
                        tuple(color or self.owner.renderer.graphics.marker_color)[:3]))
        return out

    def _course_permit(
        self, scene: _Scene, timing: _Timing, path: np.ndarray, reserved: List, w: int, h: int,
    ) -> Optional[PermitCallout]:
        """The permit warning for the stop-bys with a note, or None."""
        if timing.permit_at is None:
            return None

        places = [(_pin_of(ap), ap["data"]["permit_note"], _card_box(scene, self.owner.renderer.graphics, ap))
                  for ap in timing.stopbys if ap["data"].get("permit_note")]
        r = self.owner.renderer.graphics.marker_radius
        cards = [box for ap in timing.stopbys + timing.closed if (box := _card_box(scene, self.owner.renderer.graphics, ap))]
        pins = [(x - r, y - 2.5 * r, x + r, y + r) for x, y in map(_pin_of, scene.on_route + scene.extras)]
        route = [(x - 6, y - 6, x + 6, y + 6) for x, y in path[::2]]  # the banner keeps off the line where it can
        return PermitCallout(
            self.owner.renderer.graphics, places, list(reserved) + cards + pins, w, h, timing.permit_at, route)

    def _course_notice_callouts(
        self, scene: _Scene, timing: _Timing, panels: _Panels, path: np.ndarray, w: int, h: int,
    ) -> Optional[NoticeCallouts]:
        """The stop-by and closed-place callouts, or None when the video has neither. Their banners are added to the
        boxes the spotlight keeps off."""
        # A notice waits for the first of its own places to show its card (its big red x; the pin dot alone is easy to
        # miss): up any earlier, the closed one read as being about the stop-bys appearing just then.
        turns = {index: start for index, start, _ in self.owner._spot_schedule(scene)}
        kinds = [(kind, max(at, min(turns.get(ap["index"], PlaceTiming.from_popup(ap).course_at) for ap in group)),
                  [(ap["index"], _pin_of(ap), _card_box(scene, self.owner.renderer.graphics, ap)) for ap in group]) for kind, at, group in (
            ("stopby", timing.extras_at, timing.stopbys), ("closed", timing.closed_at, timing.closed))
            if at is not None and group]
        if not kinds:
            return None
        kinds.sort(key=lambda kind: kind[1])
        r = self.owner.renderer.graphics.marker_radius
        # The walked stops' cards are gone by the time a notice comes; these cards and every pin stay.
        out = spotlight.badge_overhang(h)
        avoid = list(panels.reserved)
        avoid += [(box[0] - out, box[1] - out, box[2], box[3])
                  for _, _, places in kinds for _, _, box in places if box is not None]
        avoid += [(x - r, y - 2.5 * r, x + r, y + r) for x, y in map(_pin_of, scene.on_route + scene.extras)]
        route = [(x - 6, y - 6, x + 6, y + 6) for x, y in path[::2]]
        themed = panels.themed
        callouts = NoticeCallouts(
            self.owner.renderer.graphics, kinds, avoid, route, w, h,
            **({} if themed is None else {"banners": themed.banners}))
        self.owner._course_reserved += callouts.boxes
        return callouts

    def _draw_ripple(self, frame: np.ndarray, x: int, y: int, color: Tuple, u: float) -> None:
        """One ring growing out of a pin and fading, `u` 0..1 through it."""
        r = int(self.owner.renderer.graphics.marker_radius * (0.6 + 2.4 * _smoothstep(u)))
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
        return next((z for z in getattr(self.owner, "_course_zooms", ()) if z[0] - ease < t < z[1] + ease), None)

    def _zoom_card_place(
        self, card: Dict, scene: _Scene, t: float, view: Tuple[float, float, float], reserved, w: int, h: int,
    ) -> Tuple[int, int, float]:
        """(x, y, scale) of a card's spot while zoomed, at the zoom's closest view (kept for the whole zoom, so the card
        follows its pin without jumping). Every card in view during one zoom is placed together (_place_zoom_cards)."""
        zoom = self._zoom_at(t)
        hold = tuple(zoom[2:]) if zoom else view
        cache = self.owner.__dict__.setdefault("_zoom_card_sides", {})
        key = (card["index"], hold)
        if key not in cache:
            end = zoom[1] + tuning.COURSE_DENSE_EASE_SECONDS if zoom else t
            group = [c for c in scene.cards.values()
                     if PlaceTiming.from_popup(c).course_at <= end and _pin_in_view(c, hold, w, h)]
            if not any(c is card for c in group):
                group.append(card)
            order = sorted(range(len(group)), key=lambda i: PlaceTiming.from_popup(group[i]).course_at)
            spots = self.owner.renderer.zoom._place_zoom_cards(
                group, order, scene.on_route, hold, getattr(self.owner, "_course_route_px", None), reserved, w, h)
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
            hud = dict(self.owner.renderer.layout.walk_card_hud(moved_to(card, view), 0, 0, None, None), beside_box=box)
            cards.append((hud, fade * _smoothstep(alpha.get(index, 1.0)) * (dim if index in walked else 1.0)))

        frame = gl_bg.copy()
        for hud, a in cards:  # the leader lines go under the route
            frame = self.owner.renderer.graphics.cards.render_popup_box(frame, hud, alpha=a, line_only=True)
        path = (trace.path - np.array([x0, y0])) * s
        zoomed = trace._replace(path=path, pts=[(int(x), int(y)) for x, y in path])
        self.owner.renderer.graphics.draw.draw_path(frame, zoomed.pts, trace.modes)
        head_at = np.array(at(*head), dtype=float)
        if t >= timing.route_at and k > 0:
            self.owner._draw_trace_line(frame, zoomed, k, head_at)
        if timing.route_at <= t < timing.trace_end + _TRACE_TAIL_SECONDS:  # under the pins and cards drawn next
            self.owner._draw_walker(frame, i, t, k, head_at, zoomed, timing, heading)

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
            frame = self.owner.renderer.graphics.cards.render_popup_box(frame, hud, alpha=a, skip_line=True)

        return frame
