"""What happens when the walker reaches a stop, and the stop-by batches."""

from typing import Dict, List, Optional, Tuple
import numpy as np
from services.mapfetcher.mapgeometry import RouteGeometryProcessor
from services.vdoprocessing.storyboard import for_config as storyboard_for
from services.vdoprocessing.vdoexporter import VideoExporter
from services.logger.progress import tracker
from services import tuning
from .base import logger
from .layout_geometry import CARD_STAYS_SECONDS
from services.vdoprocessing.overview_model import (
    CardSpot, CardState, LeaderStyle, PlaceTiming, known, scale_if_set,
)
from services.vdoprocessing.spatial_renderer.walk_state import (_Beat, _DEFAULT_FREEZE_SECONDS, _MAX_CUE_WAIT_SECONDS, _MIN_TRIGGER_GAP_FLOOR_SECONDS, _WalkClock, _WalkState)


class WalkStops:
    """What happens when the walker reaches a stop, and the stop-by batches."""

    def __init__(self, owner) -> None:
        self.owner = owner

    def _play_stopby_batch(
        self,
        video: VideoExporter,
        base_frame: np.ndarray,
        host_popup: Dict,
        host_hud: Dict,
        stopby_group: List[Dict],
        w: int,
        h: int,
        fps: int,
        total_points: int,
        route_obstacles: Optional[np.ndarray] = None,
        draw_host_card: bool = True,
        carried: Optional[List[Dict]] = None,
        animate_host: bool = False,
        total_display_seconds: Optional[float] = None,
    ) -> np.ndarray:
        """Plays every unconnected stop-by attached to `host_popup` over the
        frame held at that stop — ALL of them together (laid out and faded
        in/out as one simultaneous group), not one card at a time. The
        group's shared display lasts tuning.STOPBY_BATCH_SECONDS * (number
        shown), the total route_brief.stopby_holds's hold budget assumes.
        Returns the last frame written.

        These landmarks are places the route only passes NEAR, so a card
        popping where each one sits would claim a visit that never happened:
        the traveler stops at the previous normal waypoint, that stop's card
        settles, then every landmark behind it appears together beside its own
        pin with a leader line back to it (see _attach_stopby_groups).

        The host's line, pin and card are composited into the plate once, at
        full opacity (`draw_host_card=False` for a host that already showed
        its card elsewhere, leaving only its pin drawn here), because the
        frame is frozen for the whole batch. The host's card REUSES the spot
        it settled into during the arrival hold (`host_popup["beside_box"]`):
        a fresh layout made it visibly jump the instant the batch started.
        It is reserved either way, so no landmark card lands on its stop.

        `carried`: cards of the stops just passed, still inside their display
        time - drawn over the batch until they fade out (the list is updated
        in place), and kept clear of the landmarks' cards.

        `animate_host`: the host's card joins the simultaneous group instead
        of being composited separately (implies `draw_host_card=False`) - for
        a host that is ITSELF a stop-by: it pops together with the landmarks
        behind it. `total_display_seconds`, given, overrides the group's
        shared hold: the caller's own cue-extended hold, so the host's
        description and the batch share one timer."""
        if not stopby_group:
            return base_frame
        carried = carried if carried is not None else []

        for stopby in stopby_group:
            stopby["data"]["arrived"] = True
            stopby["data"]["triggered"] = True

        plate, reserved = self._batch_plate(
            base_frame, host_popup, host_hud, w, h, total_points,
            route_obstacles, draw_host_card, carried,
        )
        # [NOTE] [Pacing] Only the first STOPBY_BATCH_MAX_HELD get a held card (the narration never
        # names more); a longer group froze the video well past the voice. The rest still get
        # their pin baked into the plate, like a "no room for a card" landmark.
        held = stopby_group[: tuning.STOPBY_BATCH_MAX_HELD]
        overflow = stopby_group[tuning.STOPBY_BATCH_MAX_HELD:]
        for stopby in overflow:
            self.owner.renderer.pins.draw(plate, stopby, total_points)

        # animate_host: the host joins the SAME laid-out group (not sliced by
        # STOPBY_BATCH_MAX_HELD, it's the actual stop) and holds as long as the batch.
        group = ([host_popup] if animate_host else []) + held
        huds = [(item, item.copy()) for item in group]
        for _, hud in huds:
            CardState.stamp(hud, hud_corner=None)
            LeaderStyle.stamp(hud, draw_leader_line=True)
        # Laid out TOGETHER in one pass so they all appear at once instead of
        # each sliding into whatever spot was free after the last settled.
        self.owner.renderer.layout._layout_recap_popups(
            [{"popup": hud, "frames_left": 1} for _, hud in huds], w, h,
            reserved_boxes=reserved, route_obstacles=route_obstacles,
        )

        placed = [(stopby, hud) for stopby, hud in huds if known(CardSpot.from_popup(hud).beside_box)]
        no_room = [stopby for stopby, hud in huds if not known(CardSpot.from_popup(hud).beside_box)]
        for stopby in no_room:
            # Better a landmark with a pin and no card than a card dropped on its own stop.
            self.owner.renderer.pins.draw(plate, stopby, total_points)

        if not placed:
            self.owner._start_stopby_notice(fps, tuning.STOPBY_NOTICE_SECONDS)
            return plate
        batch_seconds = (
            total_display_seconds if total_display_seconds is not None
            else tuning.STOPBY_BATCH_SECONDS * len(placed)
        )
        return self._play_batch_cards(
            video, plate, placed, carried, batch_seconds, w, h, route_obstacles, total_points, fps,
        )

    def _batch_plate(
        self, base_frame: np.ndarray, host_popup: Dict, host_hud: Dict, w: int, h: int,
        total_points: int, route_obstacles: Optional[np.ndarray], draw_host_card: bool,
        carried: List[Dict],
    ) -> Tuple[np.ndarray, List]:
        """The stop-by batch's frozen plate (host line/pin/card drawn in) and
        the boxes the landmark cards must keep off."""
        plate = base_frame
        reserved = []
        # The first stop-by of the video also explains what these round markers are
        # (bottom-left ribbon + card, see _start_stopby_notice); the cards are kept off it.
        if not getattr(self.owner.renderer, "_stopby_notice_shown", False):
            reserved.append(self.owner.renderer.graphics.hud.stopby_notice_box(w, h))
        else:
            reserved.extend(self.owner._stopby_notice_reserved(w, h))
        card_w, card_h = self.owner.renderer.graphics.cards.beside_card_footprint()
        reserved.extend(self.owner.renderer.stage._active_card_boxes(carried))
        if not draw_host_card:
            self.owner.renderer.pins.draw(plate, host_popup, total_points)
            return plate, reserved
        existing_box = known(CardSpot.from_popup(host_popup).beside_box)
        if existing_box:
            CardSpot.stamp(host_hud, beside_box=existing_box)
        else:
            self.owner.renderer.layout._layout_recap_popups(
                [{"popup": host_hud, "frames_left": 1}], w, h, route_obstacles=route_obstacles,
            )
        plate = self.owner.renderer.graphics.cards.render_popup_box(plate, host_hud, alpha=1.0, line_only=True)
        self.owner.renderer.pins.draw(plate, host_popup, total_points)
        plate = self.owner.renderer.graphics.cards.render_popup_box(plate, host_hud, alpha=1.0, skip_line=True)
        host_box = known(CardSpot.from_popup(host_hud).beside_box)
        if host_box:
            reserved.append((host_box[0], host_box[1], host_box[0] + card_w, host_box[1] + card_h))
        return plate, reserved

    def _play_batch_cards(
        self, video, plate: np.ndarray, placed: List, carried: List[Dict], batch_seconds: float,
        w: int, h: int, route_obstacles: Optional[np.ndarray], total_points: int, fps: int,
    ) -> np.ndarray:
        """Fades the placed landmark cards in and back out TOGETHER over
        `batch_seconds`, then bakes their pins into `plate`; returns the last frame."""
        base_boxes = {id(hud): CardSpot.from_popup(hud).beside_box for _, hud in placed}
        bp = self.owner.renderer.stage._make_baked_popup(
            placed[0][0], batch_seconds, fps, min_display_seconds=batch_seconds,
        )
        total_frames = bp["total_frames"]
        self.owner._start_stopby_notice(fps, total_frames / fps)
        last_frame = plate
        for i in range(total_frames):
            # Drives the shared fade/slide envelope straight off this loop's progress.
            bp["frames_left"] = total_frames - i - 1
            alpha = self.owner.renderer.stage._popup_fade_alpha(bp)
            slide = self.owner.renderer.stage._popup_slide_offset_y(bp)

            frame = plate
            for _, hud in placed:
                bx, by = base_boxes[id(hud)]
                CardSpot.stamp(hud, beside_box=(bx, int(by + slide)))
                frame = self.owner.renderer.graphics.cards.render_popup_box(frame, hud, alpha=alpha, line_only=True)
            for stopby, _ in placed:
                self.owner.renderer.pins.draw(frame, stopby, total_points)
            for _, hud in placed:
                frame = self.owner.renderer.graphics.cards.render_popup_box(frame, hud, alpha=alpha, skip_line=True)
            frame = self.owner._draw_carried(frame, carried, w, h, route_obstacles, total_points, fps)
            last_frame = frame
            video.write(frame)

        # Bake every landmark's pin into the plate so it stays put after the batch.
        for stopby, _ in placed:
            self.owner.renderer.pins.draw(plate, stopby, total_points)
        return last_frame

    def _play_start_batch(self, s: _WalkState) -> None:
        """Index 0 never "arrives" through the trigger loop, so a stop-by batch
        hosted by the start pin is played here, once, right before the walker
        sets off (draw_host_card=False: only its pin, already on every frame)."""
        start_popup = s.active_popups[0] if s.active_popups else None
        if not (start_popup and known(CardState.from_popup(start_popup).stopby_group)):
            return
        start_frame = s.current_bg.copy()
        self.owner.renderer.pins.draw(start_frame, start_popup, s.n_points)
        self.owner.renderer.last_frame = self._play_stopby_batch(
            s.video, start_frame, start_popup, start_popup.copy(),
            CardState.from_popup(start_popup).stopby_group, s.w, s.h, s.fps, s.n_points,
            route_obstacles=s.route_obstacles, draw_host_card=False,
        )

    def _queue_if_reached(self, s: _WalkState, popup: Dict, beat: _Beat) -> None:
        """Queues (not triggers) a not-yet-triggered popup the traveler is
        passing right now: queued immediately so a popup is never missed just
        because the trigger cooldown hasn't elapsed (gating the proximity check
        on it could let the traveler move past a clustered pin entirely)."""
        stop_popup = s.stop_popup
        if popup["index"] == 0 or (stop_popup and popup["index"] == stop_popup["index"]):
            return
        # A stop-by hosted by a waypoint's batch plays during that host's stop
        # (see _play_stopby_batch); triggering here too would show it twice.
        if known(CardState.from_popup(popup).stopby_host) is not None:
            return
        is_stopby = self.owner.renderer.layout._is_loose_stopby(popup)
        seq = s.sequential_popups
        if not is_stopby and (s.seq_ptr >= len(seq) or popup is not seq[s.seq_ptr]):
            return
        # Identity check, not `in`: these dicts keep mutating in place ("triggered" itself).
        if popup["data"]["triggered"] or any(p is popup for p in s.pending_popups):
            return
        # Raw pixel distance alone isn't "arrived": a route that loops can pass close to a
        # pin long before reaching it. expected_frame (overview.py) is the pin's own position in
        # the path's time sequence; the tolerance only absorbs its estimation jitter.
        expected_frame = known(PlaceTiming.from_popup(popup).expected_frame)
        trigger_tolerance_frames = int(s.fps * tuning.OVERVIEW_POPUP_TRIGGER_TOLERANCE_SECONDS)
        if (
            expected_frame is not None
            and beat.index < expected_frame - trigger_tolerance_frames
        ):
            return
        # A stop-by can sit off the drawn route entirely, so time alone is enough for it;
        # only a real waypoint must also be near the traveler on screen.
        near_enough = is_stopby or (
            RouteGeometryProcessor.point_to_segment_distance(
                popup["x"], popup["y"], beat.px, beat.py, beat.cx, beat.cy
            )
            < (
                self.owner.renderer.graphics.marker_radius
                + self.owner.renderer.trigger_radius_padding["overview"]
            )
        )
        if not near_enough:
            return
        s.pending_popups.append(popup)
        if not is_stopby:
            # This was sequential_popups[seq_ptr]: the next real waypoint becomes eligible.
            s.seq_ptr += 1
        # [NOTE] [Animation] Pin is "arrived" on the frame the traveler gets there; "triggered"
        # only flips after the cooldown, seconds later in a cluster, which made the pin pop late.
        popup["data"]["arrived"] = True
        PlaceTiming.stamp(popup, pop_frame=s.video.frames_written)  # the pin pops in from here

    def _pop_trigger(self, s: _WalkState, clock: _WalkClock, current_frame: int) -> Optional[Dict]:
        """Dequeues the next popup once the trigger cooldown allows. The cooldown
        shrinks (to a floor) the more is backed up: a fixed one could outlast the
        remaining frames and leave queued waypoints never shown."""
        effective_gap_frames = s.min_trigger_gap_frames
        if len(s.pending_popups) > 1:
            effective_gap_frames = max(
                int(s.fps * _MIN_TRIGGER_GAP_FLOOR_SECONDS),
                s.min_trigger_gap_frames // len(s.pending_popups),
            )
        if not s.pending_popups or current_frame - s.last_trigger_frame < effective_gap_frames:
            return None
        popup = s.pending_popups.pop(0)
        popup["data"]["triggered"] = True
        s.last_trigger_frame = current_frame
        clock.catch_up_due = True
        if popup["data"].get("inaccessible"):
            self.owner._start_stopby_notice(s.fps, tuning.STOPBY_NOTICE_SECONDS, kind="closed")
        elif popup["data"].get("is_stopby") and not known(CardState.from_popup(popup).stopby_group):
            self.owner._start_stopby_notice(s.fps, tuning.STOPBY_NOTICE_SECONDS)
        if known(PlaceTiming.from_popup(popup).cue_frame) is not None:
            logger.info(
                "Overview stop #%s reached at %.1fs (its cue: %.1fs).",
                popup.get("order"), s.video.frames_written / s.fps,
                PlaceTiming.from_popup(popup).cue_frame / s.fps,
            )
        # border_color was set before any waypoint had "arrived", so it is the pre-arrival
        # marker color; recompute now so the card border matches its pin.
        _, fresh_border_color, _ = self.owner.renderer.pins.label_and_color(popup, s.n_points)
        LeaderStyle.stamp(popup, border_color=fresh_border_color or self.owner.renderer.graphics.marker_color)
        return popup

    def _walk_arrive(
        self, s: _WalkState, clock: _WalkClock, beat: _Beat, popup: Dict,
        frame_no_route: np.ndarray,
    ) -> None:
        """A waypoint triggered on this frame: lay its card out and play its
        arrival, either flowing (the walker keeps moving) or frozen."""
        # Everything up to here becomes an "earlier leg" for the NEXT popup's hide effect.
        s.last_leg_boundary = len(s.path_history) - 1

        s.arrival_count += 1
        place_label = popup.get("label") or f"waypoint_{popup['index']}"
        tracker.show_item(
            s.arrival_count,
            f"Rendering overview video {s.arrival_count}/{s.total_stops}: arriving at '{place_label}'",
        )

        # [NOTE] [Animation] Laid out once and kept on the popup so the arrival pause, the hold
        # and the lingering HUD all reuse the identical spot; every card already on screen is
        # reserved or this lone popup could land on a still-visible neighbour.
        spot_now = CardSpot.from_popup(popup)
        if storyboard_for(self.owner.renderer.config).big_stop_card and scale_if_set(popup) and not spot_now.no_card:
            CardState.stamp(popup, big=True)  # the Route map's arriving card: laid out here, stands at its spot once closed
        if known(CardState.from_popup(popup).big) or not (known(spot_now.stay_box) or spot_now.no_card):  # else its spot is decided
            self.owner.renderer.layout._layout_recap_popups(
                [{"popup": popup, "frames_left": 1}], s.w, s.h,
                route_obstacles=s.route_obstacles,
                reserved_boxes=self.owner.renderer.stage._active_card_boxes(
                    s.baked_popups, exclude=popup
                ) + self.owner._stopby_notice_reserved(s.w, s.h),
            )
        CardState.stamp(popup, hud_corner=None)
        LeaderStyle.stamp(popup, draw_leader_line=True)

        # Shared base for the arrival pause and the popup: only already-arrived pins when
        # requested, so the pause and the popup read as one "you arrived" beat.
        if self.owner.renderer.hide_upcoming_pins_on_popup:
            popup_base_frame = self.owner._build_freeze_frame(
                s.current_bg, s.path_history, s.mode_history,
                s.last_leg_boundary, s.active_popups, s.n_points,
            )
        else:
            popup_base_frame = (
                frame_no_route if self.owner.renderer.hide_route_on_popup else s.frame_before_popups
            )

        # [NOTE] [Animation] Waypoints flow through by default (the traveler keeps moving); one
        # only freezes with "freeze_frame": true. A waypoint hosting unconnected stop-bys always
        # freezes: their cards are played over its held frame.
        stopby_group = known(CardState.from_popup(popup).stopby_group) or []
        if popup["data"].get("freeze_frame", False) or bool(stopby_group):
            self._arrive_frozen(s, beat, popup, popup_base_frame, stopby_group)
        else:
            self._arrive_flowing(s, clock, beat, popup, popup_base_frame)

    def _plan_cue_wait(self, s: _WalkState, clock: _WalkClock, popup: Dict):
        """Sets clock.wait: reached before the voice gets to this stop's cue, the walker
        stops here and the picture holds (card showing) until the voice catches up. A
        cue at the start of a sentence always waits at least cue_wait_frames, and a stop
        described until its {go} waits for it (arriving late shortens the stop, never
        runs it past the {go}). Returns the map-style card scale when this is a map stop."""
        fps = s.fps
        max_wait = int(_MAX_CUE_WAIT_SECONDS * fps)
        timing = PlaceTiming.from_popup(popup)
        cue_frame = known(timing.cue_frame)
        early = int(cue_frame) - s.video.frames_written - 1 if cue_frame is not None else 0
        clock.wait = max(int(known(timing.cue_wait_frames) or 0), min(max(0, early), max_wait))
        if timing.no_pause:
            early = 0
            clock.wait = 0  # "Pause at Location" off: walk straight on
        map_stop = storyboard_for(self.owner.renderer.config).big_stop_card and scale_if_set(popup)
        depart_frame = known(timing.depart_frame)
        if depart_frame is not None:
            clock.wait = max(
                min(max(0, early), max_wait),
                int(depart_frame) - s.video.frames_written - 1,
                0,
            )
            logger.info(
                "Overview stop #%s: describing it until %.1fs (holding %.1fs).",
                popup.get("order"), depart_frame / fps, clock.wait / fps,
            )
        if early > 0:
            logger.info(
                "Overview stop #%s reached %.1fs before its cue: waiting %.1fs.",
                popup.get("order"), early / fps, clock.wait / fps,
            )
        if map_stop and not timing.no_pause:
            # Route map: stand here long enough to see the photo and read the leg card.
            clock.wait = max(clock.wait, int(storyboard_for(self.owner.renderer.config).timings["map_min_stop_seconds"] * fps))
        return map_stop

    def _flow_display_seconds(self, s: _WalkState, clock: _WalkClock, popup: Dict, map_stop) -> float:
        # The card rides along for roughly this leg (so it hands off to the next popup about
        # when that waypoint is reached) and stays up while the walker waits.
        display_seconds = float(
            known(PlaceTiming.from_popup(popup).leg_display_seconds)
            or popup["data"].get("freeze_seconds", _DEFAULT_FREEZE_SECONDS)
        ) + clock.wait / s.fps
        if map_stop:
            display_seconds = clock.wait / s.fps + self.owner.renderer.stage._POPUP_FADE_SECONDS  # closes as the walker leaves
        if self.owner.renderer.layout._cards_stay() and not map_stop:
            # Every stop's card stays up to the end, at its one spot and size (a map stop's big card closes
            # first, then stands there: _composite_baked_popups).
            display_seconds = CARD_STAYS_SECONDS
        return display_seconds

    def _wrap_up_earlier_cards(self, s: _WalkState, popup: Dict) -> None:
        """Forces every OTHER still-active, not-yet-fading flow-through card into
        its fade-out the moment a later stop arrives. frames_left only counts down
        while a card is drawn, so one that started late (behind others) could run
        its full duration long after the traveler moved on. Never before the card
        has had POPUP_MIN_DISPLAY_SECONDS on screen (else it "blinks": gone a frame
        or two after fading in) and OVERVIEW_POPUP_MIN_HOLD_SECONDS fully shown.
        The floor is deliberately unconditional: shrinking it under a deep backlog
        once left cards under their guaranteed 2 s."""
        fps = s.fps
        new_order = popup.get("order", 0)
        min_display_frames = max(1, int(tuning.POPUP_MIN_DISPLAY_SECONDS * fps))
        # Where cards stay, only a big (Route map) card is closed by the next stop.
        for bp in [b for b in s.baked_popups if known(CardState.from_popup(b["popup"]).big) or not self.owner.renderer.layout._cards_stay()]:
            if bp["popup"]["data"].get("freeze_frame", False):
                continue
            if bp["popup"].get("order", 0) >= new_order:
                continue
            wrap_up_frames = bp.get("fade_frames") or max(
                1, int(self.owner.renderer.stage._POPUP_FADE_SECONDS * fps)
            )
            elapsed = bp.get("total_frames", bp["frames_left"]) - bp["frames_left"]
            remaining_for_min_display = max(0, min_display_frames - elapsed)
            hold_left = max(
                0, wrap_up_frames + int(tuning.OVERVIEW_POPUP_MIN_HOLD_SECONDS * fps) - elapsed
            )
            target_frames_left = max(
                wrap_up_frames, remaining_for_min_display, hold_left + wrap_up_frames
            )
            if storyboard_for(self.owner.renderer.config).one_card_at_a_time:
                target_frames_left = wrap_up_frames  # one big card at a time: the last one closes now
            bp["frames_left"] = min(bp["frames_left"], target_frames_left)

    def _arrive_flowing(
        self, s: _WalkState, clock: _WalkClock, beat: _Beat, popup: Dict, popup_base_frame: np.ndarray,
    ) -> None:
        """Flow-through: no held frame, no arrival pause. The card rides along as
        a HUD overlay beside the waypoint's pin and this one frame is written
        here before the loop resumes normal per-frame compositing."""
        map_stop = self._plan_cue_wait(s, clock, popup)
        display_seconds = self._flow_display_seconds(s, clock, popup, map_stop)
        self._wrap_up_earlier_cards(s, popup)
        if CardSpot.from_popup(popup).no_card:  # its pin only
            frame = self._redraw_other_cards(s, popup_base_frame, None)
            if not s.is_video:
                self.owner._walk_turn(s, beat)
                self.owner.renderer.pins.draw(frame, popup, s.n_points, scale=self.owner.renderer.pins.pop_scale(popup, self.owner.renderer.stage._pop_now, s.fps))
                self.owner._walk_draw_icon(s, frame, beat)
            self.owner.renderer.last_frame = frame
            s.video.write(frame)
            return
        new_bp = self.owner.renderer.stage._make_baked_popup(
            popup, display_seconds, s.fps, min_hold_seconds=tuning.OVERVIEW_POPUP_MIN_HOLD_SECONDS,
        )
        s.baked_popups.append(new_bp)
        frame = self._redraw_other_cards(s, popup_base_frame, new_bp)
        if not s.is_video:
            frame = self._draw_arriving_card(s, frame, popup, new_bp, beat)
        self.owner.renderer.last_frame = frame
        s.video.write(frame)

    def _redraw_other_cards(self, s: _WalkState, frame: np.ndarray, new_bp: Optional[Dict]) -> np.ndarray:
        """A copy of popup_base_frame (a clean plate with no cards) with every OTHER active
        card (an earlier waypoint's, still fading) redrawn on this one frame;
        without it that card vanished for exactly this frame (a visible blink)."""
        frame = frame.copy()
        for other_bp in s.baked_popups:
            if other_bp is new_bp:
                continue
            other_popup = other_bp["popup"]
            if not known(CardSpot.from_popup(other_popup).beside_box):
                continue
            other_hud = self.owner.renderer.layout.walk_card_hud(
                other_popup, s.w, s.h, s.route_obstacles,
                lambda popup: self.owner.renderer.stage._active_card_boxes(s.baked_popups, exclude=popup),
                big=bool(known(CardState.from_popup(other_popup).big)),
            )
            other_alpha = self.owner.renderer.stage._popup_fade_alpha(other_bp)
            frame = self.owner.renderer.graphics.cards.render_popup_box(
                frame, other_hud, alpha=other_alpha, line_only=True
            )
            self.owner.renderer.pins.draw(frame, other_popup, s.n_points, scale=self.owner.renderer.pins.pop_scale(other_popup, self.owner.renderer.stage._pop_now, s.fps))
            frame = self.owner.renderer.graphics.cards.render_popup_box(
                frame, other_hud, alpha=other_alpha, skip_line=True
            )
        return frame

    def _draw_arriving_card(
        self, s: _WalkState, frame: np.ndarray, popup: Dict, new_bp: Dict, beat: _Beat,
    ) -> np.ndarray:
        """The new card on its arrival frame, faded in from the start like every
        later frame _composite_baked_popups draws it for (else the pin, already on
        this frame, would show a frame before its card)."""
        self.owner._walk_turn(s, beat)
        # A card that stays already has its badge's spot (_layout_recap_cards); looking for
        # another would show it there for one frame and jump back on the next.
        stays = known(CardSpot.from_popup(popup).stay_box) and not known(CardState.from_popup(popup).big)
        if not stays:
            self.owner.renderer.layout._layout_recap_popups(
                [new_bp], s.w, s.h, route_obstacles=s.route_obstacles,
                reserved_boxes=self.owner.renderer.stage._active_card_boxes(
                    s.baked_popups, exclude=popup
                ) + self.owner._stopby_notice_reserved(s.w, s.h),
            )
        hud_new = self.owner.renderer.layout.walk_card_hud(
            popup, s.w, s.h, s.route_obstacles,
            lambda other: self.owner.renderer.stage._active_card_boxes(s.baked_popups, exclude=other),
            big=bool(known(CardState.from_popup(popup).big)),
        )
        # Slide-up entrance (see _popup_slide_offset_y); a staying card doesn't slide.
        if known(CardSpot.from_popup(hud_new).beside_box) and not stays:
            bx, by = CardSpot.from_popup(hud_new).beside_box
            CardSpot.stamp(hud_new, beside_box=(bx, int(by + self.owner.renderer.stage._popup_slide_offset_y(new_bp))))
        # Line, then pin, then card: the pin is already in `frame`, so a combined call
        # would land the line over it.
        frame = self.owner.renderer.graphics.cards.render_popup_box(
            frame, hud_new, alpha=self.owner.renderer.stage._popup_fade_alpha(new_bp), line_only=True,
        )
        self.owner.renderer.pins.draw(frame, popup, s.n_points, scale=self.owner.renderer.pins.pop_scale(popup, self.owner.renderer.stage._pop_now, s.fps))
        frame = self.owner.renderer.graphics.cards.render_popup_box(
            frame, hud_new, alpha=self.owner.renderer.stage._popup_fade_alpha(new_bp), skip_line=True,
        )
        # Drawn LAST: the traveler sits on this pin the instant it triggers.
        self.owner._walk_draw_icon(s, frame, beat)
        return frame

    def _arrive_frozen(
        self, s: _WalkState, beat: _Beat, popup: Dict, popup_base_frame: np.ndarray,
        stopby_group: List[Dict],
    ) -> None:
        """Freeze: the map holds on the stop (arrival pause, card hold, then its
        stop-by batch). Cards of the stops just passed still inside their display
        time (`carried`) stay up over the whole freeze and fade on their own clock;
        popup_base_frame is a clean plate, so they used to vanish when the map stopped."""
        carried = s.frozen_cards = s.baked_popups
        s.baked_popups = []
        if not s.is_video and self.owner.renderer.post_arrival_hold_seconds > 0:
            self._arrival_pause(s, beat, popup, popup_base_frame, carried)

        display_seconds = float(popup["data"].get("freeze_seconds", _DEFAULT_FREEZE_SECONDS))
        # The voice may still be describing this stop when the planned hold would end:
        # same {go}-cue wait the flow-through branch gives, only ever extending the hold
        # (capped at _MAX_CUE_WAIT_SECONDS) so a freezing stop never cuts its narration off.
        depart_frame = known(PlaceTiming.from_popup(popup).depart_frame)
        if depart_frame is not None:
            needed = (int(depart_frame) - s.video.frames_written) / s.fps
            display_seconds = max(display_seconds, min(needed, _MAX_CUE_WAIT_SECONDS))
        # A CONNECTED stop-by hosting a batch has no settle-first beat: its card joins the
        # batch and fades in with the landmarks. A real waypoint host keeps the two-beat order.
        host_is_stopby = bool(stopby_group) and bool(popup["data"].get("is_stopby"))
        if not host_is_stopby:
            self._settle_card(s, popup, popup_base_frame, carried, display_seconds, stopby_group)

        # The landmarks behind this stop, in route order. Built from popup_base_frame (the
        # hold's last frame has the host's card mid-slide-out) with draw_host_card=False:
        # its one appearance was the settle above.
        if stopby_group:
            hud_settled = popup.copy()
            CardState.stamp(hud_settled, hud_corner=None)
            LeaderStyle.stamp(hud_settled, draw_leader_line=True)
            self.owner.renderer.last_frame = self._play_stopby_batch(
                s.video, popup_base_frame, popup, hud_settled,
                stopby_group, s.w, s.h, s.fps, s.n_points,
                route_obstacles=s.route_obstacles,
                draw_host_card=False, carried=carried,
                animate_host=host_is_stopby,
                total_display_seconds=display_seconds if host_is_stopby else None,
            )
        s.baked_popups, s.frozen_cards = carried + s.baked_popups, []

    def _arrival_pause(
        self, s: _WalkState, beat: _Beat, popup: Dict, popup_base_frame: np.ndarray,
        carried: List[Dict],
    ) -> None:
        """A beat on the traveler having just reached the pin. Pin only, no card:
        the hold loop after it fades the card in from scratch (a card at flat alpha
        here made one pop-in twice: opaque, then dipping to restart its fade)."""
        pause_frame = popup_base_frame.copy()
        self.owner._walk_turn(s, beat)
        self.owner.renderer.pins.draw(pause_frame, popup, s.n_points)
        self.owner._walk_draw_icon(s, pause_frame, beat)
        for _ in range(int(self.owner.renderer.post_arrival_hold_seconds * s.fps)):
            s.video.write(self.owner._draw_carried(
                pause_frame, carried, s.w, s.h, s.route_obstacles, s.n_points, s.fps
            ))

    def _settle_card(
        self, s: _WalkState, popup: Dict, popup_base_frame: np.ndarray, carried: List[Dict],
        display_seconds: float, stopby_group: List[Dict],
    ) -> None:
        """The host's own card fades in over the frozen map (re-rendered each frame so its
        alpha can ramp) and, unless a stop-by batch follows, lingers as a baked popup once
        the walk resumes. With a batch it is NOT appended: the batch makes the host's card
        vanish, and reappearing after it read as a stray "already shown image" flash."""
        lingering_bp = self.owner.renderer.stage._make_baked_popup(popup, display_seconds, s.fps)
        no_card = bool(CardSpot.from_popup(popup).no_card)
        if not (stopby_group or no_card):
            s.baked_popups.append(lingering_bp)
        stays = bool(known(CardSpot.from_popup(popup).stay_box)) and not known(CardState.from_popup(popup).big)
        hud_triggered = self.owner.renderer.layout.walk_card_hud(popup, s.w, s.h, s.route_obstacles, None) if stays else popup.copy()

        total_hold_frames = lingering_bp["total_frames"]
        fade_in_frames = lingering_bp["fade_frames"]
        temp_frame = popup_base_frame
        base_beside_box = None if stays else known(CardSpot.from_popup(hud_triggered).beside_box)  # a fixed card doesn't slide
        for i in range(total_hold_frames):
            alpha = 0.0 if no_card else min(1.0, (i + 1) / fade_in_frames)
            if stays:  # re-read every frame: its spotlight grows and settles while the map is held
                hud_triggered = self.owner.renderer.layout.walk_card_hud(popup, s.w, s.h, s.route_obstacles, None)
            if base_beside_box:
                bx, by = base_beside_box
                # Reuses _popup_slide_offset_y via a throwaway bp-shaped dict of this loop's progress.
                slide = self.owner.renderer.stage._popup_slide_offset_y(
                    {
                        "total_frames": total_hold_frames,
                        "frames_left": total_hold_frames - i,
                        "fade_frames": fade_in_frames,
                    }
                )
                CardSpot.stamp(hud_triggered, beside_box=(bx, int(by + slide)))
            # Line, then pin, then card: the base's own pin(s) are baked in already.
            temp_frame = self.owner.renderer.graphics.cards.render_popup_box(
                popup_base_frame, hud_triggered, alpha=alpha, line_only=True
            )
            self.owner.renderer.pins.draw(temp_frame, popup, s.n_points)
            temp_frame = self.owner.renderer.graphics.cards.render_popup_box(
                temp_frame, hud_triggered, alpha=alpha, skip_line=True
            )
            temp_frame = self.owner._draw_carried(
                temp_frame, carried, s.w, s.h, s.route_obstacles, s.n_points, s.fps
            )
            lingering_bp["frames_left"] = max(total_hold_frames - i - 1, fade_in_frames)  # for a zoomed frame
            s.video.write(temp_frame)

        self.owner.renderer.last_frame = temp_frame
        # [NOTE] [Animation] The hold loop writes straight to video, never through
        # _composite_baked_popups, so lingering_bp's frames_left never counted down; left alone
        # the card re-entered from scratch when the walk resumed. Jump to "just past its fade-in".
        lingering_bp["frames_left"] = lingering_bp["fade_frames"]

    def _hold_final_cards(self, s: _WalkState) -> None:
        """The walk is over with every stop's card still up (they stay for the whole
        walk): hold on that picture before the recap turns them into badges. Composited
        frame by frame, since the final stop's card pops as the walk ends and a frozen
        frame would hold it half faded-in."""
        if not (
            s.stop_popup and not s.is_video and self.owner.renderer.layout._cards_stay()
            and s.frame_before_popups is not None
        ):
            return
        beat = s.last_beat
        # long enough for the cards still waiting for their big turn
        behind = self.owner.renderer.layout._spot_free - s.video.frames_written
        for _ in range(max(int(tuning.RECAP_CARD_HOLD_SECONDS * s.fps), behind)):
            held = s.frame_before_popups.copy()
            held, s.baked_popups = self.owner.renderer.stage._composite_baked_popups(
                held, s.baked_popups, s.w, s.h, s.route_obstacles,
                active_popups=s.active_popups, total_points=s.n_points, fps=s.fps,
            )
            self.owner._walk_draw_icon(s, held, beat)
            self.owner.renderer.last_frame = held
            s.video.write(held)
