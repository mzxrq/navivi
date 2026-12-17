# services/vdoprocessing/spatial_renderer/walk_state.py

Notes moved out of `services/vdoprocessing/spatial_renderer/walk_state.py`, by the name they explain (first line numbers as of the move).

## _NoticeWriter

Passes frames to `video` through the cluster zoom, then draws the stop-by notice over them while
it is active, so every write path (walk, holds, batches) shows both.

## _WalkClock

The walk's own timeline. `wait` replays the current path frame that many
more times (a cued stop's hold, its popup still fading in) so the picture
stays in step with the voice. After a stop (its wait, card hold or
stop-by cards) `catch_up_due` re-times the walk to the NEXT cued stop once,
within _CATCH_UP_RANGE of its planned pace, so it never rushes or crawls
(an unreachable cue just lands a little late/early).

## _WalkState.last_leg_boundary

[NOTE] [Animation] path_history index of the most recently reached waypoint: the boundary
between "earlier, completed legs" (kept visible) and "the current leg" (hidden while its
arrival popup shows).

## _WalkState.pre_popup_frame

[NOTE] [Animation] Last frame's pins + route with no popup card baked in, captured only on
the final iteration: self.last_frame can carry a card mid fade-out, which the recap would
bake into its background and then draw again on top (a ghosted double image).

## _retime_walk

Re-times the walk from `index` to the next cued stop so it arrives on
its cue (within _CATCH_UP_RANGE); later stops' expected frames shift with it.
