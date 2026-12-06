"""The overview map render entry point: sets up the route (labels, speed-
weighted path, intro beat), delegates the frame-by-frame animation to
_OverviewAnimationMixin, then closes out with the recap/summary/ending
highlight. The mode-breakpoint/path-pacing helpers live in
overview_pacing.py and the animation loop itself in overview_animation.py —
both split out of this file to keep it to the setup/wrap-up orchestration."""

import functools
import json
import tempfile
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

import cv2
import numpy as np

from services import tuning
from services.vdoprocessing.overview_settings import OverviewSettings
from services.vdoprocessing.storyboard import for_config as storyboard_for
from services.vdoprocessing.vdoexporter import VideoExporter

from . import spotlight
from .base import logger
from .course_themed import themed_panels
from .card_spots import densify
from .cluster_zoom import WalkCamera, cluster_views, pin_width
from services.vdoprocessing.overview_model import (
    ABSENT, CardSpot, CardState, CardStyle, LeaderStyle, Place, PlaceTiming, known,
)
from .walk_state import _HudWriter
from .overview_pacing import build_mode_breakpoints, build_overview_path, mode_at_fraction
from .overview_timing import (
    AUDIO_MATCH_TOLERANCE_SECONDS,
    ending_seconds,
    fit_ending,
)
from services.vdoprocessing.spatial_renderer.overview_checkpoint import (_checkpoint_reusable, _fingerprint_hash, _overview_fingerprint_parts)
from services.vdoprocessing.spatial_renderer.overview_plan import (_MIN_OVERVIEW_FRAMES, _OverviewJob, _Walk, _apply_job_overrides, _build_active_popups, _cap_legs, _clean_labels, _cue_walk_timing, _initial_walk, _match_expected_frames, _number_popups, _overview_endpoint_labels, _reproject_popups, _retime_to_cues, _route_latlon_samples, _set_cue_frames, _set_cue_waits, _set_leg_display_seconds, _standing_cards)
from functools import cached_property
from services.vdoprocessing.spatial_renderer.overview_intro import OverviewIntro


def _save_overview_fingerprint(inputs_path: Path, fingerprint: str, fingerprint_parts: Dict[str, str]) -> None:
    try:
        inputs_path.write_text(
            json.dumps({"fingerprint": fingerprint, "parts": fingerprint_parts}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError as e:
        logger.warning("Could not write overview fingerprint: %s", e)


_ROUTE_OBSTACLE_MAX_POINTS = 400  # cap on the decimated obstacle array's size
_SUMMARY_CARD_MARGIN_PX = 20  # gap between the summary card and the frame's bottom-right corner
_HUD_TOP, _HUD_SIDE = 20, 32  # where render_overview_hud puts the top bar's panels
class _Ending(NamedTuple):
    outro_hold_sec: float
    end_pause_sec: float
    audio_seconds: float
    zoom_follows: bool


def _route_obstacle_array(route_avoid_points: List) -> np.ndarray:
    """The route footprint as a decimated array, so _layout_beside_popups can cheaply keep a card off the route."""
    arr = np.asarray(route_avoid_points, dtype=float)
    if len(arr) > _ROUTE_OBSTACLE_MAX_POINTS:
        step = max(1, len(arr) // _ROUTE_OBSTACLE_MAX_POINTS)
        arr = arr[::step]
    return arr


class WalkOverview:
    """The overview from setup to its last frame, walk and map styles (SpatialRenderer.walk)."""

    def __init__(self, renderer) -> None:
        self.renderer = renderer  # holds the render's state; these are its methods

    @cached_property
    def intro(self) -> OverviewIntro:
        return OverviewIntro(self)

    @property
    def settings(self) -> OverviewSettings:
        return OverviewSettings(self.renderer.config)

    def _sub_course_frames(self, fps: int) -> int:
        """How many frames _render_sub_course_part writes: 0 with no sub course."""
        if len(self.settings.sub_course_points) < 2:
            return 0
        walk = max(2, int(storyboard_for(self.renderer.config).timings["sub_course_seconds"] * fps))
        return walk + max(1, int(tuning.POPUP_FADE_SECONDS * fps))

    def _render_sub_course_part(self, video, fps: int, clean_bg: np.ndarray, route_frame: np.ndarray) -> None:
        """After the main course's summary: the main route stays, faded, the marker sets off again from the branch
        stop along the sub course (config "sub_course_overview", render_step._sub_overview_frame), then its own
        summary card (main start -> sub course end)."""
        sub = self.settings.sub_course
        if not sub or len(sub.get("points") or []) < 2:
            return
        h, w = route_frame.shape[:2]
        fade = tuning.SUB_COURSE_MAIN_FADE
        base = cv2.addWeighted(route_frame, 1 - fade, cv2.resize(clean_bg, (w, h)), fade, 0)
        color = tuning.SUB_COURSE_LINE_BGR
        pts = np.asarray(sub["points"], dtype=float)
        step = np.r_[0.0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
        frames = max(2, int(storyboard_for(self.renderer.config).timings["sub_course_seconds"] * fps))
        at = np.linspace(0.0, step[-1], frames)
        path = [(int(x), int(y)) for x, y in zip(np.interp(at, step, pts[:, 0]), np.interp(at, step, pts[:, 1]))]
        # Each stop's pin appears when the marker reaches it; anchors (main stops) are already on the map.
        stops = [s for s in sub.get("stops") or [] if not s.get("anchor")]
        reach = [int(np.argmin([(px - s["x"]) ** 2 + (py - s["y"]) ** 2 for px, py in path])) for s in stops]
        title = sub.get("name") or ""
        heading, prev = 0.0, None
        for i, (cx, cy) in enumerate(path):
            frame = base.copy()
            self.renderer.graphics.draw.draw_path(frame, path[: i + 1], [(sub.get("mode") or "walking", color)] * (i + 1))
            for n, (s, r) in enumerate(zip(stops, reach), start=1):
                if r <= i:
                    self.renderer.graphics.draw.draw_marker(frame, s["x"], s["y"], number=f"B{n}", color=color)
            heading = self.renderer._smoothed_heading(heading, cx, cy, *(prev or (None, None)))
            self.renderer.graphics.sprites.draw_transport_icon(frame, cx, cy, i, heading, mode=sub.get("mode") or "walking")
            if title:
                frame = self.renderer.graphics.hud.render_top_banner(frame, title)
            video.write(frame)
            prev = (cx, cy)
        end = frame
        summary = sub.get("summary") or {}
        card = self.renderer.graphics.summary.render_summary_card(
            distance_km=summary.get("total_distance_km", 0.0),
            duration_seconds=summary.get("total_duration_seconds", 0.0),
            mode_breakdown=summary.get("mode_breakdown"),
            mode_duration=summary.get("mode_duration"),
        )
        final = self.renderer.graphics.summary.composite_card_on_frame(end, card, alpha=1.0)
        fade_frames = max(1, int(tuning.POPUP_FADE_SECONDS * fps))
        for i in range(fade_frames):
            video.write(cv2.addWeighted(final, (i + 1) / fade_frames, end, 1 - (i + 1) / fade_frames, 0))
        for _ in range(int(tuning.SUB_COURSE_SUMMARY_HOLD_SECONDS * fps)):
            video.write(final)
        self.renderer.last_frame = final

    def _ov_load_background(self, bg_path: str) -> Tuple[np.ndarray, int, int]:
        """The background image, with an even width and height (the encoder needs both)."""
        current_bg = self.renderer.graphics.read_image_safe(str(bg_path))
        if current_bg is None:
            raise FileNotFoundError(f"Cannot read background image: {bg_path}")
        h, w = current_bg.shape[:2]
        if h % 2 != 0 or w % 2 != 0:
            h, w = h - (h % 2), w - (w % 2)
            current_bg = cv2.resize(current_bg, (w, h))
        return current_bg, w, h

    def _ov_reset_hud(self, summary: Optional[Dict]) -> None:
        """The persistent top bar (title; what is left over the whole route), drawn per frame by
        overview_animation.py's _NoticeWriter; each piece is skipped when its value is missing."""
        self.renderer._hud_total_distance_km = (summary or {}).get("total_distance_km")
        self.renderer._hud_total_duration_seconds = (summary or {}).get("total_duration_seconds")
        self.renderer._hud_title = self.settings.title or (
            self.renderer._get_job_config() or {}
        ).get("project_name")
        self.renderer._hud_progress_frac = 0.0  # the intro, before any walking: the whole trip is still ahead
        self.renderer._walk_themed = None
        self.renderer.graphics.hud.equal_stopby_notices, self.renderer.graphics.hud.stopby_notice_colors = False, None

    def _ov_walk_theme(self, summary: Optional[Dict], w: int, h: int):
        """The walk overview's title and totals in the project's hud.json design, or None (no hud.json, another
        overview style, an unknown theme): then the plain top bar is drawn. Totals sit bottom right here, and the
        recap's summary card goes top right (_ov_reserved_boxes)."""
        hud = self.settings.hud
        if not hud or self.settings.style != "walk":
            return None
        # the title and the totals the same size
        layout = {"title": {"scale": 1.21}, "totals": {"anchor": "bottom-right", "scale": 1.21},
                  **(hud.get("layout") or {})}
        # where the walk starts and where it ends: the first and last places the route goes to
        names = [str(wp.get("name") or wp.get("label") or "") for wp in self.renderer._get_job_waypoints() or []
                 if not (wp.get("isStopBy") or wp.get("isStreetView") or wp.get("inaccessible"))] or [""]
        themed = themed_panels(
            self.renderer.graphics, {**hud, "layout": layout, "title_as_totals": True}, w, h, summary,
            [(0.0, "S", names[0]), (0.0, "E", names[-1])], [0.0], [], self.renderer._is_loop_route, False, False)
        if themed is None:
            return None
        modes = themed.cards.get("modes")  # the walk / ferry figures: the closing summary card
        self.renderer._walk_modes_art = None if modes is None else modes.picture
        themed.cards = {name: card for name, card in themed.cards.items() if name in ("title", "totals")}
        # the notices stay at the foot, in the design's colors
        self.renderer.graphics.hud.equal_stopby_notices, self.renderer.graphics.hud.stopby_notice_colors = True, themed.notice_colors
        return themed

    def _ov_prepare_popups(self, points: List, popups: List, labels: List, extent, w: int, h: int, fps: int) -> List[Dict]:
        """active_popups: one entry per waypoint with a popup, numbered, grouped, decluttered and styled."""
        start_label, end_label = _overview_endpoint_labels(self.renderer.out_dir)
        cleaned_labels = _clean_labels(labels, points, start_label, end_label)
        active_popups = _build_active_popups(points, popups, cleaned_labels)
        if extent is not None:
            _reproject_popups(active_popups, extent, w, h)
        _number_popups(active_popups, points)
        self._ov_attach_groups(active_popups, fps)
        self.renderer.pins.declutter(active_popups, route=points)
        self._ov_style_badges(active_popups, len(points))
        _apply_job_overrides(active_popups, self.renderer._get_job_waypoints())
        return active_popups

    def _ov_attach_groups(self, active_popups: List[Dict], fps: int) -> None:
        """Which stop-bys ride along with which stop (see _attach_stopby_groups). Closed places (red ×) never stop
        the walk: they pop up as it passes, then all come in together at {closed} at the end."""
        sb = storyboard_for(self.renderer.config)
        self.renderer._walk_notices = any(ap["data"].get("is_stopby") or ap["data"].get("inaccessible") for ap in active_popups)
        self.renderer._closed_popups = []
        if sb.passby_closed:
            self.renderer._closed_popups = [ap for ap in active_popups if ap["data"].get("inaccessible")]
        self.renderer.layout._attach_stopby_groups(active_popups, pass_by=sb.passby_stopbys)
        if sb.leg_cards:
            from .map_style import attach_leg_cards

            attach_leg_cards(active_popups, self.settings.leg_route_path, self.renderer.graphics, fps)

    def _ov_style_badges(self, active_popups: List[Dict], total_points: int) -> None:
        """Card border = the waypoint's own pin color, and its badge shows the glyph its pin does ("S", "E", "+1" or
        its visit number). Set once here: nearly every card downstream starts from a .copy() of these entries."""
        for ap in active_popups:
            pin_label, pin_color_for_border, _ = self.renderer.pins.label_and_color(ap, total_points)
            # None for a plain numbered pin not yet "arrived" (see pins.color): fall back to the base color.
            LeaderStyle.stamp(ap, border_color=pin_color_for_border or self.renderer.graphics.marker_color)
            ap["badge_label"] = pin_label
            LeaderStyle.stamp(ap, leader_straight=True)  # every style's overview cards (leader.draw_leader_line)
            if pin_color_for_border == tuning.PERMIT_PIN_COLOR:  # in amber it read as a branch of the route
                LeaderStyle.stamp(ap, leader_line_color=tuning.STOPBY_PIN_COLOR, leader_dashed=True)

    def _ov_obstacle_arrays(self, points: List, active_popups: List[Dict]):
        """(route_avoid_points, route_obstacle_arr, recap_obstacle_arr): the static footprint (full route line + every
        pin), computed once from the whole route so a waypoint's card lands in the same corner whenever it triggers."""
        # pin_x/pin_y (set by pins.declutter) are the lookup key, so this stays right if pins get nudged apart.
        route_avoid_points = list(points) + [
            Place.from_popup(p).pin for p in active_popups
        ]
        route_obstacle_arr = _route_obstacle_array(route_avoid_points)
        # Pin centers alone under-protect a pin's drawn silhouette (cards composite after pins and would erase it).
        pin_obstacles = self.renderer.pins.obstacle_points(active_popups)
        # Pins alone, for the "photo straight above its pin" check in _layout_beside_popups.
        self.renderer.layout._layout_pin_obstacles = pin_obstacles
        if len(pin_obstacles):
            route_obstacle_arr = np.vstack([route_obstacle_arr, pin_obstacles])
        # A closed place's name shows at the end: the ending's cards keep off it.
        closed_obstacles = self.renderer.course._closed_obstacle_points()
        recap_obstacle_arr = (
            np.vstack([route_obstacle_arr, closed_obstacles]) if len(closed_obstacles) else route_obstacle_arr
        )
        return route_avoid_points, route_obstacle_arr, recap_obstacle_arr

    def _ov_reserved_boxes(self, summary: Optional[Dict], w: int, h: int):
        """(summary_card, reserved_boxes): built up front so the cards laid out later keep off the summary card's
        bottom-right corner and the fixed spot of the "passing a stop-by" / "closed place" notice."""
        summary_card = None
        self.renderer._walk_themed = self._ov_walk_theme(summary, w, h)
        if self.renderer._walk_themed is not None and self.renderer._walk_modes_art is not None:
            summary_card = self.renderer._walk_modes_art
        elif summary:
            summary_card = self.renderer.graphics.summary.render_summary_card(
                distance_km=summary.get("total_distance_km", 0.0),
                duration_seconds=summary.get("total_duration_seconds", 0.0),
                mode_breakdown=summary.get("mode_breakdown"),
                mode_duration=summary.get("mode_duration"),
            )
        margin = _SUMMARY_CARD_MARGIN_PX
        cards = self.renderer._walk_themed.cards if self.renderer._walk_themed is not None else {}
        title, totals = cards.get("title"), cards.get("totals")
        # the themed totals hold the bottom right corner (unless hud.json moved them), so this card goes top right
        top = totals is not None and totals.box[1] > h / 2 and totals.box[2] > w / 2
        self.renderer._summary_place = {"corner": "top_right" if top else "bottom_right", "margin": margin}
        reserved_boxes = []
        if summary_card is not None:
            ch, cw = summary_card.shape[:2]
            x0, y0 = w - cw - margin, h - ch - margin
            if top:  # the card itself, not its shadow, level with the title's top and the totals' right edge
                solid = summary_card[:, :, 3] > 200
                inset_y = int(np.argmax(solid.any(axis=1)))
                inset_x = int(np.argmax(solid.any(axis=0)[::-1]))
                x_margin = int(round(w - totals.box[2])) - inset_x
                y0 = int(round(title.box[1] if title is not None else h - totals.box[3])) - inset_y
                x0 = w - cw - x_margin
                # a long route line widens the title over this card: sit below it instead of hiding under it
                if title is not None and title.box[2] + margin > x0 + inset_x:
                    y0 = int(round(title.box[3] + margin)) - inset_y
                self.renderer._summary_place.update(margin=x_margin, margin_y=y0)
            reserved_boxes.append((float(x0), float(y0), float(x0 + cw), float(y0 + ch)))
        # a themed walk gives the foot to the cards: no progress rail, and no notice without a stop-by
        if self.renderer._walk_themed is None or getattr(self.renderer, "_walk_notices", True):
            reserved_boxes += [
                tuple(float(v) for v in self.renderer.graphics.hud.stopby_notice_box(w, h, kind))
                for kind in ("stopby", "closed")
            ]
            first = reserved_boxes[-2]  # ...and the closed one beside the stop-by one
            beside = int(first[2] - first[0] + tuning.NOTICE_RAIL_GAP * h / 1080)
            reserved_boxes.append(tuple(float(v) for v in self.renderer.graphics.hud.stopby_notice_box(w, h, "closed", beside)))
        if self.renderer._walk_themed is None:
            rail = self.renderer.graphics.hud.route_progress_rail_height(h) + int(h * 0.03)  # the progress rail's band
            reserved_boxes.append((0.0, float(h - rail), float(w), float(h)))
        if self.renderer._walk_themed is not None:
            reserved_boxes += [tuple(float(v) for v in card.box) for card in self.renderer._walk_themed.cards.values()]
            return summary_card, reserved_boxes
        # The top bar's two panels, at their widest (nothing of the route walked yet).
        km, seconds = (summary or {}).get("total_distance_km"), (summary or {}).get("total_duration_seconds")
        left, right = self.renderer.graphics.hud.overview_hud_panels(
            w, getattr(self.renderer, "_hud_title", None), km, seconds, km, seconds)
        if left is not None:
            reserved_boxes.append((0.0, 0.0, float(_HUD_SIDE + left.size[0] + 12), float(_HUD_TOP + left.size[1] + 12)))
        if right is not None:
            reserved_boxes.append(
                (float(w - _HUD_SIDE - right.size[0] - 12), 0.0, float(w), float(_HUD_TOP + right.size[1] + 12)))
        return summary_card, reserved_boxes

    def _walk_rail_marks(self, active_popups: List[Dict], walk: _Walk, n_points: int) -> List[Tuple]:
        """The progress rail's ticks for the walk: the course's, one per stop on the route, at the share of the walk
        where the walker reaches it. Stop-bys it only passes get none."""
        cum = walk.scale.cum_smooth_dist
        if cum is None:
            return []
        stops = []
        for ap in active_popups:
            at = (0 if ap["index"] == 0 else len(cum) - 1 if ap["index"] == n_points - 1
                  else known(PlaceTiming.from_popup(ap).expected_frame))
            if at is not None and not ap["data"].get("is_stopby") and not ap["data"].get("inaccessible"):
                stop = dict(ap)
                PlaceTiming.stamp(stop, course_dist=float(cum[min(int(at), len(cum) - 1)]))
                stops.append(stop)
        stops.sort(key=lambda ap: PlaceTiming.from_popup(ap).course_dist)
        return self.renderer.course._course_rail_marks(stops, n_points, walk.scale.total_smooth_dist)

    def _ov_layout_stay_cards(
        self, active_popups: List[Dict], stop_popup: Optional[Dict], w: int, h: int,
        reserved_boxes: List, route_obstacle_arr: np.ndarray, route_path=None, n_points: int = 0,
    ) -> None:
        """One spot and size per place, for the whole video (storyboards with cards_stay): stamps "stay_box" and
        "stay_scale" on one popup per place that has a photo, round the groups of pins and off the route
        (`route_path`, the drawn line) and the HUD. Every other popup gets "no_card" and shows its pin only.
        "card_scale" is left alone."""
        if not storyboard_for(self.renderer.config).cards_stay:
            return
        line = None  # the drawn route, which the leaders keep off; the obstacle array carries other points too
        if route_path is not None:
            line = densify(route_path)
            route_obstacle_arr = line if route_obstacle_arr is None else np.vstack([line, route_obstacle_arr])
        places = [ap for ap in self.renderer.layout._recap_popup_set(active_popups, stop_popup) if ap["data"].get("popup_image")]
        self.renderer.graphics.cards.name_inside = not storyboard_for(self.renderer.config).stop_card_spotlight
        copies = [dict(ap) for ap in places]  # the layout stamps its own keys on what it is given
        originals = {id(copy): ap for copy, ap in zip(copies, places)}
        if self.renderer.graphics.cards.name_inside:
            for copy in copies:
                if copy.get("label"):
                    CardStyle.stamp(copy, name_w=self.renderer.graphics.cards.named_card_width(copy["label"], h))
        carded = {id(ap) for ap in places}  # every other pin, a numbered stop with no photo among them
        bare = [Place.from_popup(ap).pin for ap in active_popups if id(ap) not in carded]
        for copy in self.renderer.layout.ring._layout_ring_cards(copies, w, h, reserved_boxes=reserved_boxes,
                                            route_obstacles=route_obstacle_arr, others=bare, route_line=line,
                                            max_scale=tuning.OVERVIEW_NAMED_CARD_MAX_SCALE
                                            if self.renderer.graphics.cards.name_inside else None):
            laid_out = CardSpot.from_popup(copy)
            CardSpot.stamp(originals[id(copy)], stay_box=laid_out.beside_box, stay_scale=laid_out.card_scale)
            name_w = CardStyle.from_popup(copy).name_w
            if name_w is not ABSENT:
                CardStyle.stamp(originals[id(copy)], name_w=name_w)
        for ap in active_popups:
            if CardSpot.from_popup(ap).stay_box is ABSENT:
                CardSpot.stamp(ap, no_card=True)
        self._ov_spotlight_spots(active_popups, n_points, w, h, reserved_boxes, route_obstacle_arr)

    def _ov_spotlight_spots(
        self, active_popups: List[Dict], n_points: int, w: int, h: int, reserved_boxes: List,
        route_obstacle_arr: Optional[np.ndarray],
    ) -> None:
        """Gives every card that stays its pin's number badge, and then, by the storyboard's stop_card_spotlight: the
        spot its spotlight card rests at (spotlight.py), clear of the HUD and notices, the route, the pins and the
        other cards; or the name inside the photo of the card as it is (walk_card_hud)."""
        spotlit = storyboard_for(self.renderer.config).stop_card_spotlight
        carded = [ap for ap in active_popups if known(CardSpot.from_popup(ap).stay_box)]
        mask = spotlight.route_mask(route_obstacle_arr, w, h)
        integral = spotlight.route_integral(mask) if mask is not None else None
        r = self.renderer.graphics.marker_radius
        pins = []
        for a in active_popups:
            px, py = Place.from_popup(a).pin
            pins.append((px - r, py - 2.5 * r, px + r, py + r))
        boxes = {}
        for ap in carded:
            spot = CardSpot.from_popup(ap)
            bx, by = spot.stay_box
            fw, fh = self.renderer.graphics.cards.beside_card_footprint(spot.stay_scale)
            boxes[id(ap)] = (bx, by, bx + fw, by + fh)
        for ap in carded:
            label = self.renderer.pins.label_and_color(ap, n_points)
            if str(label[0]) not in ("・", ""):
                CardStyle.stamp(ap, card_badge=(str(label[0]), tuple(label[1] or self.renderer.graphics.marker_color)[:3]))
            if not spotlit:
                CardStyle.stamp(ap, named_card=True)  # not spot_label: the ending's pop-up copies this and keeps its look
                continue
            hud = self.renderer.layout.walk_card_hud(ap, 0, 0, None, None)
            bx, by, tw, th = self.renderer.graphics.cards.popup_card_geometry(hud, w, h)
            CardState.stamp(ap, spot_center=spotlight.pick_center(
                (bx + tw / 2, by + th / 2), spotlight.big_size(self.renderer.graphics, hud, w, h), (w, h), pins,
                [box for key, box in boxes.items() if key != id(ap)], list(reserved_boxes), integral))

    def _ov_walk_camera(
        self, job: "_OverviewJob", walk: _Walk, active_popups: List[Dict], reserved_boxes: List,
    ) -> Optional[WalkCamera]:
        """The camera that zooms in on the clusters of stops the walker passes, or None when there are none."""
        cum = walk.scale.cum_smooth_dist
        board = storyboard_for(self.renderer.config)
        # shortcut: no travel modes, no distances along the path, no zoom; the pipeline always has them
        if not board.cluster_zoom or cum is None:
            return None
        within = pin_width(self.renderer.graphics)
        stops = []
        for ap in active_popups:
            at = known(PlaceTiming.from_popup(ap).expected_frame)
            if at is None or ap.get("is_return"):
                continue
            if np.hypot(walk.arr[:, 0] - ap["x"], walk.arr[:, 1] - ap["y"]).min() <= within:  # the walk reaches it
                stops.append((float(cum[min(int(at), len(cum) - 1)]), ap["x"], ap["y"]))
        from services.mapbox_token import resolve_mapbox_token

        gl = job.bounding_box is not None and bool(
            resolve_mapbox_token((self.renderer._get_job_config() or {}).get("settings")))
        clusters = cluster_views(
            stops, walk.arr, cum, job.w, job.h, within, board.cluster_min_stops,
            tuning.COURSE_DENSE_ZOOM_MAX_GL if gl else tuning.COURSE_DENSE_ZOOM_MAX)
        if not clusters:
            return None
        return WalkCamera(clusters, job.fps, within, densify(walk.path), reserved_boxes)

    def _ov_recap_preview_plate(self, current_bg, walk: _Walk, mode_breakpoints):
        """The plate the walk stashes at its last frame, built straight from the background since no walk ran, with
        each point's own travel mode so ferry and car legs are colored as in the real render."""
        cum_smooth_dist, total_smooth_dist = walk.scale.cum_smooth_dist, walk.scale.total_smooth_dist
        modes = (
            [
                mode_at_fraction(mode_breakpoints, cum_smooth_dist[i] / total_smooth_dist)
                for i in range(len(walk.path))
            ]
            if total_smooth_dist else None
        )
        return self.renderer.stage.plain_recap_plate(current_bg, walk.path, modes)

    def _ov_write_recap_preview(
        self, pre_popup_frame, active_popups: List[Dict], stop_popup: Optional[Dict], w: int, h: int,
        reserved_boxes: List, recap_obstacle_arr: np.ndarray, summary_card: Optional[np.ndarray] = None,
    ) -> str:
        """Just the final recap frame as an image, laid out exactly as _render_recap_and_summary does."""
        out_img = str(self.renderer.out_dir / "01_overview_recap_preview.png")
        if storyboard_for(self.renderer.config).cards_stay:
            laid_out = self.renderer.layout._recap_cards(active_popups)
        else:
            laid_out = self.renderer.layout.pills._layout_recap_cards(
                self.renderer.layout._recap_popup_set(active_popups, stop_popup), w, h,
                reserved_boxes=reserved_boxes, route_obstacles=recap_obstacle_arr,
                background=pre_popup_frame, leaders=False,
                total_points=1 + max((ap["index"] for ap in active_popups), default=0),
            )
        final_frame = self.renderer.stage._render_recap_frame(pre_popup_frame, active_popups, group_popups=laid_out)
        if getattr(self.renderer, "_walk_themed", None) is not None:  # the themed cards, as the video's last frame has them
            if summary_card is not None:
                final_frame = self.renderer.graphics.summary.composite_card_on_frame(
                    final_frame, summary_card, alpha=1.0, **self.renderer._summary_place)
            final_frame = self.renderer.walk_animation._apply_hud(final_frame)
        cv2.imwrite(out_img, final_frame)
        return out_img

    def _ov_fit_ending(
        self, video, audio_cues: Dict, start_popup: Optional[Dict], stop_popup: Optional[Dict],
        outro_hold_sec: float, fps: int,
    ) -> _Ending:
        """With narration the ending lasts as long as its closing line: the summary hold and the last pause stretch
        or shrink so the video ends with the voice (overview_timing.fit_ending)."""
        end_pause_sec = self.settings.pause
        audio_seconds = self.settings.audio_seconds
        zoom_follows = self.renderer.ending._ending_zoom_follows(stop_popup)
        if zoom_follows:
            # The photo after the zoom stays up for the rest of the voice, so the summary only holds briefly.
            return _Ending(tuning.ENDING_SUMMARY_HOLD_SECONDS, end_pause_sec, audio_seconds, zoom_follows)
        if audio_seconds and audio_cues:
            highlight_on = bool(stop_popup and self.settings.ending_highlight)
            featured = start_popup or stop_popup
            # Only the pip hold is timed to the voice: the fullscreen transition plays after the narration ended.
            highlight_hold = tuning.ENDING_HIGHLIGHT_PIP_HOLD_SECONDS if featured else 0.0
            remaining = audio_seconds - video.frames_written / fps
            planned = (outro_hold_sec, end_pause_sec)
            outro_hold_sec, end_pause_sec = fit_ending(
                remaining, ending_seconds(0.0, 0.0, 0.0, highlight_hold, 0.0, highlight_on),
                outro_hold_sec, end_pause_sec,
            )
            logger.info(
                "Overview ending fitted to the closing line (%.1fs of voice left): "
                "summary hold %.1fs -> %.1fs, last pause %.1fs -> %.1fs.",
                remaining, planned[0], outro_hold_sec, planned[1], end_pause_sec,
            )
        return _Ending(outro_hold_sec, end_pause_sec, audio_seconds, zoom_follows)

    def _ov_wait_for_distance(self, video, audio_cues: Dict, fps: int) -> None:
        """Holds the walk's last frame until the {distance} cue, so the totals card comes in on those words."""
        cue = (audio_cues or {}).get("distance")
        if cue is not None:
            for _ in range(int(round(cue * fps)) - video.frames_written):
                video.write(self.renderer.last_frame)

    def _ov_hold_summary(
        self, video, summary_card, audio_cues: Dict, outro_hold_sec: float, zoom_follows: bool, fps: int
    ) -> None:
        """Write the held summary frame, long enough after the {distance} cue to be read, and to the {closed} cue."""
        distance_cue = audio_cues.get("distance") if audio_cues else None
        if summary_card is not None and distance_cue is not None:
            hold = self.settings.recap_hold_seconds
            until = distance_cue + hold - video.frames_written / fps
            if until > outro_hold_sec:
                logger.info(
                    "Summary hold %.1fs -> %.1fs: the totals stay %.1fs after the {distance} cue at %.1fs.",
                    outro_hold_sec, until, hold, distance_cue,
                )
                outro_hold_sec = until
        # The {closed} cue holds the summary frame while the voice names the closed places.
        closed_cue = audio_cues.get("closed") if audio_cues and getattr(self.renderer, "_closed_popups", None) else None
        if getattr(self.renderer, "_closed_popups", None) and (closed_cue is None or zoom_follows):
            # No {closed} in the script, or the zoom comes next: they come in with the summary.
            closed_cue = video.frames_written / fps
        if closed_cue is not None and not zoom_follows:
            outro_hold_sec = max(outro_hold_sec, closed_cue + tuning.CLOSED_HOLD_SECONDS - video.frames_written / fps)
        closed_frame = None
        for _ in range(int(outro_hold_sec * fps)):
            if closed_cue is not None and video.frames_written / fps >= closed_cue:
                if closed_frame is None:
                    # Nothing to draw: the recap already shows each closed place as a dot and pill badge.
                    closed_frame = self.renderer.last_frame.copy()
                video.write(closed_frame)
            else:
                video.write(self.renderer.last_frame)

    def _ov_play_ending_highlight(
        self, video, w: int, h: int, fps: int, stop_popup, start_popup, pre_popup_frame, bounding_box,
        audio_cues: Dict, audio_seconds: float,
    ) -> bool:
        # However fit_ending split the remaining voice, what's STILL left after the summary hold is what the
        # highlight needs to stay up for.
        remaining_for_highlight = (
            audio_seconds - video.frames_written / fps if audio_seconds and audio_cues else None
        )
        # The {distance} cue is a direct audio measurement: a floor, so the highlight can't let go before that
        # line is spoken even if the whole-duration estimate drifted.
        distance_cue = audio_cues.get("distance") if audio_cues else None
        if distance_cue is not None:
            distance_remaining = distance_cue - video.frames_written / fps
            remaining_for_highlight = max(remaining_for_highlight or 0.0, distance_remaining)
        return self.renderer.ending._render_ending_highlight(
            video, w, h, fps, stop_popup, start_popup,
            clean_map_frame=pre_popup_frame,
            bounding_box=bounding_box,
            remaining_audio_seconds=remaining_for_highlight,
        )

    def _ov_finish_video(
        self, video, popups: List, hard_ended: bool, end_pause_sec: float, audio_seconds: float,
        audio_cues: Dict, fps: int, overview_path: str,
    ) -> str:
        for p in popups:
            if p:
                p["triggered"] = False
                p["arrived"] = False
        # The fullscreen ending highlight, when it plays, IS the video's last frame: no trailing pause.
        if not hard_ended:
            for _ in range(int(end_pause_sec * fps)):
                video.write(self.renderer.last_frame)
        self.renderer.last_rendered_seconds = video.frames_written / fps
        if audio_seconds and audio_cues:
            tail = getattr(self.renderer, "ending_tail_seconds", 0.0) if hard_ended else 0.0
            gap = video.frames_written / fps - tail - audio_seconds
            (logger.warning if abs(gap) > AUDIO_MATCH_TOLERANCE_SECONDS else logger.info)(
                "Overview video %.1fs (+%.1fs fullscreen photo after the voice), narration %.1fs "
                "(%+.1fs; allowed ±%.0fs).",
                video.frames_written / fps - tail, tail, audio_seconds, gap, AUDIO_MATCH_TOLERANCE_SECONDS,
            )
        self.renderer.last_ending_hard_ended = hard_ended
        return video.release(overview_path)

    def render_overview(
        self,
        bg_path: str,
        points: List,
        labels: List,
        popups: List,
        fps: int,
        summary: Optional[Dict] = None,
        point_modes: Optional[List[str]] = None,
        bounding_box: Optional[Dict[str, float]] = None,
        extent: Optional[Tuple[float, float, float, float]] = None,
        preview_recap_only: bool = False,
        point_colors: Optional[List] = None,
    ) -> str:
        overview_path = str(self.renderer.out_dir / "01_overview.mp4")
        render_args = dict(
            points=points, labels=labels, popups=popups, fps=fps, summary=summary, point_modes=point_modes,
            point_colors=point_colors, bounding_box=bounding_box, extent=extent, preview_recap_only=preview_recap_only,
        )
        save_fingerprint = self._ov_begin_checkpoint(bg_path, overview_path, render_args)
        if self.renderer.last_overview_reused:
            return overview_path
        current_bg, w, h = self._ov_load_background(bg_path)
        self._ov_reset_hud(summary)
        num_frames, audio_cues, walk_start_frames = self._ov_plan_frames(popups, fps)
        smooth_path, mode_breakpoints, cum_smooth_dist, total_smooth_dist = self._ov_plan_path(
            points, point_modes, point_colors, extent, w, h, num_frames
        )
        active_popups = self._ov_prepare_popups(points, popups, labels, extent, w, h, fps)
        route_avoid_points, route_obstacle_arr, recap_obstacle_arr = self._ov_obstacle_arrays(points, active_popups)
        job = _OverviewJob(
            current_bg, w, h, fps, points, popups, summary, bounding_box, preview_recap_only, overview_path,
            audio_cues, walk_start_frames, num_frames, mode_breakpoints, smooth_path, cum_smooth_dist,
            total_smooth_dist,
        )
        if storyboard_for(self.renderer.config).traced_route:
            result = self.renderer.course._render_course_overview(
                current_bg, w, h, fps, points, smooth_path, mode_breakpoints, cum_smooth_dist,
                total_smooth_dist, active_popups, route_obstacle_arr, summary, overview_path,
                bounding_box=bounding_box, preview_only=preview_recap_only,
            )
        else:
            result = self._ov_render_walk_video(
                job, active_popups, route_avoid_points, route_obstacle_arr, recap_obstacle_arr
            )
        if not preview_recap_only:
            # Saved by the caller once the file is final (after its end hold).
            self.renderer.pending_overview_checkpoint = save_fingerprint
        return result

    def _ov_begin_checkpoint(self, bg_path: str, overview_path: str, render_args: Dict):
        """Fingerprint the inputs and decide whether the finished file is reused (last_overview_reused: a reused
        file already has its end hold, so the caller must not add another). Returns the callable that records the
        fingerprint once the file is final. Reused only while its own inputs are unchanged, so an edit to one leg's
        narration no longer re-renders the whole overview."""
        inputs_path = self.renderer.out_dir / "01_overview.inputs.json"
        fingerprint_parts = _overview_fingerprint_parts(
            self.renderer.config, self.renderer._get_job_config(), bg_path, render_args
        )
        save_fingerprint = functools.partial(
            _save_overview_fingerprint, inputs_path, _fingerprint_hash(fingerprint_parts), fingerprint_parts
        )
        self.renderer.last_overview_reused = False
        self.renderer.pending_overview_checkpoint = None
        self.renderer.last_overview_reused = _checkpoint_reusable(
            self.settings.checkpoint_enabled, overview_path, inputs_path, fingerprint_parts
        )
        return save_fingerprint

    def _ov_plan_frames(self, popups: List, fps: int) -> Tuple[int, Dict, int]:
        """(num_frames, audio_cues, walk_start_frames), and the stop-by notice state reset for this video."""
        num_frames = max(_MIN_OVERVIEW_FRAMES, int(self.settings.duration * fps))
        # the stop-by notice plays at the first stop-by of each video
        self.renderer._stopby_notice_shown = False
        self.renderer._notice_kinds_shown = set()
        self.renderer._stopby_notices, self.renderer._notice_edges = {}, []
        self.renderer._rail_marks, self.renderer._rail_mode = None, None
        audio_cues = self.settings.cue_seconds
        walk_start_frames = 0
        if audio_cues:
            walk_start_frames, num_frames = _cue_walk_timing(popups, audio_cues, self.renderer.config, fps, num_frames)
        return num_frames, audio_cues, walk_start_frames

    def _ov_plan_path(self, points: List, point_modes, point_colors, extent, w: int, h: int, num_frames: int):
        """(smooth_path, mode_breakpoints, cum_smooth_dist, total_smooth_dist); also stashes the color breakpoints
        and the lat/lon route the ending highlight redraws."""
        smooth_path, mode_breakpoints, cum_smooth_dist, total_smooth_dist = (
            build_overview_path(
                points, point_modes, num_frames, self.renderer._mode_speed_factor, self.renderer._default_mode_speed_factor)
        )
        self.renderer._color_breakpoints = (
            build_mode_breakpoints(points, point_colors)
            if point_colors and any(point_colors)
            else []
        )
        self.renderer.stage._route_latlon_path = _route_latlon_samples(smooth_path, extent, w, h)
        return smooth_path, mode_breakpoints, cum_smooth_dist, total_smooth_dist

    def _ov_time_walk(
        self, job: "_OverviewJob", active_popups: List[Dict], start_popup: Optional[Dict], stop_popup: Optional[Dict]
    ) -> _Walk:
        """The animated path with leg caps and narration cues applied, and each popup's frames and cue timing set."""
        fps, audio_cues = job.fps, job.audio_cues
        walk = _initial_walk(job.points, job.smooth_path, job.cum_smooth_dist, job.total_smooth_dist)
        _set_cue_waits(active_popups, stop_popup, audio_cues, self.renderer.config, fps)
        cap_frames = int(fps * self.settings.timing("max_leg_seconds"))
        walk = _cap_legs(walk, active_popups, cap_frames, fps)
        if audio_cues:
            walk = _retime_to_cues(
                walk, active_popups, start_popup, stop_popup, audio_cues, job.walk_start_frames, job.num_frames,
                fps, cap_frames, self.renderer.post_arrival_hold_seconds,
            )
        _match_expected_frames(active_popups, walk)
        _set_leg_display_seconds(active_popups, stop_popup, fps)
        return walk

    def _ov_render_walk_video(
        self, job: "_OverviewJob", active_popups: List[Dict], route_avoid_points: List,
        route_obstacle_arr: np.ndarray, recap_obstacle_arr: np.ndarray,
    ) -> str:
        """The intro, the walk, then (unless only the recap preview was asked for) the recap and ending."""
        w, h, fps, audio_cues = job.w, job.h, job.fps, job.audio_cues
        logger.info(f"Rendering Overview Map ({self.settings.duration}s)")
        video = VideoExporter(job.overview_path, w, h, fps)
        intro_frame = job.current_bg.copy()
        start_popup = next((p for p in active_popups if p["index"] == 0), None)
        stop_popup = next(
            (p for p in active_popups if p["index"] == len(job.points) - 1), None
        )
        walk = self._ov_time_walk(job, active_popups, start_popup, stop_popup)

        # Every card's one spot and size, decided before the first frame: the intro, walk and recap read it.
        summary_card, reserved_boxes = self._ov_reserved_boxes(job.summary, w, h)
        self._ov_layout_stay_cards(
            active_popups, stop_popup, w, h, reserved_boxes, route_obstacle_arr, route_path=walk.path,
            n_points=len(job.points))
        self.renderer._rail_marks = None  # no progress rail: its labels were too small to read on a phone

        if start_popup:
            waiting_frame = self.intro._ov_play_intro(
                video, intro_frame, active_popups, start_popup, stop_popup, len(job.points), route_obstacle_arr,
                w, h, fps, job.preview_recap_only,
            )
            if audio_cues:
                # The voice's {start} (or a short intro) leaves the map waiting until the route sets off.
                for _ in range(max(0, job.walk_start_frames - video.frames_written)):
                    video.write(self.renderer.walk_animation._apply_hud(waiting_frame))

        _set_cue_frames(active_popups, stop_popup, audio_cues, fps)
        if job.preview_recap_only:
            pre_popup_frame = self._ov_recap_preview_plate(job.current_bg, walk, job.mode_breakpoints)
            return self._ov_write_recap_preview(
                pre_popup_frame, active_popups, stop_popup, w, h, reserved_boxes, recap_obstacle_arr, summary_card
            )
        camera = self._ov_walk_camera(job, walk, active_popups, reserved_boxes)
        with tempfile.TemporaryDirectory(prefix="navivi_walk_zoom_") as gl_dir:
            if camera:
                camera.frames = self.renderer.zoom._gl_view_frames(camera.views(), job.bounding_box, w, h, gl_dir)
            # [NOTE] Background video is not supported here: no capture, is_video False.
            pre_popup_frame = self.renderer.walk_animation._animate_overview_frames(
                video, job.current_bg, None, False, w, h, fps,
                walk.path, job.mode_breakpoints, walk.scale.cum_smooth_dist, job.total_smooth_dist,
                active_popups, stop_popup, job.points, route_avoid_points, route_obstacle_arr,
                standing_cards=_standing_cards(start_popup, stop_popup) if self.renderer.layout._cards_stay() else (),
                camera=camera,
            )
        return self._ov_write_ending(
            job, video, active_popups, start_popup, stop_popup, summary_card, reserved_boxes,
            recap_obstacle_arr, pre_popup_frame,
        )

    def _ov_write_ending(
        self, job: "_OverviewJob", video, active_popups: List[Dict], start_popup: Optional[Dict],
        stop_popup: Optional[Dict], summary_card, reserved_boxes: List, recap_obstacle_arr: np.ndarray,
        pre_popup_frame: np.ndarray,
    ) -> str:
        w, h, fps, audio_cues = job.w, job.h, job.fps, job.audio_cues
        # a themed walk's recap keeps the title and totals the walk had up
        recap_video = _HudWriter(video, self.renderer.walk_animation) if getattr(self.renderer, "_walk_themed", None) is not None else video
        if summary_card is not None:
            self._ov_wait_for_distance(recap_video, audio_cues, fps)
        outro_hold_sec = self.renderer.ending._render_recap_and_summary(
            recap_video, stop_popup, summary_card, active_popups, w, h, fps,
            recap_obstacle_arr, reserved_boxes, pre_popup_frame,
        )
        ending = self._ov_fit_ending(video, audio_cues, start_popup, stop_popup, outro_hold_sec, fps)
        self._ov_hold_summary(recap_video, summary_card, audio_cues, ending.outro_hold_sec, ending.zoom_follows, fps)
        self._render_sub_course_part(video, fps, job.current_bg, pre_popup_frame)

        hard_ended = False
        if ending.zoom_follows:
            hard_ended = self._ov_play_ending_highlight(
                video, w, h, fps, stop_popup, start_popup, pre_popup_frame, job.bounding_box,
                audio_cues, ending.audio_seconds,
            )
        return self._ov_finish_video(
            video, job.popups, hard_ended, ending.end_pause_sec, ending.audio_seconds, audio_cues, fps,
            job.overview_path,
        )
