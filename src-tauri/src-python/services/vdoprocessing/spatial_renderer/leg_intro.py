# Notes: .agents/pymap/services/vdoprocessing/spatial_renderer/leg_intro.md
"""A 2D leg's opening: the wide view, its cards and summary."""

from typing import Dict, List
import cv2
import numpy as np
from services.vdoprocessing.vdoexporter import VideoExporter
from services import tuning
from services.vdoprocessing.overview_model import CardState, LeaderStyle
from services.vdoprocessing.spatial_renderer.leg_parts import (_IntroCard, _LegPlayback, _LegScene, _LegTiming, _ROUTE_OBSTACLE_MAX_POINTS)


class LegIntro:
    """A 2D leg's opening: the wide view, its cards and summary."""

    def __init__(self, owner) -> None:
        self.owner = owner

    def _play_leg_wide_intro(
        self, video: VideoExporter, res_data: Dict, current_bg: np.ndarray, fps: int
    ) -> None:
        wide_path = res_data.get("wide_img_path")
        if not wide_path:
            return
        wide_bg = self.owner.renderer.graphics.read_image_safe(str(wide_path))
        if wide_bg is None:
            return
        if wide_bg.shape[:2] != current_bg.shape[:2]:
            wide_bg = cv2.resize(wide_bg, (current_bg.shape[1], current_bg.shape[0]))

        hold_frames = max(1, int(tuning.RESIDENTIAL_WIDE_HOLD_SECONDS * fps))
        zoom_frames = max(1, int(tuning.RESIDENTIAL_WIDE_ZOOM_SECONDS * fps))
        for _ in range(hold_frames):
            video.write(wide_bg)
        for frame_i in range(zoom_frames):
            t = self.owner._ease_in_out(frame_i / max(1, zoom_frames - 1))
            blended = cv2.addWeighted(wide_bg, 1.0 - t, current_bg, t, 0.0)
            video.write(blended)
        self.owner.renderer.last_frame = current_bg

    def _intro_popup_cards(self, scene: _LegScene) -> List[Dict]:
        cards = []
        for wp, wp_color in ((scene.start_wp, scene.start_pin[1]), (scene.end_wp, scene.end_pin[1])):
            if wp["data"].get("popup_image"):
                card = dict(wp)
                CardState.stamp(card, hud_corner=None)
                LeaderStyle.stamp(card, draw_leader_line=True)
                # Card border matches this waypoint's own pin color (S=green, E=red, stop-by=brown, etc).
                LeaderStyle.stamp(card, border_color=wp_color or self.owner.renderer.graphics.marker_color)
                cards.append(card)
        return cards

    def _layout_intro_cards(self, scene: _LegScene, popup_cards: List[Dict]) -> None:
        """Places the cards with the overview's collision-avoiding search so they stay off the route and the pins."""
        route_obstacle_arr = None
        if len(scene.res_smooth_path) > 1:
            route_obstacle_arr = np.asarray(scene.res_smooth_path, dtype=float)
            if len(route_obstacle_arr) > _ROUTE_OBSTACLE_MAX_POINTS:
                step = max(1, len(route_obstacle_arr) // _ROUTE_OBSTACLE_MAX_POINTS)
                route_obstacle_arr = route_obstacle_arr[::step]
        # A card just above a waypoint would sit on the pin (drawn upward from its anchor), so pins count too.
        pin_obstacles = self.owner.renderer.pins.obstacle_points([*scene.mid_marker_pins, scene.start_wp, scene.end_wp])
        if len(pin_obstacles):
            route_obstacle_arr = (
                pin_obstacles if route_obstacle_arr is None else np.vstack([route_obstacle_arr, pin_obstacles])
            )
        footprint_w, footprint_h = self.owner.renderer.graphics.cards.beside_card_footprint()
        self.owner.renderer.layout._layout_beside_popups(
            [{"popup": c, "frames_left": 1} for c in popup_cards], scene.w, scene.h,
            card_w=footprint_w, card_h=footprint_h,
            route_obstacles=route_obstacle_arr,
            max_radius=float(max(scene.w, scene.h)),
        )

    def _play_intro_popups(
        self, pb: _LegPlayback, scene: _LegScene, route_preview_frame: np.ndarray, freeze: float,
    ) -> np.ndarray:
        intro_frame = route_preview_frame.copy()
        popup_cards = self._intro_popup_cards(scene)
        if popup_cards:
            self._layout_intro_cards(scene, popup_cards)
        # Line, then pin, then card, so each leader line sits behind both its pin and its card.
        for popup_card in popup_cards:
            intro_frame = self.owner.renderer.graphics.cards.render_popup_box(intro_frame, popup_card, line_only=True)
        self.owner.renderer.pins.draw(intro_frame, scene.start_wp, scene.total_wp)
        self.owner.renderer.pins.draw(intro_frame, scene.end_wp, scene.total_wp)
        for popup_card in popup_cards:
            intro_frame = self.owner.renderer.graphics.cards.render_popup_box(intro_frame, popup_card, skip_line=True)
        for _ in range(int(freeze * pb.fps)):
            pb.video.write(intro_frame)
        self.owner.renderer.last_frame = intro_frame
        return intro_frame

    def _play_intro_summary(
        self, pb: _LegPlayback, scene: _LegScene, route_preview_frame: np.ndarray, timing: _LegTiming,
    ) -> _IntroCard:
        card = self.owner._leg_summary_card(scene.res_data, pb.real_duration, scene.res_mode)
        self.owner._play_leg_summary_card(
            pb.video, route_preview_frame, card, pb.fps, pb.fade_sec, pb.clip_hold_sec,
            margin=self.owner._LEG_CARD_MARGIN_PX, margin_y=self.owner._LEG_CARD_MARGIN_BOTTOM_PX, play_exit=False, play_hold=False,
        )
        self.owner.renderer.last_frame = route_preview_frame
        return _IntroCard(
            card, timing.total_frames, max(1, int(pb.fade_sec * pb.fps)),
            card.shape[0] + self.owner._CARD_SLIDE_MARGIN_PX,
        )

    def _composite_intro_card(self, frame: np.ndarray, current_frame: int, ic: _IntroCard) -> np.ndarray:
        """Intro card hold, then exit, over the real animation frames."""
        if ic.card is None or current_frame >= ic.hold_frames + ic.exit_frames:
            return frame
        if current_frame < ic.hold_frames:
            alpha, slide = 1.0, 0.0
        else:
            t = (current_frame - ic.hold_frames + 1) / ic.exit_frames
            eased = 1 - (1 - t) ** 3
            alpha, slide = 1.0 - t, ic.slide_distance * eased
        return self.owner.renderer.graphics.summary.composite_card_on_frame(
            frame, ic.card, alpha=alpha, margin=self.owner._LEG_CARD_MARGIN_PX, margin_y=self.owner._LEG_CARD_MARGIN_BOTTOM_PX,
            slide_offset_y=slide,
        )
