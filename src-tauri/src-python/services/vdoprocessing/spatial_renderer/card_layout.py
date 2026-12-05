"""Where the overview's photo cards go (SpatialRenderer.layout)."""

import math
from functools import partial
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment

from services import tuning
from services.logger.logger import setup_logger
from services.vdoprocessing.overview_settings import OverviewSettings
from services.vdoprocessing.storyboard import for_config as storyboard_for

from . import spotlight
from .card_spots import place_cards
from services.vdoprocessing.overview_model import (
    ABSENT, BadgeStyle, CardSpot, CardState, CardStyle, LeaderStyle, Place, PlaceTiming, known,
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

    @property
    def _is_loop_route(self) -> bool:
        return self._loop_route()

    @staticmethod
    def _attach_stopby_groups(active_popups: List[Dict], pass_by: bool = False) -> None:
        """Works out which stop-by waypoints are shown as part of which
        stop, stamping "stopby_group" on each host and "stopby_host" on
        each stop-by it owns.

        A whole run of consecutive stop-bys — connected or not
        (job_config's `connectToRoute`, reaching us as
        data["connect_to_route"] — see render_step.py) — plays as ONE
        continuous stop: the video stays frozen, showing each stop-by's
        own card in turn (see _play_stopby_batch), all the way through
        the run and not resuming the traveling animation again until it
        reaches the next REAL (non-stop-by) waypoint.

        WHERE that stop freezes depends on whether the run has a
        connected member:

        * If the run's FIRST stop-by is connected, the route genuinely
          runs through it — so the traveling animation continues up to
          THAT point (not stopping short at the real waypoint before it),
          and it becomes the host every other stop-by in the run (later
          connected ones included) attaches to. Several connected stops
          in a row don't each get their own separate freeze/resume —
          only the first one triggers the stop; the rest just join its
          group like any other member.
        * Otherwise (the run starts with an unconnected stop-by), there's
          no real path point to travel to yet, so it's shown during the
          previous NORMAL waypoint's stop instead, same as every other
          member behind it.

        This also covers the route's own start pin (index 0): a stop-by
        right at the beginning of the trip is played as its own little
        stop before the traveler sets off, same as any other waypoint's
        batch — see _animate_overview_frames' own dedicated call for the
        start pin's group, made once up front rather than through the
        main per-frame trigger loop (index 0 never "arrives" there the
        way every other waypoint does).

        A stop-by with no preceding real waypoint at all (nothing to host
        it) is left ungrouped, and keeps the old pop-on-proximity
        behaviour — never shown at all would be worse.

        `pass_by` (walk and map overviews): no batches at all — every stop-by (connected or not) and
        closed place pops up on its own as the walker passes it (_is_loose_stopby)."""
        host = None
        # True only for the very next stop-by right after a real waypoint
        # (or at the very start of active_popups) — i.e. "is `ap` the
        # FIRST stop-by of a fresh run". Only that first one ever gets a
        # chance to promote itself to host; every later stop-by in the
        # same run (connected or not) just joins whatever host the run
        # already settled on. Cleared the instant any stop-by is seen,
        # and set again only by the next real waypoint.
        first_stopby_of_run = False
        for ap in active_popups:
            data = ap.get("data") or {}
            if data.get("is_skipped"):
                # Skipped in video export: pops up on its own as the walker
                # passes (see _is_loose_stopby), never part of a batch.
                continue
            if pass_by and (data.get("inaccessible") or data.get("is_stopby")):
                continue
            if not data.get("is_stopby"):
                host = ap
                CardState.stamp(ap, stopby_group=[])
                first_stopby_of_run = True
                continue
            if host is not None and first_stopby_of_run and data.get("connect_to_route"):
                # The first stop-by since the last real waypoint, and it's
                # connected: the traveling animation genuinely runs all
                # the way here, so it becomes the new host for the rest
                # of the run instead of everything sitting back at the
                # real waypoint before it.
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
        """Gets a card on the walk and a badge in the recap: anything with a
        photo, and every stop-by/closed place even without one — its name
        belongs in a badge like the rest, not drawn bare on the map."""
        data = popup.get("data") or {}
        return bool(data.get("popup_image") or data.get("is_stopby") or data.get("inaccessible"))

    def _recap_popup_set(self, active_popups: List[Dict], stop_popup: Optional[Dict]) -> List[Dict]:
        """The popups the recap lays out: one badge per PLACE. A return stop ("Add return stop") is a
        second visit to a place already on the map — same spot, same photo, and since v54 the same
        number — so its badge would sit beside the first visit's saying the same thing twice. A loop
        route's "E" is the same case, the same real-world place as "S". Both are dropped here, the
        place showing through its first visit's own badge."""
        from services.vdoprocessing.route_inputs import returns_to

        cards = [ap for ap in active_popups if self._wants_recap_card(ap)]
        places = [ap.get("data") or {} for ap in cards]
        cards = [ap for i, ap in enumerate(cards) if returns_to(places, i) is None]
        if self._is_loop_route and stop_popup is not None:
            cards = [ap for ap in cards if ap is not stop_popup]
        return cards

    @staticmethod
    def _is_loose_stopby(popup: Dict) -> bool:
        """True for a stop-by that still pops on its own, on proximity,
        exempt from the sequential-arrival gate — i.e. an UNCONNECTED one
        with no host waypoint to be batched at (see _attach_stopby_groups,
        which only leaves a stop-by hostless when nothing precedes it).

A connected stop-by is loose as well: the walker passes every
        stop-by, so it pops up where it sits instead of arriving in
        sequence like an ordinary stop."""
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
        """The free lattice slot closest to (pin_x, pin_y), or None if the
        lattice is full. Last-resort placement for a card whose own
        near-pin search came up empty (see _layout_beside_popups) — the
        same disjoint grid the recap lays every card out on, so whatever
        it returns cannot overlap another card, only sit further from its
        own pin than the near-pin search would have liked.

        `route_obstacles` is honoured here as well as by the near-pin
        search: without it the fallback would happily plant a card on the
        route line or on a pin, which is exactly what the near-pin search
        had just refused to do — the card would end up further from its pin
        AND covering the map.

        The lattice for a given frame/card size is the same every frame, so
        it's built once and cached: this is called per un-placed card per
        frame, and rebuilding it each time would be pure waste."""
        # reserved_boxes is part of the key, not just the frame/card size:
        # the slots it excludes differ per caller (the summary card's own
        # corner is reserved for the recap but not during the animation), so
        # keying without it would hand back a lattice that still contains
        # slots this caller had asked to keep clear.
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
        """For waypoints flowing through without a freeze, their popup cards
        ride along the frame instead of holding it — small thumbnail cards
        with a leader line back to their own pin (see render_popup_box's
        non-HUD-corner branch).

        A cluster of close-together waypoints can trigger within seconds of
        each other, so several cards are often on screen at once. Rather
        than forcing them into a fixed column grid (which reads as a rigid
        wall of cards, and still overlaps once a column runs out of room),
        each card starts at a short leader-line's distance beside its own
        pin and, if that spot is already taken (by another card, OR by the
        route line itself — see `route_obstacles`), spirals outward —
        checking against every previously placed card's actual rectangle,
        not just ones in the same column/row — until it lands somewhere on
        the frame that's genuinely free. Cards end up scattered near their
        own waypoint rather than lined up, and never overlap another
        visible card or sit on top of the path they're next to.

        The spiral is capped to a fairly tight radius: if a card can't find
        room reasonably close to its own pin (a big cluster with many
        concurrent cards), it's simply left undrawn for this frame instead
        of drifting off into an empty, unrelated corner of the map — it
        gets another chance to appear on a later frame once other cards
        nearby have expired and freed up space.

        Beyond not overlapping, a candidate spot's leader line is also
        checked against every other already-placed card's box AND every
        other already-placed card's own leader line (via
        _leader_crosses_placed) — a busy
        cluster of nearby waypoints used to produce tangled, crossing
        leader lines even though no two CARDS actually overlapped, which
        read as genuinely ambiguous about which card belonged to which
        pin. The spiral prefers a spot with no crossing at all, falling
        back to the first merely-non-overlapping spot only if nothing
        crossing-free turns up within `max_radius` — a transient card
        showing with an imperfect line for one busy frame beats it
        disappearing entirely because avoidance was too strict. "Crossing"
        also covers the candidate leader line passing close to the route
        line itself (_leader_crosses_route), not just other cards' boxes/
        lines — previously only the card's own BOX was checked against
        the route, so a line could still visibly cut across it.

        Also used (via _render_recap_frame, with a much larger max_radius
        so the spiral effectively covers the whole frame instead of
        giving up nearby) for the end-of-video recap, where every card
        needs a spot at once rather than just the ones that fit within a
        tight radius of their own pin."""
        if card_w is None or card_h is None:
            # Matches render_popup_box's actual drawn card size exactly
            # (see beside_card_footprint) — a mismatch here is what let
            # concurrently-visible cards visually overlap despite this
            # layout step believing they didn't.
            footprint_w, footprint_h = self.graphics.cards.beside_card_footprint()
            card_w = card_w if card_w is not None else footprint_w
            card_h = card_h if card_h is not None else footprint_h
        space = _BesideSpace(
            self.graphics.marker_radius, w, h, card_w, card_h, margin, max_radius,
            list(reserved_boxes or []), route_obstacles,
            getattr(self, "_layout_pin_obstacles", None),
        )
        # Trigger order, not screen position — so a cluster's cards fill in
        # the order the traveler actually reaches them.
        lock_frames = (
            fps * tuning.POPUP_POSITION_LOCK_SECONDS if fps else 0
        )
        for bp in sorted(group, key=lambda b: b["popup"].get("order", 0)):
            popup = bp["popup"]

            # Already-positioned and still within its lock window — keep
            # the existing spot instead of recomputing (see
            # tuning.POPUP_POSITION_LOCK_SECONDS). Still reserved so a card
            # processed after this one (lower priority order) can't be given
            # the same spot, and its settled, visible line can't be crossed.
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

            # The card's leader line actually anchors on pin_x/pin_y when
            # set (render_popup_box's own preference — see its docstring)
            # — searching for a spot relative to the true x/y instead
            # would start the search from a different point than where
            # the line will actually connect, for any waypoint whose pin
            # got fanned out by pins.declutter.
            spot = space.free_spot(pin_x, pin_y)
            if spot is None:
                # The near-pin spiral found nothing within max_radius —
                # a real dense cluster, where the room beside every pin is
                # already taken. Rather than let the card sit this frame
                # out (it would keep sitting out for as long as the cluster
                # is on screen, so a waypoint the traveler genuinely
                # reached could go unshown for seconds or never), fall back
                # to the nearest slot on the frame-wide lattice: disjoint
                # by construction, so the card is placed with a guaranteed
                # non-overlapping spot at the cost of a longer leader line.
                spot = self._nearest_lattice_slot(
                    pin_x, pin_y, w, h, card_w, card_h, space.placed, reserved_boxes,
                    route_obstacles,
                )
            if spot is None:
                # Clear any position from a previous frame — don't let it
                # keep rendering at a now-stale spot that may itself have
                # since become occupied by another card.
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
        """Moves each card to sit straight above its own pin, centred on it,
        with its bottom edge just over the pin's head (a pin is drawn upward
        from its coordinate, ~2.5 radii tall - see pins.obstacle_points).
        A card keeps its current spot when there is no room above the pin
        (a pin near the top edge) or when the spot above would overlap a
        card already placed here."""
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
        """End-of-video recap layout: a pin in the frame's left third
        always gets its card placed on the left, a pin in the right third
        always on the right — a card never crosses the frame to the
        opposite side from its own pin, which is disorienting regardless
        of how clean the packing looks otherwise. A pin in the middle
        third isn't tied to either side and picks whichever currently has
        more free room. Within its required side, a card still starts as
        close as possible to its own pin (mirrors _layout_beside_popups's
        own near-pin start) and packs like masonry tiles against already-
        placed neighbors' edges — tight, with no big empty holes — but
        the leader line is free to stretch as long or short as necessary
        to stay in bounds; it never wins by crossing sides.

        Pins packed within `marker_radius * 3.0` px of 2 or more other
        pins (e.g. several attractions on one small island) route their
        leader line via the nearest point on a shared padded convex-hull
        boundary around the whole cluster (see _padded_boundary) instead
        of anchoring straight at the pin — measured to cut total leader-
        line crossings on a real dense cluster from 6 to 4, since
        straight-line anchoring guarantees a crossing whenever two of the
        cluster's cards land on opposite sides of it.

        Processed in ANGULAR order around the whole recap cluster's
        centroid — not trigger order — so pins that are geographically
        next to each other get their cards placed one after another too;
        processing them in an unrelated order is what let two nearby
        pins' lines end up crossing even though nothing forced them to."""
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

        # EVERY settled card (one that already has a beside_box keeps it for
        # the rest of its display) is reserved up front, before a single free
        # placement runs — not as its turn comes round in angular order. A
        # card placed earlier in the ring has to treat a settled one as an
        # obstacle: reserving in-order let it land on top of a settled card
        # not yet reached, and the two then stayed stacked.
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

    # Breathing room between neighbouring cards. Generous on purpose: at a
    # tight 10px, cards placed near each other read as one solid slab and
    # the leader lines threading between them had no visible channel to run
    # through, so an individual line was hard to follow back to its pin.
    _RECAP_CARD_GAP = 24

    # Clearance kept between a card and the route line/pins it must not
    # cover — the map underneath is the whole point of the recap frame.
    _RECAP_CARD_OBSTACLE_PAD = 10

    @staticmethod
    def _clutter_cost(background: np.ndarray, slots, card_w: int, card_h: int) -> np.ndarray:
        """How busy the map is under each candidate slot, 0 (flat: open water, a plain field, a
        quiet block of town) to 1 (coastline, roads, place names). The route line and the pins
        are already kept clear by `slot_ok`; this is about what the badge would BURY. Measured
        on the background itself, so each project's own empty space is found rather than any
        corner being assumed free.

        Local contrast at 1/8 scale: flat ground reads the same as its neighbours, detail does
        not. An integral image makes the per-slot mean a constant-time lookup."""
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

    def _layout_ring_cards(
        self,
        popups: List[Dict],
        w: int,
        h: int,
        reserved_boxes: Optional[List[Tuple[float, float, float, float]]] = None,
        route_obstacles: Optional[np.ndarray] = None,
        max_scale: Optional[float] = None,
        others: Sequence[Tuple[float, float]] = (),
        route_line: Optional[np.ndarray] = None,
    ) -> List[Dict]:
        """The overview's cards, every one the same size: placed freely round their pins with short
        leaders (card_spots), or - where no size down to OVERVIEW_CARD_FREE_MIN_SCALE fits that way -
        at the nearest free spots (_layout_ring_search). Stamps "beside_box",
        "card_scale" and "recap_line_color" and returns the cards placed. Sizing each card on its
        own would read as a mistake — one stop's photo bigger than its neighbour's for no reason a
        viewer can see."""
        if not popups:
            return []
        pins = [Place.from_popup(p).pin for p in popups]
        reserved_boxes = spotlight.clear_of_badges(reserved_boxes, h)  # a card's pin badge sticks out of its corner
        found = self._free_search(pins, w, h, reserved_boxes, route_obstacles, max_scale, others, route_line,
                                  [known(CardStyle.from_popup(p).name_w, 0) for p in popups])
        if found is None:  # the fallback search knows one card size only
            for p in popups:
                CardStyle.clear(p, name_w=True)
        scale, chosen = found or self._layout_ring_search(pins, w, h, reserved_boxes, route_obstacles, max_scale)
        placed = []
        for i, x0, y0 in chosen:
            CardSpot.stamp(popups[i], beside_box=(int(x0), int(y0)), card_scale=scale)
            placed.append(popups[i])
        palette = tuning.RECAP_LINE_COLOR_PALETTE
        for j, popup in enumerate(sorted(placed, key=lambda p: p.get("index", 0))):
            BadgeStyle.stamp(popup, recap_line_color=palette[j % len(palette)])
        return placed

    def _free_search(
        self, pins: List[Tuple[float, float]], w: int, h: int, reserved_boxes, route_obstacles,
        max_scale: Optional[float] = None, others: Sequence[Tuple[float, float]] = (),
        route_line: Optional[np.ndarray] = None, min_widths: Sequence[int] = (),
    ) -> Optional[Tuple[float, List[Tuple[int, float, float]]]]:
        """(card scale, [(pin index, x, y)]) of the free layout at the largest size that has one, or None. Every size
        is tried from the largest down: a size can fit where a smaller one does not."""
        scale = (max_scale or tuning.OVERVIEW_CARD_MAX_SCALE) * h / 1080
        while scale >= tuning.OVERVIEW_CARD_FREE_MIN_SCALE * h / 1080:
            card_w, card_h = self.graphics.cards.beside_card_footprint(scale)
            if any(wide > card_w for wide in min_widths):
                card_w = [max(card_w, wide) for wide in min_widths]
            boxes = place_cards(pins, w, h, reserved_boxes, route_obstacles, float(self.graphics.marker_radius),
                                card_w, card_h, others=others, route_line=route_line,
                                **({"max_leader": tuning.OVERVIEW_NAMED_CARD_MAX_LEADER_PX}
                                   if getattr(self.graphics.cards, "name_inside", False) else {}))
            if boxes is not None:
                logger.info("Free layout: %d card(s) at scale %.2f.", len(pins), scale)
                return scale, [(i, b[0], b[1]) for i, b in enumerate(boxes)]
            scale *= tuning.OVERVIEW_CARD_FREE_SHRINK_STEP
        return None

    def _layout_ring_search(
        self, pins: List[Tuple[float, float]], w: int, h: int, reserved_boxes, route_obstacles,
        max_scale: Optional[float] = None,
    ) -> Tuple[float, List[Tuple[int, float, float]]]:
        """(card scale, [(pin index, x, y)]): each card at the nearest free spot around its OWN pin — any
        direction — over no route line, no pin, no HUD panel and no card already placed. The size is the largest at
        which they ALL fit (from OVERVIEW_CARD_MAX_SCALE down, with no minimum), then smaller while leaders still
        pass under a card.

        Everything to keep off goes into one occupancy grid (`_RING_CELL_PX` per cell), with
        each card stamped into it as it is placed, so a candidate box is one array slice."""
        # The most hemmed-in stop picks first: left to last it has nothing but the far side of
        # the frame, while a stop on its own can take a late spot and still hug its pin.
        order = sorted(
            range(len(pins)),
            key=lambda i: -sum(
                1 for j, q in enumerate(pins)
                if j != i and math.hypot(q[0] - pins[i][0], q[1] - pins[i][1]) < 220
            ),
        )
        fixed, route_layer = self._ring_grids(w, h, reserved_boxes, route_obstacles)

        # A card may sit anywhere in the frame (a leader line joins it to its pin): size comes first, then
        # leaders that pass under no other card (down to OVERVIEW_CARD_CLEAR_LINES_MIN_SHARE of that size).
        steps = int(math.hypot(w, h) // self._RING_STEP_PX)
        scale = (max_scale or tuning.OVERVIEW_CARD_MAX_SCALE) * h / 1080
        best, floor = None, 0.0  # best: (leaders under a card, scale, spots)
        while scale >= floor:
            chosen = self._ring_attempt(scale, True, w, h, pins, order, fixed, route_layer, steps)
            if chosen is not None:
                chosen, under = self._ring_untangle(pins, chosen, *self.graphics.cards.beside_card_footprint(scale))
                floor = floor or scale * tuning.OVERVIEW_CARD_CLEAR_LINES_MIN_SHARE
                if best is None or under < best[0]:
                    best = (under, scale, chosen)
                if not under:
                    break
            elif self.graphics.cards.beside_card_footprint(scale)[0] < self._RING_CELL_PX:  # the frame has no room at all
                best = (0, scale, self._ring_attempt(scale, False, w, h, pins, order, fixed, route_layer, steps))
                logger.warning("Ring layout: only %d of %d cards fit anywhere.", len(best[2]), len(pins))
                break
            scale *= tuning.OVERVIEW_CARD_SHRINK_STEP
        under, scale, chosen = best
        logger.info("Ring layout: %d card(s) at scale %.2f, %d leader(s) under a card.", len(chosen), scale, under)
        return scale, chosen

    @classmethod
    def _ring_stamp(
        cls, grid: np.ndarray, x0: float, y0: float, x1: float, y1: float
    ) -> None:
        """Mark the cells a pixel box touches as occupied."""
        cell = cls._RING_CELL_PX
        gh, gw = grid.shape
        c0, r0 = max(0, int(x0 // cell)), max(0, int(y0 // cell))
        c1, r1 = min(gw, int(x1 // cell) + 1), min(gh, int(y1 // cell) + 1)
        if c1 > c0 and r1 > r0:
            grid[r0:r1, c0:c1] = True

    @classmethod
    def _ring_grids(
        cls,
        w: int,
        h: int,
        reserved_boxes: Optional[List[Tuple[float, float, float, float]]],
        route_obstacles: Optional[np.ndarray],
    ) -> Tuple[np.ndarray, np.ndarray]:
        """The occupancy grids shared by every attempt: the panels, and the route line."""
        cell = cls._RING_CELL_PX
        gw, gh = int(math.ceil(w / cell)), int(math.ceil(h / cell))
        fixed = np.zeros((gh, gw), dtype=bool)
        for box in reserved_boxes or ():
            cls._ring_stamp(fixed, *box)
        route_layer = np.zeros_like(fixed)
        if route_obstacles is not None and len(route_obstacles):
            cols = np.clip((route_obstacles[:, 0] // cell).astype(int), 0, gw - 1)
            rows = np.clip((route_obstacles[:, 1] // cell).astype(int), 0, gh - 1)
            route_layer[rows, cols] = True
        return fixed, route_layer

    def _ring_find_spot(
        self, px: float, py: float, cw: int, ch: int, free, steps: int, rules: Tuple = (True, False)
    ) -> Optional[Tuple[float, float, float]]:
        """The nearest (r, x0, y0) around a pin where `free` accepts a cw x ch card. `rules` are handed to
        `free` strictest first: a looser one is tried only once nothing anywhere satisfies the one before."""
        pin_r = float(self.graphics.marker_radius)
        angles = [
            2 * math.pi * i / self._RING_ANGLE_STEPS for i in range(self._RING_ANGLE_STEPS)
        ]
        spot = None
        # A card over the route beats no card at all, so each rule is dropped only once
        # nothing anywhere around the pin fits with it.
        for rule in rules:
            for step in range(steps):
                if spot is not None and step * self._RING_STEP_PX > spot[0]:
                    break  # every farther ring scores worse than the spot in hand
                for angle in angles:
                    ca, sa = math.cos(angle), math.sin(angle)
                    # Far enough out that the card clears the pin in THIS direction,
                    # so every angle rests against the marker rather than on it.
                    reach = abs(ca) * cw / 2 + abs(sa) * ch / 2
                    r = pin_r + self._RING_PIN_GAP + reach + step * self._RING_STEP_PX
                    x0, y0 = px + ca * r - cw / 2, py + sa * r - ch / 2
                    # A card above its pin costs _RING_UP_PX more than one below: a crowded harbour then
                    # spreads its cards down the frame instead of piling them up over the route.
                    r += max(0.0, -sa) * self._RING_UP_PX
                    if (spot is None or r < spot[0]) and free(x0, y0, rule):
                        spot = (r, x0, y0)
            if spot is not None:
                return spot  # every ring compared, so a spot below can beat a nearer one above
        return None

    @staticmethod
    def _ring_untangle(
        pins: List[Tuple[float, float]], chosen: List[Tuple[int, float, float]], cw: int, ch: int,
    ) -> Tuple[List[Tuple[int, float, float]], int]:
        """The same card spots dealt out to the pins again (every card is one size, so any card can take any spot):
        fewest leaders passing under another card first, then the shortest leaders. Returns (spots, how many
        leader-under-card crossings are left)."""
        if not chosen:
            return chosen, 0
        corners = np.array([(x, y) for _, x, y in chosen], dtype=float)
        ends = corners + (cw, ch)
        at = np.array([pins[i] for i, _, _ in chosen], dtype=float)
        t = np.linspace(0.02, 0.98, 60)[:, None]
        under = np.zeros((len(at), len(corners)))
        length = np.zeros_like(under)
        for i, pin in enumerate(at):
            for b in range(len(corners)):
                nearest = np.clip(pin, corners[b], ends[b])
                points = pin + (nearest - pin) * t
                inside = ((points[:, None, :] > corners) & (points[:, None, :] < ends)).all(axis=2).any(axis=0)
                inside[b] = False
                under[i, b], length[i, b] = inside.sum(), math.dist(pin, nearest)
        # Squared lengths: the cheapest deal then avoids crossed leaders as well as long ones.
        rows, spots = linear_sum_assignment(under * 1e9 + length ** 2)
        out = [(chosen[i][0], chosen[b][1], chosen[b][2]) for i, b in zip(rows, spots)]
        return out, int(under[rows, spots].sum())

    def _ring_attempt(
        self,
        scale: float,
        must_place_all: bool,
        w: int,
        h: int,
        pins: List[Tuple[float, float]],
        order: List[int],
        fixed: np.ndarray,
        route_layer: np.ndarray,
        steps: int,
    ) -> Optional[List[Tuple[int, float, float]]]:
        """Every card at this one size, or None if one of them has nowhere to go within `steps` rings.
        A card's leader (straight, pin to its nearest point) passes under no other card, and a card covers no
        earlier leader, unless nowhere in the frame allows it."""
        cell = self._RING_CELL_PX
        margin = self._RECAP_CARD_MARGIN
        half_gap = self._RECAP_CARD_GAP / 2
        blocked = fixed.copy()
        cards, leaders = np.zeros_like(fixed), np.zeros_like(fixed)  # the placed cards; their leader lines
        reach = float(self.graphics.marker_radius) / 2
        for px, py in pins:  # a covered pin's leader would start under that card: count each pin as a line already
            self._ring_stamp(leaders, px - reach, py - reach, px + reach, py + reach)
        gh, gw = fixed.shape
        cw, ch = self.graphics.cards.beside_card_footprint(scale)

        def leader(px: float, py: float, x0: float, y0: float) -> Tuple[np.ndarray, np.ndarray]:
            ax, ay = min(max(px, x0), x0 + cw), min(max(py, y0), y0 + ch)
            t = np.linspace(0.0, 1.0, int(max(abs(ax - px), abs(ay - py)) * 2 // cell) + 2)
            return (np.clip(((py + (ay - py) * t) // cell).astype(int), 0, gh - 1),
                    np.clip(((px + (ax - px) * t) // cell).astype(int), 0, gw - 1))

        def free(px: float, py: float, x0: float, y0: float, rule: Tuple[bool, bool]) -> bool:
            with_route, clear_leaders = rule
            if x0 < margin or y0 < margin or x0 + cw > w - margin or y0 + ch > h - margin:
                return False
            c0, r0 = int(x0 // cell), int(y0 // cell)
            c1, r1 = int((x0 + cw) // cell) + 1, int((y0 + ch) // cell) + 1
            if blocked[r0:r1, c0:c1].any() or (with_route and route_layer[r0:r1, c0:c1].any()):
                return False
            return not (clear_leaders and (leaders[r0:r1, c0:c1].any() or cards[leader(px, py, x0, y0)].any()))

        # Clear leaders matter more than a clear route.
        rules = ((True, True), (False, True), (True, False), (False, False))
        out: List[Tuple[int, float, float]] = []
        for i in order:
            spot = self._ring_find_spot(*pins[i], cw, ch, partial(free, *pins[i]), steps, rules)
            if spot is None:
                if must_place_all:
                    return None
                continue
            _, x0, y0 = spot
            out.append((i, x0, y0))
            self._ring_stamp(
                blocked, x0 - half_gap, y0 - half_gap, x0 + cw + half_gap, y0 + ch + half_gap
            )
            self._ring_stamp(cards, x0, y0, x0 + cw, y0 + ch)
            leaders[leader(*pins[i], x0, y0)] = True
        return out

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
        """A copy of `popup` as the walk draws it: the full pop up card, at its one spot and size ("stay_box" /
        "stay_scale", see _ov_layout_stay_cards) when it has them, with no badge styling. `big`: the Route map's
        arriving card, which keeps its own size and spot (and slides to the leg card) until it closes."""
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
            # The walk's spotlight, the course's rule: every card gets a turn, one at a time, and is not drawn until it.
            # A card reached while another is up waits and takes a shorter turn, so a crowd runs less far behind.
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
