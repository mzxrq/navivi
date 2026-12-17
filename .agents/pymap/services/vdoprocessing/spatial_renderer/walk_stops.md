# services/vdoprocessing/spatial_renderer/walk_stops.py

Notes moved out of `services/vdoprocessing/spatial_renderer/walk_stops.py`, by the name they explain (first line numbers as of the move).

## WalkStops._play_stopby_batch

Plays every unconnected stop-by attached to `host_popup` over the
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
description and the batch share one timer.

## WalkStops._play_stopby_batch.held

[NOTE] [Pacing] Only the first STOPBY_BATCH_MAX_HELD get a held card (the narration never
names more); a longer group froze the video well past the voice. The rest still get
their pin baked into the plate, like a "no room for a card" landmark.

## WalkStops._play_stopby_batch.group

animate_host: the host joins the SAME laid-out group (not sliced by
STOPBY_BATCH_MAX_HELD, it's the actual stop) and holds as long as the batch.

## WalkStops._play_stopby_batch.(line 101: `self.owner.renderer.layout._layout_recap_popups(`)

Laid out TOGETHER in one pass so they all appear at once instead of
each sliding into whatever spot was free after the last settled.

## WalkStops._batch_plate

The stop-by batch's frozen plate (host line/pin/card drawn in) and
the boxes the landmark cards must keep off.

## WalkStops._batch_plate.(line 134: `if not getattr(self.owner.renderer, "_stopby_notic`)

The first stop-by of the video also explains what these round markers are
(bottom-left ribbon + card, see _start_stopby_notice); the cards are kept off it.

## WalkStops._play_batch_cards

Fades the placed landmark cards in and back out TOGETHER over
`batch_seconds`, then bakes their pins into `plate`; returns the last frame.

## WalkStops._play_start_batch

Index 0 never "arrives" through the trigger loop, so a stop-by batch
hosted by the start pin is played here, once, right before the walker
sets off (draw_host_card=False: only its pin, already on every frame).

## WalkStops._queue_if_reached

Queues (not triggers) a not-yet-triggered popup the traveler is
passing right now: queued immediately so a popup is never missed just
because the trigger cooldown hasn't elapsed (gating the proximity check
on it could let the traveler move past a clustered pin entirely).

## WalkStops._queue_if_reached.(line 220: `if known(CardState.from_popup(popup).stopby_host) `)

A stop-by hosted by a waypoint's batch plays during that host's stop
(see _play_stopby_batch); triggering here too would show it twice.

## WalkStops._queue_if_reached.expected_frame

Raw pixel distance alone isn't "arrived": a route that loops can pass close to a
pin long before reaching it. expected_frame (overview.py) is the pin's own position in
the path's time sequence; the tolerance only absorbs its estimation jitter.

## WalkStops._queue_if_reached.near_enough

A stop-by can sit off the drawn route entirely, so time alone is enough for it;
only a real waypoint must also be near the traveler on screen.

## WalkStops._queue_if_reached.popup["data"]["arrived"]

[NOTE] [Animation] Pin is "arrived" on the frame the traveler gets there; "triggered"
only flips after the cooldown, seconds later in a cluster, which made the pin pop late.

## WalkStops._pop_trigger

Dequeues the next popup once the trigger cooldown allows. The cooldown
shrinks (to a floor) the more is backed up: a fixed one could outlast the
remaining frames and leave queued waypoints never shown.

## WalkStops._pop_trigger.(line 289: `_, fresh_border_color, _ = self.owner.renderer.pin`)

border_color was set before any waypoint had "arrived", so it is the pre-arrival
marker color; recompute now so the card border matches its pin.

## WalkStops._walk_arrive

A waypoint triggered on this frame: lay its card out and play its
arrival, either flowing (the walker keeps moving) or frozen.

## WalkStops._walk_arrive.spot_now

[NOTE] [Animation] Laid out once and kept on the popup so the arrival pause, the hold
and the lingering HUD all reuse the identical spot; every card already on screen is
reserved or this lone popup could land on a still-visible neighbour.

## WalkStops._walk_arrive.(line 328: `if self.owner.renderer.hide_upcoming_pins_on_popup`)

Shared base for the arrival pause and the popup: only already-arrived pins when
requested, so the pause and the popup read as one "you arrived" beat.

## WalkStops._walk_arrive.stopby_group

[NOTE] [Animation] Waypoints flow through by default (the traveler keeps moving); one
only freezes with "freeze_frame": true. A waypoint hosting unconnected stop-bys always
freezes: their cards are played over its held frame.

## WalkStops._plan_cue_wait

Sets clock.wait: reached before the voice gets to this stop's cue, the walker
stops here and the picture holds (card showing) until the voice catches up. A
cue at the start of a sentence always waits at least cue_wait_frames, and a stop
described until its {go} waits for it (arriving late shortens the stop, never
runs it past the {go}). Returns the map-style card scale when this is a map stop.

## WalkStops._flow_display_seconds.display_seconds

The card rides along for roughly this leg (so it hands off to the next popup about
when that waypoint is reached) and stays up while the walker waits.

## WalkStops._flow_display_seconds.display_seconds

Every stop's card stays up to the end, at its one spot and size (a map stop's big card closes
first, then stands there: _composite_baked_popups).

## WalkStops._wrap_up_earlier_cards

Forces every OTHER still-active, not-yet-fading flow-through card into
its fade-out the moment a later stop arrives. frames_left only counts down
while a card is drawn, so one that started late (behind others) could run
its full duration long after the traveler moved on. Never before the card
has had POPUP_MIN_DISPLAY_SECONDS on screen (else it "blinks": gone a frame
or two after fading in) and OVERVIEW_POPUP_MIN_HOLD_SECONDS fully shown.
The floor is deliberately unconditional: shrinking it under a deep backlog
once left cards under their guaranteed 2 s.

## WalkStops._arrive_flowing

Flow-through: no held frame, no arrival pause. The card rides along as
a HUD overlay beside the waypoint's pin and this one frame is written
here before the loop resumes normal per-frame compositing.

## WalkStops._redraw_other_cards

A copy of popup_base_frame (a clean plate with no cards) with every OTHER active
card (an earlier waypoint's, still fading) redrawn on this one frame;
without it that card vanished for exactly this frame (a visible blink).

## WalkStops._draw_arriving_card

The new card on its arrival frame, faded in from the start like every
later frame _composite_baked_popups draws it for (else the pin, already on
this frame, would show a frame before its card).

## WalkStops._draw_arriving_card.stays

A card that stays already has its badge's spot (_layout_recap_cards); looking for
another would show it there for one frame and jump back on the next.

## WalkStops._draw_arriving_card.frame

Line, then pin, then card: the pin is already in `frame`, so a combined call
would land the line over it.

## WalkStops._arrive_frozen

Freeze: the map holds on the stop (arrival pause, card hold, then its
stop-by batch). Cards of the stops just passed still inside their display
time (`carried`) stay up over the whole freeze and fade on their own clock;
popup_base_frame is a clean plate, so they used to vanish when the map stopped.

## WalkStops._arrive_frozen.depart_frame

The voice may still be describing this stop when the planned hold would end:
same {go}-cue wait the flow-through branch gives, only ever extending the hold
(capped at _MAX_CUE_WAIT_SECONDS) so a freezing stop never cuts its narration off.

## WalkStops._arrive_frozen.host_is_stopby

A CONNECTED stop-by hosting a batch has no settle-first beat: its card joins the
batch and fades in with the landmarks. A real waypoint host keeps the two-beat order.

## WalkStops._arrive_frozen.(line 555: `if stopby_group:`)

The landmarks behind this stop, in route order. Built from popup_base_frame (the
hold's last frame has the host's card mid-slide-out) with draw_host_card=False:
its one appearance was the settle above.

## WalkStops._arrival_pause

A beat on the traveler having just reached the pin. Pin only, no card:
the hold loop after it fades the card in from scratch (a card at flat alpha
here made one pop-in twice: opaque, then dipping to restart its fade).

## WalkStops._settle_card

The host's own card fades in over the frozen map (re-rendered each frame so its
alpha can ramp) and, unless a stop-by batch follows, lingers as a baked popup once
the walk resumes. With a batch it is NOT appended: the batch makes the host's card
vanish, and reappearing after it read as a stray "already shown image" flash.

## WalkStops._settle_card.lingering_bp["frames_left"]

[NOTE] [Animation] The hold loop writes straight to video, never through
_composite_baked_popups, so lingering_bp's frames_left never counted down; left alone
the card re-entered from scratch when the walk resumed. Jump to "just past its fade-in".

## WalkStops._hold_final_cards

The walk is over with every stop's card still up (they stay for the whole
walk): hold on that picture before the recap turns them into badges. Composited
frame by frame, since the final stop's card pops as the walk ends and a frozen
frame would hold it half faded-in.
