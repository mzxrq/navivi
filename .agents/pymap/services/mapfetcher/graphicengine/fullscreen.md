# services/mapfetcher/graphicengine/fullscreen.py

Notes moved out of `services/mapfetcher/graphicengine/fullscreen.py`, by the name they explain (first line numbers as of the move).

## module

Fullscreen popup scale-up transition, B-roll playback, and the consolidated
freeze -> scale -> optional B-roll -> hold -> fade sequence.

## _crop_to_popup_ratio

Center-crops the popup image to a fixed 16:9 ratio (trimming whichever axis is oversized) so it fills the
frame with no letterboxing once scaled up.

## _scale_up_frames

The card growing from its small box (x, y, w, h) to the whole frame over `scale_frames` frames.

[NOTE] [Animation] Cubic ease-out (1 - (1-progress)^3): fast at the start, settling gently into the
fullscreen size instead of a linear, mechanical-feeling scale.

## _scale_up_frames.blur_amount

Rack-focus blur: sharp at rest, blurred while mid-scale — the
snap from small card to fullscreen reads as a deliberate
whip/zoom rather than a plain resize. Blur strength eases out
to 0 as the scale-up finishes.

## _cover_crop

"Cover" scaling: scales by the LARGER of the two ratios so the frame fully fills target_w x target_h with
no letterboxing, then center-crops the overflow off whichever axis ends up oversized.

[NOTE] [Animation] Rounded UP (ceil, not truncated) so the scaled frame can never come out a pixel short of
target_w/target_h and leave a sliver of whatever's behind it exposed at the crop's edge.

## FullscreenPopup.generate_fullscreen_popup_transition.(line 131: `box_x, box_y, total_w, total_h = self.engine.cards`)

Same geometry render_popup_box itself used to draw the card this
is scaling up from (including its beside_box, when the card was
placed by _layout_beside_popups) — using a different box here
(as this used to, with its own hardcoded size/position guesses)
let the growing image start from a visibly different spot than
the small card actually sat at.

## FullscreenPopup.play_fullscreen_video.n

Streamed, not read whole first: a minute of 1080p is ~11 GB of frames. Only the fade-out's frames wait.
[NOTE] [Animation] Cross-fades the B-roll's own first/last frames into the enter/exit frame it's sandwiched between, so the cut to/from the video isn't a hard jump. Capped at a third of the clip so a very short clip doesn't fade across its entire runtime.

## FullscreenPopup.play_fullscreen_popup_sequence

Confirm the popup's current position and photo (a brief static
hold on the small card, confirm_seconds) -> gradually resize it to
fill the screen (scale_seconds, ~2-3s by default — slow and
deliberate rather than a snap cut) -> progressive blur, then cut
(blur_seconds, ~0.5s). A B-roll video (popup_video), when set,
takes over immediately once the scale finishes instead of the
blur-and-cut; otherwise the caller's own next beat follows the
blur.
