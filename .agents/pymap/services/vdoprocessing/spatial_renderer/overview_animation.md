# services/vdoprocessing/spatial_renderer/overview_animation.py

Notes moved out of `services/vdoprocessing/spatial_renderer/overview_animation.py`, by the name they explain (first line numbers as of the move).

## module

The overview's frame-by-frame animation loop — split out of overview.py
(render_overview itself) so that file is left holding just the setup
(labels, path building, intro beat) and wrap-up (recap, summary, ending
highlight). The loop's per-frame steps are the `_walk_*` / `_arrive_*`
helpers below, passing their shared state through `_WalkState`.

## WalkAnimation._build_freeze_frame

Background + route line (respecting hide_route_on_popup) + pins
for ONLY already-arrived waypoints — used for the arrival pause and
popup when hide_upcoming_pins_on_popup is on, so a route with many
stops doesn't bury the one that just triggered under a scatter of
still-ahead pins.

## WalkAnimation._walk_zoomed_frame

The walk redrawn on the map at `view`: route, pins and walker at their zoomed places but their own size, and
the cards fading from their spots to clear ones by their zoomed pins (8.18, zoom_card_alphas); a card whose pin
is out of the zoomed view is gone meanwhile. The Route map's arriving card does the same at its own size.

## WalkAnimation._walk_zoom_spot

Where `popup`'s card goes while zoomed on `zoom`, at its closest view. Every card up during that zoom whose
pin is in view is placed together, so each keeps one spot for the whole zoom.

## WalkAnimation._walk_zoom_big_spot

Where the Route map's arriving card goes while zoomed on `zoom`: clear of the zoomed pins, the route and
the spots of the zoom's other cards. None when there is no room.

## WalkAnimation._apply_hud

Persistent overview top bar: the project's title, and what is left
of the route over the whole route (once the walk has an actual
position to measure from). Drawn through _NoticeWriter.write so every
frame this loop writes gets it, regardless of which branch (walk,
holds, batches) produced it — same reasoning as the stop-by notice
it's drawn alongside.

## WalkAnimation._draw_carried

`frame` with the cards in `carried` drawn on it for one frame (each
at its own place in its fade envelope, counting down); the ones done
are dropped from `carried` in place.

## WalkAnimation._animate_overview_frames

Drives the traveler along `smooth_path`, triggering pins/popups
(`standing_cards`: the intro's cards, up from the first frame) as it goes, and writes every frame to `video`. Mutates `self.renderer.last_frame`
and each popup dict's own "triggered" state in place (active_popups
is a list of dicts shared with the caller) rather than returning
them. Returns pre_popup_frame — the last frame's plain map+pins
plate (no popup cards baked in), captured right before the final
frame if there's a stop_popup to arrive at, used afterward by the
recap and the ending highlight's own lead-in zoom. None if there's
no stop_popup.

## WalkAnimation._animate_overview_frames.min_trigger_gap_frames

Waypoints placed close together can otherwise trigger back-to-back and pop the
current card out almost as soon as it appeared: this floor guarantees at least this
many frames between triggers, set far enough in the past not to block the first.

## WalkAnimation._animate_overview_frames.sequential_popups

[NOTE] [Animation] Real waypoints must pop up STRICTLY in route order: expected_frame +
proximity alone let a later pin satisfy both while the traveler is only passing near it
on a looping route. `sequential_popups` + `seq_ptr` gate each one on every waypoint
ahead of it having arrived. A HOSTED stop-by is excluded outright: _play_stopby_batch
triggers it, and leaving it here let seq_ptr stick on it forever, blocking every later
waypoint. Only a hostless loose stop-by still reaches the loop (pop-on-proximity).

## WalkAnimation._walk_one_frame

One frame of the walk: move the dot, queue/trigger arrivals, draw
pins and flowing cards, and write the frame (or, on an arrival, the
whole hold it starts).

## WalkAnimation._walk_one_frame.(line 392: `cx, cy = s.path_history[-1]`)

[NOTE] [Animation] Detected BEFORE the pin/popup drawing so a waypoint's pin and card
appear on the very frame it's reached; detecting after left them invisible until the
next frame drew fresh.

## WalkAnimation._walk_one_frame.(line 401: `if s.stop_popup and not s.stop_popup["data"]["trig`)

[NOTE] [Animation] stop_popup (the "E" pin) is excluded from the proximity loop (the
recap/ending highlight handle its arrival), but the pin drawing keys off "arrived", so
flag it here or its pin never shows on the main map.

## WalkAnimation._walk_one_frame.(line 417: `if s.stop_popup and at_end:`)

[NOTE] [Animation] Only the last iteration's pre-popup frame is read (by the recap), so
skip the full-resolution copy on every other frame.

## WalkAnimation._walk_one_frame.s.frame_before_popups

The clean plate BEFORE any flowing card goes on: a freeze/batch holds it for seconds,
and a stale still-fading card baked into it would show next to the new stop's card.

## WalkAnimation._track_mode

The travel mode at this frame; records it (with the leg color, when
the route has per-leg colors) and the HUD's progress fraction.

## WalkAnimation._frame_without_current_leg

[NOTE] [Animation] "Point to point" snapshot for hide_route_on_popup: every earlier
leg stays drawn, only the CURRENT one (since the last waypoint) is left off, so
arriving doesn't erase the route travelled so far. Built separately from the walk
frame because pins must render on top of the route line there.

## WalkAnimation._draw_arrived_pins

Every waypoint is shown once up front on the intro frame, but from
here on a pin only reappears once the traveler reaches it.

## WalkAnimation._draw_walk_pins.(line 501: `if s.stop_popup and at_end:`)

The recap draws a plain dot per stop, so it gets the plate from BEFORE the
teardrop pins go on (dots over pins would leave each teardrop sticking out).

## WalkAnimation._trim_cards_for_return

Once every real waypoint has been QUEUED, only the final destination is
ahead (the "Return" stretch: just line, pins and banner), so every card but
the last stop's is cleared, with no fade. `triggered_popup is None` lets
the frame the last waypoint itself triggers play out normally.
