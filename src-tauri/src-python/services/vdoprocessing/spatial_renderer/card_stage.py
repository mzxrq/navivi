# Notes: .agents/pymap/services/vdoprocessing/spatial_renderer/card_stage.md
"""Cards on the frames over time: baked pop-ups, their fades, the recap frame (SpatialRenderer.stage)."""

from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from services import tuning
from services.logger.logger import setup_logger
from services.vdoprocessing.storyboard import for_config as storyboard_for

from services.vdoprocessing.overview_model import (
    ABSENT, BadgeStyle, CardSpot, CardState, CardStyle, LeaderStyle, known,
)
from .layout_geometry import (
    CARD_STAYS_SECONDS,
)

logger = setup_logger("SpatialRenderer")


class CardStage:
    """Draws the cards `layout` placed, frame by frame."""

    def __init__(self, layout, out_dir: Callable = lambda: None, get_job_config: Callable = dict) -> None:
        self.layout = layout
        self._out_dir = out_dir
        self._get_job_config = get_job_config

    _RECAP_LEADER_WIDTH = 3

    # How far the map behind the recap is faded toward white (see plain_recap_plate).
    _RECAP_MAP_FADE = 0.45

    def plain_recap_plate(self, background: np.ndarray, path, modes=None) -> np.ndarray:
        # the walk's named cards stay where they stood, on the same map: whitening it read as a different frame
        fade = 0.0 if getattr(self.layout.graphics.cards, "name_inside", False) else self._RECAP_MAP_FADE
        plain = cv2.addWeighted(background, 1.0 - fade, np.full_like(background, 255), fade, 0.0)
        if path is not None and len(path) > 1:
            self.layout.graphics.draw.draw_path(plain, [(int(p[0]), int(p[1])) for p in path], modes)
        return plain

    def _render_recap_frame(
        self,
        base_frame: np.ndarray,
        active_popups: List[Dict],
        group_popups: Optional[List[Dict]] = None,
    ) -> np.ndarray:
        recap_frame = base_frame.copy()
        recap_popups = (
            group_popups if group_popups is not None
            else [ap for ap in active_popups if self.layout._wants_recap_card(ap)]
        )
        fixed = storyboard_for(self.layout.config).cards_stay  # the walk's own cards and pins, where they stood
        if not recap_popups and not fixed:
            return recap_frame

        total_points = 1 + max((ap["index"] for ap in active_popups), default=0)
        hud_popups = []
        for ap in recap_popups:
            if not known(CardSpot.from_popup(ap).beside_box):
                continue
            if known(CardSpot.from_popup(ap).stay_box):  # a card with a fixed spot is drawn exactly as the walk drew it
                hud_popups.append(ap)
                continue
            hud_popup = ap.copy()
            CardState.stamp(hud_popup, hud_corner=None)
            LeaderStyle.stamp(hud_popup, draw_leader_line=not CardStyle.from_popup(ap).suppress_leader_line)
            line_color = known(BadgeStyle.from_popup(ap).recap_line_color) or self.layout.graphics.marker_color
            LeaderStyle.stamp(hud_popup, leader_line_color=line_color, leader_line_width=self._RECAP_LEADER_WIDTH)
            if not CardStyle.from_popup(ap).is_pill_badge:
                LeaderStyle.stamp(hud_popup, border_color=line_color)
            hud_popups.append(hud_popup)

        for hud_popup in hud_popups:
            recap_frame = self.layout.graphics.cards.render_popup_box(
                recap_frame, hud_popup, line_only=True
            )
        for ap in active_popups:
            if fixed:
                self.layout.pins.draw(recap_frame, ap, total_points)
            else:  # badges name their stops: a plain dot marks each
                self.layout.pins.draw_dot(recap_frame, ap, total_points)
        for hud_popup in hud_popups:
            recap_frame = self.layout.graphics.cards.render_popup_box(
                recap_frame, hud_popup, skip_line=True
            )
        return recap_frame

    _POPUP_FADE_SECONDS = tuning.POPUP_FADE_SECONDS

    @classmethod
    def _make_baked_popup(
        cls, popup: Dict, display_seconds: float, fps: int,
        min_hold_seconds: float = 0.0, min_display_seconds: Optional[float] = None,
    ) -> Dict:
        floor = tuning.POPUP_MIN_DISPLAY_SECONDS if min_display_seconds is None else min_display_seconds
        display_seconds = max(float(display_seconds), floor)
        if min_hold_seconds > 0:
            display_seconds = max(display_seconds, min_hold_seconds + 2 * cls._POPUP_FADE_SECONDS)
        total_frames = max(1, int(display_seconds * fps))
        fade_frames = max(1, min(int(cls._POPUP_FADE_SECONDS * fps), total_frames // 4))
        return {
            "popup": popup,
            "frames_left": total_frames,
            "total_frames": total_frames,
            "fade_frames": fade_frames,
        }

    @staticmethod
    def _popup_fade_frames(bp: Dict) -> int:
        return bp.get("fade_frames") or max(1, bp.get("total_frames", 1) // 5)

    @classmethod
    def _popup_fade_alpha(cls, bp: Dict) -> float:
        fade_frames = cls._popup_fade_frames(bp)
        elapsed = bp.get("total_frames", bp["frames_left"]) - bp["frames_left"]
        alpha_in = min(1.0, elapsed / fade_frames)
        alpha_out = min(1.0, bp["frames_left"] / fade_frames)
        t = max(0.0, min(alpha_in, alpha_out))
        return t * t * (3 - 2 * t)  # smoothstep: eases in and out, no linear snap at either end

    _POPUP_ENTER_SCALE = 0.88

    @classmethod
    def _popup_enter_scale(cls, bp: Dict) -> float:
        fade_frames = cls._popup_fade_frames(bp)
        elapsed = bp.get("total_frames", bp["frames_left"]) - bp["frames_left"]
        t = max(0.0, min(1.0, elapsed / fade_frames, bp["frames_left"] / fade_frames))
        eased = 1 - (1 - t) ** 3
        return cls._POPUP_ENTER_SCALE + (1 - cls._POPUP_ENTER_SCALE) * eased

    _POPUP_SLIDE_DISTANCE_PX = 40

    @classmethod
    def _popup_slide_offset_y(cls, bp: Dict) -> float:
        fade_frames = cls._popup_fade_frames(bp)
        total_frames = bp.get("total_frames", bp["frames_left"])
        frames_left = bp["frames_left"]
        elapsed = total_frames - frames_left

        if elapsed < fade_frames:
            t = max(0.0, min(1.0, elapsed / fade_frames))
            eased = 1 - (1 - t) ** 3
            return cls._POPUP_SLIDE_DISTANCE_PX * (1 - eased)

        if frames_left < fade_frames:
            t = max(0.0, min(1.0, 1 - frames_left / fade_frames))
            eased = 1 - (1 - t) ** 3
            return cls._POPUP_SLIDE_DISTANCE_PX * eased

        return 0.0

    def _active_card_boxes(
        self,
        baked_popups: List[Dict],
        exclude: Optional[Dict] = None,
    ) -> List[Tuple[float, float, float, float]]:
        boxes: List[Tuple[float, float, float, float]] = []
        for bp in baked_popups:
            popup = bp["popup"]
            if exclude is not None and popup is exclude:
                continue
            spot = CardSpot.from_popup(popup)
            big = bool(known(CardState.from_popup(popup).big))
            box = spot.layout_box(big)
            if not box:
                continue
            card_w, card_h = self.layout.graphics.cards.beside_card_footprint(spot.scale(big))
            boxes.append((box[0], box[1], box[0] + card_w, box[1] + card_h))
        return boxes

    def _composite_baked_popups(
        self,
        frame: np.ndarray,
        baked_popups: List[Dict],
        w: int,
        h: int,
        route_obstacles: Optional[np.ndarray],
        active_popups: Optional[List[Dict]] = None,
        total_points: int = 0,
        fps: Optional[float] = None,
    ) -> Tuple[np.ndarray, List[Dict]]:
        self._composite_layout_flowing(baked_popups, w, h, route_obstacles, fps)

        hud_popups: List[Optional[Dict]] = [
            self._composite_hud_popup(bp, baked_popups, w, h, route_obstacles) for bp in baked_popups
        ]
        any_leader_line = False
        given = frame  # may be the caller's own plate: copied once, by the first card drawn
        for i, bp in enumerate(baked_popups):
            hud_popup = hud_popups[i]
            if hud_popup is not None and known(LeaderStyle.from_popup(hud_popup).draw_leader_line):
                any_leader_line = True
                frame = self.layout.graphics.cards.render_popup_box(
                    frame, hud_popup, alpha=self._popup_fade_alpha(bp), line_only=True, in_place=frame is not given,
                )

        if any_leader_line:
            for wp in active_popups or []:
                if wp["data"].get("arrived") or wp["index"] == 0 or known(CardState.from_popup(wp).standing):
                    self.layout.pins.draw(frame, wp, total_points, scale=self.layout.pins.pop_scale(
                        wp, getattr(self, "_pop_now", 0), fps or 30))

        survivors = []
        for i, bp in enumerate(baked_popups):
            hud_popup = hud_popups[i]
            drawn = hud_popup is not None
            if drawn:
                frame = self.layout.graphics.cards.render_popup_box(
                    frame, hud_popup, alpha=self._popup_fade_alpha(bp),
                    skip_line=bool(known(LeaderStyle.from_popup(hud_popup).draw_leader_line)), in_place=frame is not given,
                )

            if drawn:
                bp["frames_left"] -= 1

            if bp["frames_left"] > 0:
                survivors.append(bp)
            else:
                was_big = known(CardState.from_popup(bp["popup"]).big, False)
                CardState.clear(bp["popup"], big=True)  # the big card closes either way
                if was_big and self.layout._cards_stay():  # now it stands at its own spot
                    CardSpot.stamp(bp["popup"], beside_box=CardSpot.from_popup(bp["popup"]).stay_box)
                    survivors.append(self._make_baked_popup(bp["popup"], CARD_STAYS_SECONDS, fps or 30))

        return frame, survivors

    def _composite_layout_flowing(
        self, baked_popups: List[Dict], w: int, h: int, route_obstacles: Optional[np.ndarray], fps: Optional[float]
    ) -> None:
        """Caps the flow-through cards at the concurrency limit and lays out the ones that move."""
        max_flow = len(baked_popups) if self.layout._cards_stay() else tuning.MAX_CONCURRENT_FLOW_POPUPS
        flowing = [bp for bp in baked_popups if not bp["popup"]["data"].get("freeze_frame", False)]
        # [NOTE] [Animation] Already-visible cards (beside_box set) sort first so the concurrency cap slices them off last, keeping a shown popup from being evicted mid-display.
        flowing.sort(key=lambda b: (0 if known(CardSpot.from_popup(b["popup"]).beside_box) else 1,
                                    b["popup"].get("order", 0)))
        flowing_visible = flowing[:max_flow]
        for bp in flowing[max_flow:]:
            CardSpot.clear(bp["popup"], beside_box=True)
        for bp in flowing_visible:
            # A card with a fixed spot (_ov_layout_stay_cards) is never laid out again.
            if CardSpot.from_popup(bp["popup"]).fixed(bool(known(CardState.from_popup(bp["popup"]).big))):
                CardSpot.stamp(bp["popup"], beside_box=CardSpot.from_popup(bp["popup"]).stay_box)
        flowing_visible = [
            bp for bp in flowing_visible
            if not CardSpot.from_popup(bp["popup"]).fixed(bool(known(CardState.from_popup(bp["popup"]).big)))]
        if not flowing_visible:
            return
        card_w, card_h = self.layout.graphics.cards.beside_card_footprint(
            max(float(CardSpot.from_popup(bp["popup"]).card_scale) for bp in flowing_visible)
        )
        self.layout._layout_recap_popups(
            flowing_visible, w, h, card_w=card_w, card_h=card_h, route_obstacles=route_obstacles, fps=fps
        )

    def _composite_hud_popup(
        self, bp: Dict, baked_popups: List[Dict], w: int, h: int, route_obstacles: Optional[np.ndarray]
    ) -> Optional[Dict]:
        """The popup as drawn this frame, or None when it has no free spot."""
        hud_popup = bp["popup"].copy()
        if hud_popup["data"].get("freeze_frame", False):
            if CardState.from_popup(hud_popup).hud_corner is ABSENT:
                CardState.stamp(hud_popup, hud_corner="bottom_left")
        elif known(CardSpot.from_popup(hud_popup).beside_box):
            hud_popup = self.layout.walk_card_hud(
                bp["popup"], w, h, route_obstacles,
                lambda popup: self._active_card_boxes(baked_popups, exclude=popup),
                big=bool(known(CardState.from_popup(bp["popup"]).big)),
            )
        else:
            return None
        if not known(CardSpot.from_popup(hud_popup).beside_box):
            return hud_popup
        settled = CardSpot.from_popup(bp["popup"]).fixed(bool(known(CardState.from_popup(bp["popup"]).big)))
        bx, by = CardSpot.from_popup(hud_popup).beside_box
        if not settled:
            by = int(by + self._popup_slide_offset_y(bp))
        grow = 1.0 if settled else self._popup_enter_scale(bp)
        if grow < 0.999:
            base = float(CardSpot.from_popup(hud_popup).card_scale)
            full_w, full_h = self.layout.graphics.cards.beside_card_footprint(base)
            now_w, now_h = self.layout.graphics.cards.beside_card_footprint(base * grow)
            bx, by = int(bx + (full_w - now_w) / 2), int(by + (full_h - now_h) / 2)
            CardSpot.stamp(hud_popup, card_scale=base * grow)
        CardSpot.stamp(hud_popup, beside_box=(bx, by))
        return hud_popup

    _HIGHLIGHT_TIGHT_WIDTH_M = 300.0

    _HIGHLIGHT_WIDE_WIDTH_M = 1200.0

    def _fetch_highlight_image(
        self, lat: float, lng: float, output_size: Tuple[int, int],
        next_lat: Optional[float] = None, next_lon: Optional[float] = None,
    ) -> Optional[Tuple[str, Tuple[float, float, float, float]]]:
        try:
            from services.mapfetcher.mapfetcher import MapFetcher
            from services.mapfetcher.mapgeometry import (
                bbox_for_view, choose_route_focus_view, zoom_for_ground_width,
            )

            job_config = self._get_job_config()
            if not job_config:
                return None
            fetcher = MapFetcher(job_config=job_config)

            route_latlon = getattr(self, "_route_latlon_path", None)
            out_w, _out_h = output_size
            tight_zoom = zoom_for_ground_width(self._HIGHLIGHT_TIGHT_WIDTH_M, out_w)
            wide_zoom = zoom_for_ground_width(self._HIGHLIGHT_WIDE_WIDTH_M, out_w)
            if route_latlon:
                job_waypoints = job_config.get("waypoints") or []
                must_fit_latlon = [
                    (jw["lat"], jw.get("lng", jw.get("lon")))
                    for jw in job_waypoints
                    if jw.get("lat") is not None and jw.get("lng", jw.get("lon")) is not None
                ]
                center_lon, center_lat, zoom = choose_route_focus_view(
                    route_latlon, lat, lng, output_size,
                    min_zoom=wide_zoom, max_zoom=tight_zoom,
                    next_lat=next_lat, next_lon=next_lon,
                    must_fit_latlon=must_fit_latlon,
                )
                bbox = bbox_for_view(center_lon, center_lat, zoom, output_size)
            else:
                delta = 0.0015  # ~150-160m in latitude degrees either side
                bbox = {
                    "min_lat": lat - delta, "max_lat": lat + delta,
                    "min_lon": lng - delta, "max_lon": lng + delta,
                }
            out_path = str(self._out_dir() / "01_overview_highlight.png")
            path, extent, _size = fetcher.fetch_image(bbox, out_path, output_size)
            return path, extent
        except Exception as e:
            logger.warning(f"Highlight zoom-in image fetch failed, skipping: {e}")
            return None
