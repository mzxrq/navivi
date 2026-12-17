# services/vdoprocessing/pydeckrecorder/leg_arrival.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/leg_arrival.py`, by the name they explain (first line numbers as of the move).

## _pull_out.(line 76: `await page.wait_for_timeout(400)`)

Same tile warm-up problem as the intro's, mirrored:
the outro just swept zoom all the way down to
`topdown_zoom` in <2s, so give Mapbox a real beat
to finish loading those low-zoom tiles before the
clip ends on this frame (it's also what the NEXT
leg's own intro warm-up starts from, visually).

## _arrived_frame.(line 91: `total_m, total_min, total_dist_text = 0.0, 0, "0 m`)

The countdown ends on 0 and holds there. It used to swap in the leg's own total here ("the
walk you just did"), but under the same label as the countdown it read as the counter
jumping back to the start (2026-11-21).

## _arrival_photo

Recentres on the destination pin and plays its photo. Returns (cut_on_arrival, lon, lat): whether the
clip ends on the photo, and where the camera is now.

## _arrival_photo.target_px

Slide the camera so the destination pin lands at a fixed screen spot (centered,
a bit below middle) instead of wherever the whole-leg locked frame left it --
that guarantees the popup card growing above the pin, and the pin's own name
pill below it, always have room, regardless of which way this leg ran.

## _arrival_photo.view

The camera was just recentered above so the plain "directly above the pin"
spot always has room -- prefer_top keeps it there instead of letting
`_clear_card_spot`'s route-avoidance nudge it off to a side over a few
covered route pixels, while still dodging real HUD chrome if it ever has to.

## play_arrival

Holds the arrived frame (banner and marker on screen) so a viewer has time to register where this is,
instead of cutting away the instant the walker reaches the destination. The walker's halo and dot sit on top of
the destination pin and are bigger than it, so they are cleared first to let the pin read.

## play_arrival.(line 208: `if dest_popup_image:`)

Brief hold on this plain arrived frame before the
photo takes over -- without it, the clip cuts straight
from "still walking" to "photo popping in" the instant
the walker stops, with no beat to register arrival.

## play_arrival.pre_popup_hold_frames

The arrived map holds for the freeze, then the small
photo card pops up and waits for the rest of the voice
(small_hold_seconds below, shortened by the freeze so
the clip's length doesn't change).

## play_arrival.cut_on_arrival

EVERY leg's own destination photo plays here, RIGHT as
the walker arrives (before the plain hold below),
anchoring its leader line to the destination pin's real
on-screen position under the now-locked camera (unlike
at the opening, where the topdown-to-locked transition
is still animating) -- not just leg 0's. cut_after=True:
no fade-out, no outro
afterward -- the clip ends right on the fullscreen
arrival photo, a hard cut instead of fading back to
the map first. Skipped (falls back to a plain hold +
the normal outro) only when this leg's destination has
no popup photo at all.

## play_arrival.outro_frames

Outro: the reverse of the intro above -- eases the
locked whole-leg framing back OUT to the same top-down
establishing shot (pitch 0, north-up, zoomed out,
centered exactly on the destination marker) so this
clip ENDS on an overview shot, and the next leg's clip
(see intro block) starts on its own overview shot and
descends back in -- cutting the two together reads as
the camera changing focus to a new stretch of road.
Skipped entirely when the arrival photo just cut the
clip -- there's nothing left to ease back out FROM,
the fullscreen photo was already the last frame.
None either when the next leg carries on from this camera (end_view_path).
