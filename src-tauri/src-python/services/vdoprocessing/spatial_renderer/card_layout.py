# Notes: .agents/pymap/services/vdoprocessing/spatial_renderer/card_layout.md
"""Where the overview's photo cards go (SpatialRenderer.layout)."""

from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from services import tuning
from services.logger.logger import setup_logger
from services.vdoprocessing.overview_settings import OverviewSettings
from services.vdoprocessing.storyboard import for_config as storyboard_for

from . import spotlight
from services.vdoprocessing.overview_model import (
    ABSENT, CardSpot, CardState, CardStyle, LeaderStyle, Place, PlaceTiming, known,
)
from .layout_geometry import (
    _recap_popups_angular_order,
    _recap_popups_clusters,
    _recap_popups_pin,
    _recap_popups_search_origin,
)
from .layout_spaces import (
    _BesideSpace,
    _RecapPopupsSpace,
)
from .pill_lattice import PillLattice
from .pill_slots import PillSlots
from functools import cached_property
from services.vdoprocessing.spatial_renderer.ring_layout import RingLayout

logger = setup_logger("SpatialRenderer")


class CardLayout:
    """Places photo cards round their pins; its pill lattice is `pills` over `slots`."""

    def __init__(self, graphics=None, pins=None, config: Optional[Dict] = None,
                 is_loop_route: Callable[[], bool] = lambda: False) -> None:
        self.graphics, self.pins, self.config = graphics, pins, config if config is not None else {}
        self._loop_route = is_loop_route
        self.slots = PillSlots(self)
        self.pills = PillLattice(self)
        self._spot_ctx = None  # (video, fps, w, h) while the overview animates; read by walk_card_hud
        self._spot_free = 0

    @cached_property
    def ring(self) -> RingLayout:
        return RingLayout(self)

    @property
    def _is_loop_route(self) -> bool:
        return self._loop_route()

    @staticmethod
    def _attach_stopby_groups(active_popups: List[Dict], pass_by: bool = False) -> None:
        host = None
        first_stopby_of_run = False
        for ap in active_popups:
            data = ap.get("data") or {}
            if data.get("is_skipped"):
                continue
            if pass_by and (data.get("inaccessible") or data.get("is_stopby")):
                continue
            if not data.get("is_stopby"):
                host = ap
                CardState.stamp(ap, stopby_group=[])
                first_stopby_of_run = True
                continue
            if host is not None and first_stopby_of_run and data.get("connect_to_route"):
                host = ap
                CardState.stamp(ap, stopby_group=[])
                first_stopby_of_run = False
                continue
            first_stopby_of_run = False
            if host is not None:
                if CardState.from_popup(host).stopby_group is ABSENT:
                    CardState.stamp(host, stopby_group=[])
                CardState.from_popup(host).stopby_group.append(ap)
                CardState.stamp(ap, stopby_host=host)

    @staticmethod
    def _wants_recap_card(popup: Dict) -> bool:
        data = popup.get("data") or {}
        return bool(data.get("popup_image") or data.get("is_stopby") or data.get("inaccessible"))

    def _recap_popup_set(self, active_popups: List[Dict], stop_popup: Optional[Dict]) -> List[Dict]:
        from services.vdoprocessing.route_inputs import returns_to

        cards = [ap for ap in active_popups if self._wants_recap_card(ap)]
        places = [ap.get("data") or {} for ap in cards]
        cards = [ap for i, ap in enumerate(cards) if returns_to(places, i) is None]
        if self._is_loop_route and stop_popup is not None:
            cards = [ap for ap in cards if ap is not stop_popup]
        return cards

    @staticmethod
    def _is_loose_stopby(popup: Dict) -> bool:
        data = popup.get("data") or {}
        return (
            (bool(data.get("is_stopby")) or bool(data.get("inaccessible")))
            and known(CardState.from_popup(popup).stopby_host) is None
        )

    def _nearest_lattice_slot(
        self,
        pin_x: float,
        pin_y: float,
        w: int,
        h: int,
        card_w: int,
        card_h: int,
        placed: List[Tuple[float, float, float, float]],
        reserved_boxes: Optional[List[Tuple[float, float, float, float]]] = None,
        route_obstacles: Optional[np.ndarray] = None,
    ) -> Optional[Tuple[float, float]]:
        obstacle_key = (
            None if route_obstacles is None or not len(route_obstacles)
            else (route_obstacles.shape, hash(route_obstacles.tobytes()))
        )
        key = (
            w, h, card_w, card_h,
            tuple(map(tuple, reserved_boxes or ())),
            obstacle_key,
        )
        cache = getattr(self, "_lattice_slot_cache", None)
        if cache is None:
            cache = self._lattice_slot_cache = {}
        if key not in cache:
            cache[key] = self.slots._recap_card_slots(
                w, h, card_w, card_h, reserved_boxes, route_obstacles
            )
        best, best_d2 = None, None
        for sx, sy in cache[key]:
            if any(
                sx < px2 and sx + card_w > px1 and sy < py2 and sy + card_h > py1
                for px1, py1, px2, py2 in placed
            ):
                continue
            d2 = (sx + card_w / 2 - pin_x) ** 2 + (sy + card_h / 2 - pin_y) ** 2
            if best_d2 is None or d2 < best_d2:
                best, best_d2 = (float(sx), float(sy)), d2
        return best

    def _layout_beside_popups(
        self,
        group: List[Dict],
        w: int,
        h: int,
        card_w: Optional[int] = None,
        card_h: Optional[int] = None,
        margin: int = 20,
        route_obstacles: Optional[np.ndarray] = None,
        max_radius: float = 260.0,
        reserved_boxes: Optional[List[Tuple[float, float, float, float]]] = None,
        fps: Optional[float] = None,
    ) -> None:
        if card_w is None or card_h is None:
            footprint_w, footprint_h = self.graphics.cards.beside_card_footprint()
            card_w = card_w if card_w is not None else footprint_w
            card_h = card_h if card_h is not None else footprint_h
        space = _BesideSpace(
            self.graphics.marker_radius, w, h, card_w, card_h, margin, max_radius,
            list(reserved_boxes or []), route_obstacles,
            getattr(self, "_layout_pin_obstacles", None),
        )
        lock_frames = (
            fps * tuning.POPUP_POSITION_LOCK_SECONDS if fps else 0
        )
        for bp in sorted(group, key=lambda b: b["popup"].get("order", 0)):
            popup = bp["popup"]

            existing_box = known(CardSpot.from_popup(popup).beside_box)
            total_frames = bp.get("total_frames")
            frames_left = bp.get("frames_left")
            pin_x, pin_y = Place.from_popup(popup).pin
            if (
                existing_box is not None
                and total_frames is not None
                and frames_left is not None
                and (total_frames - frames_left) < lock_frames
            ):
                space.reserve(pin_x, pin_y, *existing_box)
                continue

            spot = space.free_spot(pin_x, pin_y)
            if spot is None:
                spot = self._nearest_lattice_slot(
                    pin_x, pin_y, w, h, card_w, card_h, space.placed, reserved_boxes,
                    route_obstacles,
                )
            if spot is None:
                CardSpot.clear(popup, beside_box=True)
                continue
            box_x, box_y = spot
            CardSpot.stamp(popup, beside_box=(int(box_x), int(box_y)))
            space.reserve(pin_x, pin_y, box_x, box_y)

    def _place_cards_above_pins(
        self,
        cards: List[Dict],
        w: int,
        h: int,
        card_w: int,
        card_h: int,
        margin: int = 20,
        gap: int = 12,
    ) -> None:
        head_top = 2.5 * float(self.graphics.marker_radius) + 4.0
        placed: List[Tuple[float, float, float, float]] = []
        for card in cards:
            pin_x, pin_y = Place.from_popup(card).pin
            box_y = pin_y - head_top - gap - card_h
            box_x = max(margin, min(pin_x - card_w / 2, w - card_w - margin))
            fits = box_y >= margin and not any(
                box_x < px1 + gap and box_x + card_w > px0 - gap
                and box_y < py1 + gap and box_y + card_h > py0 - gap
                for (px0, py0, px1, py1) in placed
            )
            if fits:
                CardSpot.stamp(card, beside_box=(int(box_x), int(box_y)))
            box = known(CardSpot.from_popup(card).beside_box)
            if box is not None:
                placed.append((box[0], box[1], box[0] + card_w, box[1] + card_h))

    def _layout_recap_popups(
        self,
        group: List[Dict],
        w: int,
        h: int,
        card_w: Optional[int] = None,
        card_h: Optional[int] = None,
        margin: int = 20,
        reserved_boxes: Optional[List[Tuple[float, float, float, float]]] = None,
        route_obstacles: Optional[np.ndarray] = None,
        fps: Optional[float] = None,
    ) -> None:
        if card_w is None or card_h is None:
            footprint_w, footprint_h = self.graphics.cards.beside_card_footprint()
            card_w = card_w if card_w is not None else footprint_w
            card_h = card_h if card_h is not None else footprint_h

        placed: List[Tuple[float, float, float, float]] = list(reserved_boxes or [])
        space = _RecapPopupsSpace(
            w, h, card_w, card_h, margin,
            float(self.graphics.marker_radius), placed, route_obstacles,
        )
        hull_anchor_by_id, cluster_centroid_by_id = _recap_popups_clusters(
            group, self.graphics.marker_radius
        )
        ordered = _recap_popups_angular_order(group, w, h)

        locked_ids = set()
        for bp in ordered:
            if known(CardSpot.from_popup(bp["popup"]).beside_box) is not None:
                locked_ids.add(id(bp))
                space.reserve(bp["popup"], hull_anchor_by_id.get(id(bp["popup"])))

        for bp in ordered:
            if id(bp) in locked_ids:
                continue
            popup = bp["popup"]
            pin_x, pin_y = _recap_popups_pin(popup)
            via = hull_anchor_by_id.get(id(popup))

            search_origin = None
            if via is not None:
                search_origin = _recap_popups_search_origin(
                    via, cluster_centroid_by_id[id(popup)], self.graphics.marker_radius
                )
            spot = space.free_spot(pin_x, pin_y, origin=search_origin, via=via)
            LeaderStyle.stamp(popup, leader_via=via)
            if spot is None:
                CardSpot.clear(popup, beside_box=True)
                continue
            box_x, box_y = spot
            CardSpot.stamp(popup, beside_box=(int(box_x), int(box_y)))
            space.reserve(popup, via)

    # --- Pill badge layout (the finale's, and a recap whose storyboard keeps no cards up) ---
    _RECAP_CARD_MARGIN = 16

    _RECAP_CARD_GAP = 24

    _RECAP_CARD_OBSTACLE_PAD = 10

    @staticmethod
    def _clutter_cost(background: np.ndarray, slots, card_w: int, card_h: int) -> np.ndarray:
        step = 8
        small = cv2.resize(
            background, (max(1, background.shape[1] // step), max(1, background.shape[0] // step)),
            interpolation=cv2.INTER_AREA,
        )
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
        busy = np.abs(gray - cv2.blur(gray, (3, 3)))
        integral = cv2.integral(busy)
        sh, sw = busy.shape

        def mean_over(x: int, y: int) -> float:
            x0, y0 = max(0, x // step), max(0, y // step)
            x1, y1 = min(sw, (x + card_w) // step + 1), min(sh, (y + card_h) // step + 1)
            if x1 <= x0 or y1 <= y0:
                return 0.0
            total = (
                integral[y1, x1] - integral[y0, x1] - integral[y1, x0] + integral[y0, x0]
            )
            return float(total) / ((x1 - x0) * (y1 - y0))

        scores = np.array([mean_over(x, y) for x, y in slots], dtype=float)
        top = float(scores.max()) if len(scores) else 0.0
        return scores / top if top > 0 else scores

    # --- Cards that stay up: a ring around each pin ----------------------
    _RING_ANGLE_STEPS = 24  # directions tried around a pin, 15 degrees apart

    _RING_STEP_PX = 26  # how far each ring sits beyond the one inside it

    _RING_PIN_GAP = 10  # between a pin's own marker and the card resting against it

    _RING_CELL_PX = 8  # the occupancy grid's resolution

    _RING_UP_PX = 160.0  # extra distance charged for a spot straight above its pin

    def _recap_cards(self, active_popups: List[Dict]) -> List[Dict]:
        """The recap's cards where cards stay: each one with a fixed spot, ready to draw as the walk drew it."""
        return [self.walk_card_hud(ap, 0, 0, None, None) for ap in active_popups
                if known(CardSpot.from_popup(ap).stay_box)]

    def _cards_stay(self) -> bool:
        """Walk the route (settings.overview_cards_stay, on by default): each stop's card stays up once shown."""
        return storyboard_for(self.config).cards_stay and OverviewSettings(self.config).cards_stay_switch

    def walk_card_hud(
        self,
        popup: Dict,
        w: int,
        h: int,
        route_obstacles: Optional[np.ndarray],
        taken_boxes,
        big: bool = False,
    ) -> Dict:
        hud = popup.copy()
        CardStyle.clear(hud, is_pill_badge=True, suppress_leader_line=True)
        LeaderStyle.clear(hud, leader_from=True, leader_via=True)
        CardState.stamp(hud, hud_corner=None)
        LeaderStyle.stamp(hud, draw_leader_line=True)
        if known(CardSpot.from_popup(popup).stay_box) and not big:
            CardSpot.from_popup(popup).as_beside().apply(hud, force=("beside_box", "card_scale"))
            CardState.stamp(hud, leg_card=False)  # a card that stays shows its photo
        if known(CardStyle.from_popup(popup).named_card) and not big:
            CardStyle.stamp(hud, spot_label=True)
        if big:
            CardStyle.clear(hud, card_badge=True)
        elif known(CardState.from_popup(popup).spot_center) and getattr(self, "_spot_ctx", None):
            reached = known(CardState.from_popup(popup).spot_from, known(PlaceTiming.from_popup(popup).pop_frame))
            if reached is None:
                return hud
            video, fps, frame_w, frame_h = self._spot_ctx
            if popup.get("spot_turn") is None:
                free = self.__dict__.get("_spot_free", 0)
                start = max(reached, free)
                seconds = tuning.SPOTLIGHT_MIN_SECONDS if free > reached else tuning.SPOTLIGHT_SECONDS
                popup["spot_turn"] = (start, start + int(seconds * fps))
                self._spot_free = popup["spot_turn"][1]
            start, end = popup["spot_turn"]
            if video.frames_written < start:
                hud["waiting"] = True
                return hud
            u = spotlight.smoothstep(spotlight.phase((video.frames_written - start) / fps, 0.0, (end - start) / fps))
            if video.frames_written < end:  # never 0: it first appears already growing
                hud = spotlight.grown_hud(
                    self.graphics, hud, max(0.01, u), CardState.from_popup(popup).spot_center, frame_w, frame_h)
        return hud
