"""The overview's opening: the intro cards before the walk starts."""

from typing import Dict, List, Optional
import numpy as np
from services import tuning
from services.vdoprocessing.overview_model import (
    CardSpot, CardState, CardStyle, LeaderStyle, known,
)
from .overview_timing import (
    intro_card_hold_frames,
)
from services.vdoprocessing.spatial_renderer.overview_plan import (_INTRO_CLEAN_HOLD_FRACTION_OF_FREEZE, _IntroCards, _intro_freeze_seconds, _spots_decided, _standing_cards)


class OverviewIntro:
    """The overview's opening: the intro cards before the walk starts."""

    def __init__(self, owner) -> None:
        self.owner = owner

    def _ov_make_intro_cards(
        self, start_popup: Dict, stop_popup: Optional[Dict], w: int, h: int, route_obstacle_arr: np.ndarray
    ) -> List[Dict]:
        """The start (and, with a photo, the stop) preview cards, laid out beside their own pins and moved above
        them where there is room."""
        if _spots_decided(start_popup):  # the cards stand where they stay, at the video's one size
            return [self.owner.renderer.layout.walk_card_hud(p, 0, 0, None, None) for p in _standing_cards(start_popup, stop_popup)]
        intro_card_scale = self.owner.settings.intro_card_scale
        footprint_w, footprint_h = self.owner.renderer.graphics.cards.beside_card_footprint(intro_card_scale)

        def _make_intro_card(popup: Dict) -> Dict:
            card = popup.copy()
            card["data"] = popup["data"].copy()
            CardSpot.stamp(card, card_scale=intro_card_scale)
            # card_scale alone grew the caption with the photo; scaled back down independently.
            CardStyle.stamp(card, label_font_scale=self.owner.settings.intro_label_font_scale)
            return card

        temp_sp = _make_intro_card(start_popup)
        # A loop route's "E" is the same place as "S": a second preview would only duplicate the start's photo.
        temp_ep = (
            _make_intro_card(stop_popup)
            if stop_popup
            and stop_popup["data"].get("popup_image")
            and not self.owner.renderer._is_loop_route
            else None
        )
        intro_cards = [temp_sp] + ([temp_ep] if temp_ep else [])
        # Laid out together so they can't overlap, with a wide search radius (the default ~260px settled on spots
        # overlapping another pin: there is no "stay near the traveler" need on this one-off intro).
        self.owner.renderer.layout._layout_recap_popups(
            [{"popup": c, "frames_left": 1} for c in intro_cards], w, h,
            card_w=footprint_w, card_h=footprint_h,
            route_obstacles=route_obstacle_arr)
        self.owner.renderer.layout._place_cards_above_pins(intro_cards, w, h, footprint_w, footprint_h)
        for c in intro_cards:
            CardState.stamp(c, hud_corner=None)
            LeaderStyle.stamp(c, draw_leader_line=True)
        return intro_cards

    def _ov_draw_intro_cards(self, base: np.ndarray, alpha: float, intro: _IntroCards) -> np.ndarray:
        """Line, then pin, then card (as waypoints.py's leg intro), so each leader line sits BEHIND every pin."""
        out = base
        for c in intro.cards:
            out = self.owner.renderer.graphics.cards.render_popup_box(out, c, alpha=alpha, line_only=True)
        for wp in intro.active_popups:
            self.owner.renderer.pins.draw(out, wp, intro.n_points)
        for c in intro.cards:
            out = self.owner.renderer.graphics.cards.render_popup_box(out, c, alpha=alpha, skip_line=True)
        return out

    def _ov_write_slide_frame(
        self, video, base: np.ndarray, alpha: float, frames_left: int, bounce_frames: int, intro: _IntroCards
    ) -> None:
        """One frame of the intro cards sliding (_popup_slide_offset_y, as every other card) while they fade."""
        slide = self.owner.renderer.stage._popup_slide_offset_y(
            {"total_frames": bounce_frames, "frames_left": frames_left, "fade_frames": bounce_frames}
        )
        for c, box in zip(intro.cards, intro.base_boxes):
            if box and not known(CardSpot.from_popup(c).stay_box):  # a card with a fixed spot only fades
                CardSpot.stamp(c, beside_box=(box[0], int(box[1] + slide)))
        video.write(self.owner.renderer.walk_animation._apply_hud(self._ov_draw_intro_cards(base, alpha, intro)))

    def _ov_play_intro(
        self, video, intro_frame: np.ndarray, active_popups: List[Dict], start_popup: Dict,
        stop_popup: Optional[Dict], n_points: int, route_obstacle_arr: np.ndarray, w: int, h: int, fps: int,
        preview_recap_only: bool,
    ) -> np.ndarray:
        """The intro beats: the map and every pin alone, then the start/stop cards. Returns the frame the walk picks
        up from: with cards that stay, the cards faded in at their spots; otherwise they slide in, hold and slide
        out onto the clean map. The intro always shows plain pip cards: "fullscreen" is only honored by the
        end-of-video zoom (_render_ending_highlight)."""
        intro_freeze_sec = _intro_freeze_seconds(start_popup)
        intro_cards = self._ov_make_intro_cards(start_popup, stop_popup, w, h, route_obstacle_arr)
        start_popup["data"]["triggered"] = True
        # Pin drawing keys off "arrived" (set the instant a waypoint is reached), not "triggered" (which for other
        # waypoints only flips after the popup clears the min-trigger-gap cooldown): the start is reached from
        # frame one. stop_popup is left untouched: temp_ep is only a preview COPY.
        start_popup["data"]["arrived"] = True
        # Every marker up front, so the whole route's stops are visible before the animation begins.
        for wp in active_popups:
            self.owner.renderer.pins.draw(intro_frame, wp, n_points)
        clean_frame = intro_frame
        # Clean beat first, so the video opens on the route itself rather than cutting straight to a photo.
        clean_hold_sec = min(
            intro_freeze_sec * _INTRO_CLEAN_HOLD_FRACTION_OF_FREEZE,
            self.owner.settings.timing("intro_clean_hold_seconds"),
        )
        if not preview_recap_only:
            for _ in range(int(clean_hold_sec * fps)):
                video.write(self.owner.renderer.walk_animation._apply_hud(clean_frame))

        intro = _IntroCards(intro_cards, [known(CardSpot.from_popup(c).beside_box) for c in intro_cards],
                            active_popups, n_points)
        bounce_frames = max(1, int(tuning.POPUP_FADE_SECONDS * fps))
        for i in range(bounce_frames):
            # Straight 0->1 ramp: this entrance never fades back out, and finishes with the slide at the last frame.
            self._ov_write_slide_frame(
                video, intro_frame, min(1.0, (i + 1) / bounce_frames), bounce_frames - i, bounce_frames, intro
            )
        for c, box in zip(intro.cards, intro.base_boxes):
            if box:
                CardSpot.stamp(c, beside_box=box)
        intro_frame = self._ov_draw_intro_cards(intro_frame, 1.0, intro)
        remaining_frames = intro_card_hold_frames(
            intro_freeze_sec, clean_hold_sec, bounce_frames, fps,
            start_cue_sec=self.owner.settings.cue_seconds.get("start"),
        )
        for _ in range(remaining_frames):
            video.write(self.owner.renderer.walk_animation._apply_hud(intro_frame))
        if self.owner.renderer.layout._cards_stay() and _spots_decided(start_popup):
            self.owner.renderer.last_frame = intro_frame
            return intro_frame
        # Mirror of the entrance, so the cards don't cut straight to "traveler moving".
        if not preview_recap_only:
            for i in range(bounce_frames):
                self._ov_write_slide_frame(
                    video, clean_frame, max(0.0, 1.0 - (i + 1) / bounce_frames), i + 1, bounce_frames, intro
                )
        # No zoom at the very start: the only zoom-toward-the-start beat is the one at the END (_render_ending_highlight).
        self.owner.renderer.last_frame = clean_frame
        return clean_frame
