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

    # Leader lines in the recap are drawn thicker than the default 2px — a
    # hairline is easy to lose against a busy map with this many cards up.
    _RECAP_LEADER_WIDTH = 3

    # How far the map behind the recap is faded toward white (see plain_recap_plate).
    _RECAP_MAP_FADE = 0.45

    def plain_recap_plate(self, background: np.ndarray, path, modes=None) -> np.ndarray:
        """The map the recap's badges sit on: the tiles faded back toward white, with the route
        drawn on top at full strength. The recap is a page of badges, not a map to read — faded,
        the tiles' greys and place names drop away and a badge can sit against its own stop
        without burying anything that mattered, while the route it is a recap OF still carries.

        Built from the background BEFORE the route goes on, rather than fading the finished
        plate: fading that took the route with it, and holding a band around the route out of
        the fade just restored a ribbon of unfaded sea around it."""
        # the walk's named cards stay where they stood, on the same map: whitening it read as a different frame
        fade = 0.0 if getattr(self.layout.graphics.cards, "name_inside", False) else self._RECAP_MAP_FADE
        plain = cv2.addWeighted(background, 1.0 - fade, np.full_like(background, 255), fade, 0.0)
        if path is not None and len(path) > 1:
            # Plain (x, y) tuples: draw_path's own _mode_segments tests each point for
            # truthiness, which a numpy row raises on.
            self.layout.graphics.draw.draw_path(plain, [(int(p[0]), int(p[1])) for p in path], modes)
        return plain

    def _render_recap_frame(
        self,
        base_frame: np.ndarray,
        active_popups: List[Dict],
        group_popups: Optional[List[Dict]] = None,
    ) -> np.ndarray:
        """End-of-video recap: every waypoint with a photo gets its popup
        card, each with a leader line back to its own pin — start and end
        (see pins.draw's "S"/"E" pins) treated the same as every other
        waypoint, no special fixed corner or enlarged card. Replaces just
        showing the LAST waypoint's card alone in a fixed HUD corner
        through the whole summary.

        Purely a draw pass: where each card sits, how big it is and what
        color its line is were all decided once by _layout_recap_cards,
        which the caller runs over the WHOLE set before the first frame.

        `group_popups` (a caller-chosen subset — see
        _render_recap_and_summary's progressive reveal) restricts which
        popups get a CARD drawn this frame; `active_popups` below still
        draws EVERY pin regardless, so the whole route's stops stay
        visible even before their own card has appeared."""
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
            # A near-pin cluster shares one leader line (see
            # _layout_recap_cards) — every member but the cluster's own
            # representative is marked "suppress_leader_line" there.
            LeaderStyle.stamp(hud_popup, draw_leader_line=not CardStyle.from_popup(ap).suppress_leader_line)
            # By recap time every waypoint has "arrived", which collapses
            # pins.label_and_color down to two flat colors (one shared by
            # every numbered stop, one by every stop-by landmark), so
            # matching each line to its own pin's color would leave most
            # of them identical. _layout_recap_cards hands out a distinct
            # palette color per card instead, which is
            # what makes an individual line followable back to its card.
            line_color = known(BadgeStyle.from_popup(ap).recap_line_color) or self.layout.graphics.marker_color
            LeaderStyle.stamp(hud_popup, leader_line_color=line_color, leader_line_width=self._RECAP_LEADER_WIDTH)
            # Override the card's own border_color (set once, early in
            # render_overview's setup, back when no waypoint had "arrived"
            # yet — see pins.color) with this SAME color the line uses, so
            # each card visually matches the line leading to it. NOT for a
            # pill badge: border_color is the colour of its number circle,
            # and the walk already showed that badge — in its own pin's
            # colour — long before the recap, so recolouring it here makes
            # the same badge change colour as the recap opens. Its line
            # still gets the palette colour, which is what has to be
            # distinct.
            if not CardStyle.from_popup(ap).is_pill_badge:
                LeaderStyle.stamp(hud_popup, border_color=line_color)
            hud_popups.append(hud_popup)

        # Three passes — every line, then every pin, then every card —
        # rather than each card's line+box together in one pass per
        # popup: with several cards on screen at once, a later popup's
        # line drawn together with its own card would otherwise land on
        # top of an earlier popup's already-drawn card (or pin) whenever
        # it happened to cross it. This guarantees every line sits behind
        # every pin AND every card, regardless of draw order — the pins
        # are already baked into `recap_frame` from the main animation
        # loop, so without redrawing them here on top of the lines, a
        # line whose path crosses near a DIFFERENT waypoint's pin would
        # visually run right through/over it.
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

    # Target fade in/out duration for a popup, in seconds — kept within a
    # 1-3s window so it reads as a deliberate soft transition rather than
    # either an abrupt snap or a slow dissolve. Still capped per-popup (see
    # _make_baked_popup) to at most 25% of that popup's OWN display time on
    # each end (was 40% — for a short leg, fading in and out ate up to 80%
    # of its total display time, leaving the card looking half-transparent
    # for most of a quick, closely-spaced-waypoint stretch), so a short leg
    # still gets a solid, mostly-opaque hold rather than being dominated by
    # the fade.
    _POPUP_FADE_SECONDS = tuning.POPUP_FADE_SECONDS

    @classmethod
    def _make_baked_popup(
        cls, popup: Dict, display_seconds: float, fps: int,
        min_hold_seconds: float = 0.0, min_display_seconds: Optional[float] = None,
    ) -> Dict:
        """A baked_popups entry: `popup` is the waypoint dict itself (later
        copied and handed to render_popup_box); the rest is bookkeeping for
        _composite_baked_popups. `total_frames` is fixed at creation and,
        together with `fade_frames`, defines the fade envelope (see
        _popup_fade_alpha); `frames_left` counts down as it's actually
        shown."""
        # Floored at POPUP_MIN_DISPLAY_SECONDS: this is the single point
        # every popup's display duration passes through on its way to
        # frames, so enforcing the minimum here covers every caller.
        # `min_display_seconds`: an explicit override for a caller that
        # deliberately wants a shorter floor than the global default (e.g.
        # a stop-by batch card, tuning.STOPBY_BATCH_SECONDS - several of
        # these play back to back, so the usual "long enough to read one
        # name" floor stacks into a much longer freeze than intended; see
        # _play_stopby_batch). Falls back to POPUP_MIN_DISPLAY_SECONDS.
        # `min_hold_seconds`: fully shown at least this long between its
        # fades - for a card that stays up while the walker moves on
        # (tuning.OVERVIEW_POPUP_MIN_HOLD_SECONDS). Not for a card played
        # over a frozen map: that would lengthen the freeze itself.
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
        """The `fade_frames` window (in frames) for a baked popup: the
        explicit value set at creation (see _make_baked_popup) when
        present, else a default of 1/5 of its total display duration —
        shared by _popup_fade_alpha and _popup_slide_offset_y, which both
        ramp their own envelope over exactly this same window so the fade
        and the slide finish together."""
        return bp.get("fade_frames") or max(1, bp.get("total_frames", 1) // 5)

    @classmethod
    def _popup_fade_alpha(cls, bp: Dict) -> float:
        """Fade envelope (0-1) for a baked popup at its current countdown
        position — ramps up over its first `fade_frames` and back down
        over its last, full opacity in between."""
        fade_frames = cls._popup_fade_frames(bp)
        elapsed = bp.get("total_frames", bp["frames_left"]) - bp["frames_left"]
        alpha_in = min(1.0, elapsed / fade_frames)
        alpha_out = min(1.0, bp["frames_left"] / fade_frames)
        t = max(0.0, min(alpha_in, alpha_out))
        return t * t * (3 - 2 * t)  # smoothstep: eases in and out, no linear snap at either end

    # A card grows from this fraction of its size as it fades in (and shrinks
    # back toward it as it fades out), about its centre - a soft pop rather
    # than a flat cross-fade.
    _POPUP_ENTER_SCALE = 0.88

    @classmethod
    def _popup_enter_scale(cls, bp: Dict) -> float:
        """Size factor for a baked popup's card at its current countdown
        position: ease-out cubic from _POPUP_ENTER_SCALE to 1 over its fade-in,
        back down over its fade-out, 1 in between."""
        fade_frames = cls._popup_fade_frames(bp)
        elapsed = bp.get("total_frames", bp["frames_left"]) - bp["frames_left"]
        t = max(0.0, min(1.0, elapsed / fade_frames, bp["frames_left"] / fade_frames))
        eased = 1 - (1 - t) ** 3
        return cls._POPUP_ENTER_SCALE + (1 - cls._POPUP_ENTER_SCALE) * eased

    # How far below its final resting spot a popup card starts before
    # sliding up into place (and how far it slides back down when it's
    # dismissed), in pixels — a fixed distance (not proportional to card
    # size) so the slide reads the same regardless of how big any
    # particular card is.
    _POPUP_SLIDE_DISTANCE_PX = 40

    @classmethod
    def _popup_slide_offset_y(cls, bp: Dict) -> float:
        """Downward Y offset (pixels) for a baked popup's card at its
        current position in its lifecycle: eases DOWN from
        _POPUP_SLIDE_DISTANCE_PX to 0 while entering (so it slides UP into
        its real spot as it fades in), sits at exactly 0 for the rest of
        its display, then eases back UP from 0 to
        _POPUP_SLIDE_DISTANCE_PX while leaving (so it slides back DOWN —
        "archived" away — as it fades out), over the same `fade_frames`
        window _popup_fade_alpha ramps opacity over on each end, so each
        slide finishes right as its matching fade does. Ease-out cubic on
        both ends — no overshoot, just a smooth glide, not a bounce."""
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
        """The on-screen rectangles of every baked popup that currently has
        a leader-lined card placed — for handing to a layout call that is
        only positioning ONE new card (see overview_animation.py's
        trigger-time placement).

        Without this, a card laid out on its own has an empty `placed`
        list and so happily lands exactly where an already-visible card
        sits: two waypoints close together on the same side of the frame
        seed their search from nearly the same point and both get clamped
        into the same corner, and since a freshly placed card is then
        pinned there for tuning.POPUP_POSITION_LOCK_SECONDS, the
        per-frame full layout in _composite_baked_popups cannot pull
        them apart either — they simply sit stacked on top of each other
        for the whole lock window."""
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
        """Draws every currently-active popup (flow-through or lingering
        frozen) onto `frame` for this one frame, fading each in/out per
        _popup_fade_alpha, and returns (frame, survivors) — the entries
        whose countdown hasn't run out and haven't given up waiting.

        Flow-through cards (no freeze_frame) are capped to
        MAX_CONCURRENT_FLOW_POPUPS competing for layout space at once —
        oldest-triggered first, and already-visible ones keep priority
        over any new arrival so a shown popup is never evicted early — see
        _layout_beside_popups for how each one's position is found. Frozen
        ones always draw, in their fixed HUD corner, uncapped.

        Leader-lined (beside_box) cards are drawn line-first, then every
        already-triggered pin in `active_popups` is redrawn on top, then
        the cards themselves — same three-pass ordering as the recap and
        the per-leg intro — so a card's own leader line (or one it merely
        crosses on its way to a differently-placed pin) never renders on
        top of any pin. `active_popups` is optional only so callers that
        never have leader-lined cards (none currently) don't need to pass
        it; every real caller does."""
        self._composite_layout_flowing(baked_popups, w, h, route_obstacles, fps)

        hud_popups: List[Optional[Dict]] = [
            self._composite_hud_popup(bp, baked_popups, w, h, route_obstacles) for bp in baked_popups
        ]
        any_leader_line = False
        for i, bp in enumerate(baked_popups):
            hud_popup = hud_popups[i]
            if hud_popup is not None and known(LeaderStyle.from_popup(hud_popup).draw_leader_line):
                any_leader_line = True
                frame = self.layout.graphics.cards.render_popup_box(
                    frame, hud_popup, alpha=self._popup_fade_alpha(bp), line_only=True
                )

        # Pins were already drawn once this frame, before this function
        # ran (see overview_animation.py) — only worth redrawing them here
        # (on top of the line(s) just drawn above) when there's actually a
        # leader line that could have crossed one; skip the redundant
        # redraw on every other frame.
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
                    skip_line=bool(known(LeaderStyle.from_popup(hud_popup).draw_leader_line)),
                )

            # A popup's countdown only ticks while it's actually being
            # shown — one sitting out this frame (no free spot/no
            # concurrency slot) doesn't burn its display time invisibly
            # and get cut short once it does get a slot.
            if drawn:
                bp["frames_left"] -= 1

            # Every waypoint the traveler actually reached must eventually
            # be shown: a popup only leaves the survivors list once it has
            # been displayed for its own full duration (frames_left only
            # decrements while drawn, so a still-waiting popup can't run out).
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
        # Room for the biggest card drawn (a "map" overview's stop card is OVERVIEW_MAP_CARD_SCALE), not the
        # default size: a spot clear of the route for a small card was covered by the big one.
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
        # Slide-up: a leader-lined card eases up into its real spot
        # from slightly below as it fades in, rather than just fading
        # in place — see _popup_slide_offset_y. Only for leader-lined
        # (beside_box) cards; a fixed-HUD-corner freeze_frame card has
        # no "below its real spot" that would read as a slide. NOT for
        # a card that stays (stay_box, the walk's own): it is wired to
        # its pin by a leader line that would have to sweep along with
        # it, and a line swinging into place every time the walker
        # passes a stop is the one thing on this map that should hold
        # still. Those cards simply fade in where they belong.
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

    # Bounds for the highlight's close-up: a plain fixed ~300m-across crop
    # (this used to be the ONLY option) is the tightest the search may go;
    # roughly 4x that across is the widest it'll pull back to in order to
    # keep the route through the point in shot. Anything wider than that
    # stops reading as a "close-up" at all.
    _HIGHLIGHT_TIGHT_WIDTH_M = 300.0

    _HIGHLIGHT_WIDE_WIDTH_M = 1200.0

    def _fetch_highlight_image(
        self, lat: float, lng: float, output_size: Tuple[int, int],
        next_lat: Optional[float] = None, next_lon: Optional[float] = None,
    ) -> Optional[Tuple[str, Tuple[float, float, float, float]]]:
        """Fetches a fresh, higher-zoom map image centered on one lat/lng
        for the end-of-video "zoom into this place" highlight — framed by
        choose_route_focus_view so the shot shows as much of the route
        running through this point as it can, rather than a fixed ~300m
        crop that happens to catch the line or happens to cut it off
        depending on where the point sits relative to it.

        Returns (path, extent) so the caller can still project the same
        lat/lng onto this new image's pixels (for the marker/popup), or
        None (rather than raising) on any failure — a tile-download hiccup
        here shouldn't take down a render that's otherwise already
        finished."""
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
