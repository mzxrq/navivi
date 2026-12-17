# services/vdoprocessing/sign_lock.py

Notes moved out of `services/vdoprocessing/sign_lock.py`, by the name they explain (first line numbers as of the move).

## module

Pastes the photo's real signs back over a generated clip.

Video models redraw kanji as kanji-like shapes. The photo's text regions are
found once (RapidOCR detection only), tracked into every frame by SIFT matches
in the surrounding area, and the photo's own pixels are warped over them with
a soft edge and the frame's colours. Frames where a sign can't be tracked keep
the generated pixels.

## _snap

quad refined by ECC alignment of the photo's sign onto the frame; None
when it doesn't line up (correlation under SIGN_LOCK_MIN_CORR) - a drifted
track would otherwise paste a ghost sign beside the real board.

## _follow

quad carried from the previous frame by optical flow around it - once
the model has redrawn the sign too far for a match against the photo.

## smooth_track

Fills gaps up to SIGN_LOCK_MAX_GAP frames and averages the corners over
SIGN_LOCK_SMOOTH frames either side, so the pasted sign doesn't jitter.

## fade_weights

1 inside a tracked run, ramping to 0 over SIGN_LOCK_FADE_FRAMES toward
an untracked frame (clip ends don't count).

## lock_signs

Rewrites video_path in place with the photo's signs pasted back.
Returns False (clip untouched) when off, nothing to lock, or on failure.
