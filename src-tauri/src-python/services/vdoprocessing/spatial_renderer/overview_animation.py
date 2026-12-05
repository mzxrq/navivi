"""The overview's frame-by-frame animation loop — split out of overview.py
(render_overview itself) so that file is left holding just the setup
(labels, path building, intro beat) and wrap-up (recap, summary, ending
highlight). The loop's per-frame steps are the `_walk_*` / `_arrive_*`
helpers below, passing their shared state through `_WalkState`."""

import math
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from services.mapfetcher.graphicengine.hud import rail_left
from services.vdoprocessing.vdoexporter import VideoExporter
from services.logger.progress import tracker
from services import tuning
from .cluster_zoom import (
    WalkCamera, crop_zoom, moved_to, pin_head_box, pin_in_view, view_key, zoomed_pin)
from .overview_pacing import mode_at_fraction
from .layout_geometry import CARD_STAYS_SECONDS, zoom_card_alphas
from services.vdoprocessing.overview_model import (
    CardSpot, CardState, PlaceTiming, known,
)
from services.vdoprocessing.spatial_renderer.walk_state import (_Beat, _NoticeWriter, _WalkClock, _WalkState, _retime_walk)
from functools import cached_property
from services.vdoprocessing.spatial_renderer.walk_stops import WalkStops

class WalkAnimation:
    """The overview's frame-by-frame walk (SpatialRenderer.walk_animation)."""

    def __init__(self, renderer) -> None:
        self.renderer = renderer  # holds the render's state; these are its methods

    @cached_property
    def stops(self) -> WalkStops:
        return WalkStops(self)

    def _build_freeze_frame(
        self,
        current_bg: np.ndarray,
        path_history: List,
        mode_history: List[str],
        last_leg_boundary: int,
        active_popups: List[Dict],
        total_points: int,
    ) -> np.ndarray:
        """Background + route line (respecting hide_route_on_popup) + pins
        for ONLY already-arrived waypoints — used for the arrival pause and
        popup when hide_upcoming_pins_on_popup is on, so a route with many
        stops doesn't bury the one that just triggered under a scatter of
        still-ahead pins."""
        base = current_bg.copy()
        if self.renderer.hide_route_on_popup:
            self.renderer.graphics.draw.draw_path(
                base,
                path_history[: last_leg_boundary + 1],
                mode_history[: last_leg_boundary + 1],
            )
        else:
            self.renderer.graphics.draw.draw_path(base, path_history, mode_history)
        for wp in active_popups:
            if wp["data"].get("arrived"):
                self.renderer.pins.draw(base, wp, total_points)
        return base

    def _apply_walk_zoom(self, frame: np.ndarray) -> np.ndarray:
        """`frame`, or while the walk's camera is on a cluster of stops the same moment drawn zoomed in."""
        camera, s = getattr(self.renderer, "_walk_zoom", None) or (None, None)
        if camera is None or s.last_beat is None:
            return frame
        now = camera.step(s.cum, s.last_beat.index)
        return frame if now is None else self._walk_zoomed_frame(s, camera, *now)

    def _walk_zoomed_frame(
        self, s: "_WalkState", camera: WalkCamera, zoom: Tuple, view: Tuple[float, float, float], ease: float,
    ) -> np.ndarray:
        """The walk redrawn on the map at `view`: route, pins and walker at their zoomed places but their own size, and
        the cards fading from their spots to clear ones by their zoomed pins (8.18, zoom_card_alphas); a card whose pin
        is out of the zoomed view is gone meanwhile. The Route map's arriving card does the same at its own size."""
        h, w = s.current_bg.shape[:2]
        path = camera.frames.get(view_key(view))
        if path and path != camera.image[0]:  # frames holding one view share its image
            camera.image = (path, cv2.imread(path))
        frame = camera.image[1].copy() if path else crop_zoom(s.current_bg, *view)
        at_spot, by_pin = zoom_card_alphas(ease)
        # The Route map's card counts the frames it is drawn to time its slide (slide_to_card): this is the same frame.
        drawn_before = dict(getattr(self.renderer.graphics.cards, "_slide_frames", {}))
        cards = []  # (hud, alpha) per card to draw
        for bp in s.frozen_cards + s.baked_popups:
            popup = bp["popup"]
            alpha = self.renderer.stage._popup_fade_alpha(bp)
            spot, state = CardSpot.from_popup(popup), CardState.from_popup(popup)
            if known(spot.stay_box) and not known(state.big) and not popup["data"].get("freeze_frame"):
                box, fade = spot.stay_box, at_spot
                if by_pin > 0:
                    if not pin_in_view(popup, zoom[2:], w, h):
                        continue
                    box, fade = self._walk_zoom_spot(s, camera, zoom, popup, w, h), by_pin
                hud = self.renderer.layout.walk_card_hud(moved_to(popup, view), w, h, None, None)
                CardSpot.stamp(hud, beside_box=box)
                alpha = alpha * fade
            else:
                hud = self.renderer.stage._composite_hud_popup(bp, s.baked_popups, w, h, s.route_obstacles)
                if hud is None:
                    continue
                hud = moved_to(hud, view)
                if known(state.big) and known(CardSpot.from_popup(hud).beside_box):  # left where it was, the pins would move under it
                    if by_pin > 0:
                        if not pin_in_view(popup, zoom[2:], w, h):
                            continue
                        CardSpot.stamp(hud, beside_box=self._walk_zoom_big_spot(s, camera, zoom, popup, w, h)
                                       or CardSpot.from_popup(hud).beside_box)
                    alpha *= by_pin if by_pin > 0 else at_spot
            cards.append((hud, alpha))

        for hud, alpha in cards:  # the leader lines go under the route
            frame = self.renderer.graphics.cards.render_popup_box(frame, hud, alpha=alpha, line_only=True)
        scale, x0, y0 = view
        history = ((np.asarray(s.path_history, dtype=float) - (x0, y0)) * scale).round().astype(int)
        self.renderer.graphics.draw.draw_path(frame, [(int(x), int(y)) for x, y in history], s.mode_history)
        for wp in s.active_popups:
            if wp["data"].get("arrived") or wp["index"] == 0 or known(CardState.from_popup(wp).standing):
                self.renderer.pins.draw(frame, moved_to(wp, view), s.n_points,
                               scale=self.renderer.pins.pop_scale(wp, getattr(self.renderer.stage, "_pop_now", 0), s.fps))
        for hud, alpha in cards:
            frame = self.renderer.graphics.cards.render_popup_box(frame, hud, alpha=alpha, skip_line=True)
        if drawn_before:
            self.renderer.graphics.cards._slide_frames.update(drawn_before)
        beat = s.last_beat
        cx, cy = int(round((beat.cx - x0) * scale)), int(round((beat.cy - y0) * scale))
        self.renderer.graphics.sprites.draw_transport_icon(frame, cx, cy, beat.index, s.smoothed_angle, mode=beat.mode)
        return frame

    def _walk_zoom_spot(
        self, s: "_WalkState", camera: WalkCamera, zoom: Tuple, popup: Dict, w: int, h: int,
    ) -> Tuple[int, int]:
        """Where `popup`'s card goes while zoomed on `zoom`, at its closest view. Every card up during that zoom whose
        pin is in view is placed together, so each keeps one spot for the whole zoom."""
        key = (zoom, popup["index"])
        if key not in camera.spots:
            hold = zoom[2:]

            def reached(ap: Dict) -> float:
                return float(s.cum[min(int(known(PlaceTiming.from_popup(ap).expected_frame) or 0), len(s.cum) - 1)])

            # The cards still show zoomed for a moment after the walker leaves: count what it reaches by then too.
            left = int(np.searchsorted(s.cum, zoom[1] + camera.within, side="right"))
            last = float(s.cum[min(left + camera.steps, len(s.cum) - 1)])
            shown = [ap for ap in s.active_popups
                     if (known(CardState.from_popup(ap).standing) or reached(ap) <= last)
                     and pin_in_view(ap, hold, w, h)]
            group = [ap for ap in shown if known(CardSpot.from_popup(ap).stay_box)]
            if not any(ap["index"] == popup["index"] for ap in group):
                group.append(popup)
            order = sorted(range(len(group)), key=lambda i: reached(group[i]))
            spots = self.renderer.zoom._place_zoom_cards(group, order, shown, hold, camera.route, camera.reserved, w, h)
            camera.spots.update({(zoom, index): spot for index, spot in spots.items()})
        return camera.spots[key][:2]

    def _walk_zoom_big_spot(
        self, s: "_WalkState", camera: WalkCamera, zoom: Tuple, popup: Dict, w: int, h: int,
    ) -> Optional[Tuple[int, int]]:
        """Where the Route map's arriving card goes while zoomed on `zoom`: clear of the zoomed pins, the route and
        the spots of the zoom's other cards. None when there is no room."""
        key = (zoom, "big", popup["index"])
        if key not in camera.spots:
            self._walk_zoom_spot(s, camera, zoom, popup, w, h)  # places the zoom's standing cards first
            hold = zoom[2:]
            taken = list(camera.reserved)
            for other, spot in camera.spots.items():
                if len(other) == 2 and other[0] == zoom and other[1] != popup["index"]:
                    cw, ch = self.renderer.graphics.cards.beside_card_footprint(spot[2])
                    taken.append((spot[0], spot[1], spot[0] + cw, spot[1] + ch))
            taken += [pin_head_box(self.renderer.graphics, *zoomed_pin(ap, hold))
                      for ap in s.active_popups if pin_in_view(ap, hold, w, h)]
            route = camera.route
            if route is not None:
                route = (route - np.array(hold[1:])) * hold[0]
            probe = moved_to(popup, hold)
            CardSpot.clear(probe, beside_box=True)
            cw, ch = self.renderer.graphics.cards.beside_card_footprint(CardSpot.from_popup(probe).card_scale)
            self.renderer.layout._layout_recap_popups([{"popup": probe, "frames_left": 1}], w, h, card_w=cw, card_h=ch,
                                      reserved_boxes=taken, route_obstacles=route)
            camera.spots[key] = known(CardSpot.from_popup(probe).beside_box)
        return camera.spots[key]

    def _apply_hud(self, frame: np.ndarray) -> np.ndarray:
        """Persistent overview top bar: the project's title, and what is left
        of the route over the whole route (once the walk has an actual
        position to measure from). Drawn through _NoticeWriter.write so every
        frame this loop writes gets it, regardless of which branch (walk,
        holds, batches) produced it — same reasoning as the stop-by notice
        it's drawn alongside."""
        themed = getattr(self.renderer, "_walk_themed", None)
        if themed is not None:
            frame = frame.copy()
            for card in themed.cards.values():
                card.paste(frame)
            return self._apply_rail(frame)
        total_km = getattr(self.renderer, "_hud_total_distance_km", None)
        total_s = getattr(self.renderer, "_hud_total_duration_seconds", None)
        frac = getattr(self.renderer, "_hud_progress_frac", None)
        live = {}
        if total_km is not None and total_s is not None and frac is not None:
            remaining = max(0.0, 1.0 - frac)
            live = {"remaining_km": total_km * remaining, "remaining_seconds": total_s * remaining}
        frame = self.renderer.graphics.hud.render_overview_hud(
            frame, title=getattr(self.renderer, "_hud_title", None), total_km=total_km, total_seconds=total_s, **live)
        return self._apply_rail(frame)

    def _start_stopby_notice(self, fps: int, seconds: float, kind: str = "stopby") -> None:
        """Shows the stop-by notice (or, kind "closed", the closed-place one) once per video, from the next frame."""
        shown = self.renderer.__dict__.setdefault("_notice_kinds_shown", set())
        if kind in shown:
            return
        shown.add(kind)
        if kind == "stopby":
            self.renderer._stopby_notice_shown = True
        fade = max(1, int(tuning.STOPBY_NOTICE_FADE_SECONDS * fps))
        min_total = math.ceil(tuning.STOPBY_NOTICE_MIN_READ_SECONDS * fps) + 2 * fade
        self.renderer.__dict__.setdefault("_stopby_notices", {})[kind] = {
            "i": 0,
            "total": max(min_total, int(seconds * fps)),
            "fade": fade,
        }

    def _active_notices(self, w: int, h: int):
        """(kind, notice, x offset, box) of the notices up now, side by side from the bottom left."""
        x = 0
        notices = getattr(self.renderer, "_stopby_notices", None) or {}
        for kind in ("stopby", "closed"):
            if kind in notices:
                box = self.renderer.graphics.hud.stopby_notice_box(w, h, kind, x)
                yield kind, notices[kind], x, box
                x += box[2] - box[0] + int(tuning.NOTICE_RAIL_GAP * h / 1080)

    def _stopby_notice_reserved(self, w: int, h: int) -> List[Tuple[int, int, int, int]]:
        return [box for _, _, _, box in self._active_notices(w, h)]

    def _apply_stopby_notice(self, frame: np.ndarray) -> np.ndarray:
        """Draws the notices up now and notes their right edges and opacity for the rail (`_notice_edges`)."""
        h, w = frame.shape[:2]
        self.renderer._notice_edges = []
        for kind, notice, x, box in list(self._active_notices(w, h)):
            i, total, fade = notice["i"], notice["total"], notice["fade"]
            alpha = max(0.0, min(1.0, (i + 1) / fade, (total - i) / fade))
            notice["i"] += 1
            if notice["i"] >= total:
                del self.renderer._stopby_notices[kind]
            frame = self.renderer.graphics.hud.render_stopby_notice(
                frame, alpha=alpha, marker_color=self.renderer.pins.stopby_color, kind=kind, x_offset=x)
            self.renderer._notice_edges.append((box[2], alpha))
        return frame

    def _apply_rail(self, frame: np.ndarray) -> np.ndarray:
        """The progress rail across the foot (the same as the course's), right of any notice."""
        marks = getattr(self.renderer, "_rail_marks", None)
        if not marks:
            return frame
        margin = int(frame.shape[0] * 0.03)
        self.renderer._rail_frame = getattr(self.renderer, "_rail_frame", 0) + 1  # the traveler icon's animation frame
        return self.renderer.graphics.hud.render_route_progress_rail(
            frame, getattr(self.renderer, "_hud_progress_frac", None) or 0.0, marks, margin=margin,
            mode=getattr(self.renderer, "_rail_mode", None), frame_count=self.renderer._rail_frame,
            left=rail_left(margin, getattr(self.renderer, "_notice_edges", ())))

    def _draw_carried(
        self, frame: np.ndarray, carried: List[Dict], w: int, h: int,
        route_obstacles: Optional[np.ndarray], total_points: int, fps: int,
    ) -> np.ndarray:
        """`frame` with the cards in `carried` drawn on it for one frame (each
        at its own place in its fade envelope, counting down); the ones done
        are dropped from `carried` in place."""
        if not carried:
            return frame
        frame, survivors = self.renderer.stage._composite_baked_popups(
            frame, carried, w, h, route_obstacles, total_points=total_points, fps=fps,
        )
        carried[:] = survivors
        return frame

    def _animate_overview_frames(
        self,
        video: VideoExporter,
        current_bg: np.ndarray,
        cap,
        is_video: bool,
        w: int,
        h: int,
        fps: int,
        smooth_path: np.ndarray,
        mode_breakpoints: List[Tuple[float, str]],
        cum_smooth_dist: Optional[np.ndarray],
        total_smooth_dist: float,
        active_popups: List[Dict],
        stop_popup: Optional[Dict],
        points: List,
        route_avoid_points: List,
        route_obstacle_arr: np.ndarray,
        standing_cards: Sequence[Dict] = (),
        camera: Optional[WalkCamera] = None,
    ) -> Optional[np.ndarray]:
        """Drives the traveler along `smooth_path`, triggering pins/popups
        (`standing_cards`: the intro's cards, up from the first frame) as it goes, and writes every frame to `video`. Mutates `self.renderer.last_frame`
        and each popup dict's own "triggered" state in place (active_popups
        is a list of dicts shared with the caller) rather than returning
        them. Returns pre_popup_frame — the last frame's plain map+pins
        plate (no popup cards baked in), captured right before the final
        frame if there's a stop_popup to arrive at, used afterward by the
        recap and the ending highlight's own lead-in zoom. None if there's
        no stop_popup."""
        # Waypoints placed close together can otherwise trigger back-to-back and pop the
        # current card out almost as soon as it appeared: this floor guarantees at least this
        # many frames between triggers, set far enough in the past not to block the first.
        min_trigger_gap_frames = int(fps * tuning.OVERVIEW_POPUP_MIN_TRIGGER_GAP_SECONDS)
        # [NOTE] [Animation] Real waypoints must pop up STRICTLY in route order: expected_frame +
        # proximity alone let a later pin satisfy both while the traveler is only passing near it
        # on a looping route. `sequential_popups` + `seq_ptr` gate each one on every waypoint
        # ahead of it having arrived. A HOSTED stop-by is excluded outright: _play_stopby_batch
        # triggers it, and leaving it here let seq_ptr stick on it forever, blocking every later
        # waypoint. Only a hostless loose stop-by still reaches the loop (pop-on-proximity).
        sequential_popups = [
            ap for ap in active_popups
            if ap["index"] != 0
            and (not stop_popup or ap["index"] != stop_popup["index"])
            and known(CardState.from_popup(ap).stopby_host) is None
            and not self.renderer.layout._is_loose_stopby(ap)
        ]
        s = _WalkState(
            video=_NoticeWriter(video, self), current_bg=current_bg, cap=cap, is_video=is_video,
            w=w, h=h, fps=fps, n_points=len(points), smooth_path=smooth_path, cum=cum_smooth_dist,
            total_dist=total_smooth_dist, mode_breakpoints=mode_breakpoints,
            active_popups=active_popups, stop_popup=stop_popup, route_obstacles=route_obstacle_arr,
            sequential_popups=sequential_popups, smoothed_angle=self.renderer._initial_heading(smooth_path),
            # excludes the start pin (index 0), which never arrives
            total_stops=max(1, len(active_popups) - 1),
            min_trigger_gap_frames=min_trigger_gap_frames,
            last_trigger_frame=-min_trigger_gap_frames,
        )
        for popup in standing_cards:
            CardState.stamp(popup, standing=True, hud_corner=None)
            CardSpot.stamp(popup, beside_box=CardSpot.from_popup(popup).stay_box)
            CardState.stamp(popup, spot_from=s.video.frames_written)  # the intro's cards take their turn now
            card = self.renderer.stage._make_baked_popup(popup, CARD_STAYS_SECONDS, fps)
            card["frames_left"] -= card["fade_frames"]  # already faded in, over the intro
            s.baked_popups.append(card)
        tracker.begin_substeps(s.total_stops)
        self.renderer.layout._spot_ctx = (s.video, fps, w, h)  # what the cards' spotlight reads (walk_card_hud)
        self.renderer.layout._spot_free = 0  # the frame the spotlight now up ends at
        self.renderer._walk_zoom = (camera, s) if camera else None
        self.stops._play_start_batch(s)

        clock = _WalkClock(smooth_path, cum_smooth_dist)
        last_index = -1
        for current_frame, path_point in clock.frames():
            if current_frame != last_index:
                if clock.catch_up_due:
                    clock.catch_up_due = False
                    _retime_walk(clock, current_frame, active_popups, s.video.frames_written, fps)
                    path_point = clock.path[current_frame]
                s.smooth_path, s.cum = clock.path, clock.cum
                last_index = current_frame
            self._walk_one_frame(s, clock, current_frame, path_point)

        if camera:
            camera.released = True  # the walk is over: ease back out over the final hold
        self.stops._hold_final_cards(s)
        while camera and camera.k:
            s.video.write(self.renderer.last_frame)
        self.renderer._walk_zoom = None
        self.renderer.layout._spot_ctx = None
        return s.pre_popup_frame

    def _walk_one_frame(
        self, s: _WalkState, clock: _WalkClock, current_frame: int, path_point,
    ) -> None:
        """One frame of the walk: move the dot, queue/trigger arrivals, draw
        pins and flowing cards, and write the frame (or, on an arrival, the
        whole hold it starts)."""
        if s.is_video:
            self._read_video_frame(s)
        frame = s.current_bg.copy()

        s.path_history.append((int(path_point[0]), int(path_point[1])))
        mode = self._track_mode(s, current_frame)
        if not s.is_video:
            self.renderer.graphics.draw.draw_path(frame, s.path_history, s.mode_history)

        # [NOTE] [Animation] Detected BEFORE the pin/popup drawing so a waypoint's pin and card
        # appear on the very frame it's reached; detecting after left them invisible until the
        # next frame drew fresh.
        cx, cy = s.path_history[-1]
        px, py = s.path_history[-2] if len(s.path_history) > 1 else s.path_history[-1]
        beat = _Beat(current_frame, cx, cy, px, py, mode)
        s.last_beat = beat
        at_end = current_frame == len(s.smooth_path) - 1

        # [NOTE] [Animation] stop_popup (the "E" pin) is excluded from the proximity loop (the
        # recap/ending highlight handle its arrival), but the pin drawing keys off "arrived", so
        # flag it here or its pin never shows on the main map.
        if s.stop_popup and not s.stop_popup["data"]["triggered"] and at_end:
            s.stop_popup["data"]["triggered"] = True
            s.stop_popup["data"]["arrived"] = True

        for popup in s.active_popups:
            self.stops._queue_if_reached(s, popup, beat)
        triggered_popup = self.stops._pop_trigger(s, clock, current_frame)

        # Pins reached in the last tuning.PIN_POP_SECONDS are still popping in.
        self.renderer.stage._pop_now = s.video.frames_written
        frame_no_route = self._frame_without_current_leg(s)
        if not s.is_video:
            self._draw_walk_pins(s, frame, at_end)

        # [NOTE] [Animation] Only the last iteration's pre-popup frame is read (by the recap), so
        # skip the full-resolution copy on every other frame.
        if s.stop_popup and at_end:
            s.pre_popup_frame = frame.copy()
        # The clean plate BEFORE any flowing card goes on: a freeze/batch holds it for seconds,
        # and a stale still-fading card baked into it would show next to the new stop's card.
        s.frame_before_popups = frame
        self._trim_cards_for_return(s, triggered_popup)
        frame, s.baked_popups = self.renderer.stage._composite_baked_popups(
            frame, s.baked_popups, s.w, s.h, s.route_obstacles,
            active_popups=s.active_popups, total_points=s.n_points, fps=s.fps,
        )
        if frame_no_route is None:
            frame_no_route = frame

        if triggered_popup:
            self.stops._walk_arrive(s, clock, beat, triggered_popup, frame_no_route)
        else:
            if not s.is_video:
                self._walk_turn(s, beat)
                self._walk_draw_icon(s, frame, beat)
            self.renderer.last_frame = frame
            s.video.write(frame)
        s.prev_cx, s.prev_cy = cx, cy

    def _read_video_frame(self, s: _WalkState) -> None:
        ret, vid_frame = s.cap.read()
        if not ret:
            return
        if vid_frame.shape[0] != s.h or vid_frame.shape[1] != s.w:
            vid_frame = cv2.resize(vid_frame, (s.w, s.h))
        s.current_bg = vid_frame

    def _track_mode(self, s: _WalkState, current_frame: int) -> str:
        """The travel mode at this frame; records it (with the leg color, when
        the route has per-leg colors) and the HUD's progress fraction."""
        leg_color = None
        if s.cum is not None:
            frac = s.cum[current_frame] / s.total_dist
            mode = mode_at_fraction(s.mode_breakpoints, frac)
            color_breakpoints = getattr(self.renderer, "_color_breakpoints", None)
            if color_breakpoints:
                leg_color = mode_at_fraction(color_breakpoints, frac)
            self.renderer._hud_progress_frac = frac
        else:
            mode = "walking"
        self.renderer._rail_mode = mode
        s.mode_history.append((mode, leg_color) if leg_color else mode)
        return mode

    def _walk_turn(self, s: _WalkState, beat: _Beat) -> None:
        s.smoothed_angle = self.renderer._smoothed_heading(
            s.smoothed_angle, beat.cx, beat.cy, s.prev_cx, s.prev_cy
        )

    def _walk_draw_icon(self, s: _WalkState, frame: np.ndarray, beat: _Beat) -> None:
        self.renderer.graphics.sprites.draw_transport_icon(
            frame, beat.cx, beat.cy, beat.index, s.smoothed_angle, mode=beat.mode
        )

    def _frame_without_current_leg(self, s: _WalkState) -> Optional[np.ndarray]:
        """[NOTE] [Animation] "Point to point" snapshot for hide_route_on_popup: every earlier
        leg stays drawn, only the CURRENT one (since the last waypoint) is left off, so
        arriving doesn't erase the route travelled so far. Built separately from the walk
        frame because pins must render on top of the route line there."""
        if s.is_video or not self.renderer.hide_route_on_popup:
            return None
        frame_no_route = s.current_bg.copy()
        self.renderer.graphics.draw.draw_path(
            frame_no_route,
            s.path_history[: s.last_leg_boundary + 1],
            s.mode_history[: s.last_leg_boundary + 1],
        )
        self._draw_arrived_pins(s, frame_no_route)
        return frame_no_route

    def _draw_arrived_pins(self, s: _WalkState, frame: np.ndarray) -> None:
        """Every waypoint is shown once up front on the intro frame, but from
        here on a pin only reappears once the traveler reaches it."""
        for wp in s.active_popups:
            if wp["data"].get("arrived") or wp["index"] == 0 or known(CardState.from_popup(wp).standing):
                self.renderer.pins.draw(frame, wp, s.n_points, scale=self.renderer.pins.pop_scale(wp, self.renderer.stage._pop_now, s.fps))

    def _draw_walk_pins(self, s: _WalkState, frame: np.ndarray, at_end: bool) -> None:
        # The recap draws a plain dot per stop, so it gets the plate from BEFORE the
        # teardrop pins go on (dots over pins would leave each teardrop sticking out).
        if s.stop_popup and at_end:
            # The map faded back with the route redrawn on it (see plain_recap_plate).
            self.renderer._recap_plate = self.renderer.stage.plain_recap_plate(
                s.current_bg, s.path_history, s.mode_history
            )
        self._draw_arrived_pins(s, frame)

    def _trim_cards_for_return(self, s: _WalkState, triggered_popup: Optional[Dict]) -> None:
        """Once every real waypoint has been QUEUED, only the final destination is
        ahead (the "Return" stretch: just line, pins and banner), so every card but
        the last stop's is cleared, with no fade. `triggered_popup is None` lets
        the frame the last waypoint itself triggers play out normally."""
        if triggered_popup is None and s.seq_ptr >= len(s.sequential_popups) and not self.renderer.layout._cards_stay():
            last_stop = s.sequential_popups[-1] if s.sequential_popups else None
            s.baked_popups = [b for b in s.baked_popups if b["popup"] is last_stop]
