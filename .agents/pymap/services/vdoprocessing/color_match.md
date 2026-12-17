# services/vdoprocessing/color_match.py

Notes moved out of `services/vdoprocessing/color_match.py`, by the name they explain (first line numbers as of the move).

## module

Pulls a generated attraction clip's colours back to its source photo.

Wan "grades" what it generates: contrast and saturation climb over the clip,
and each extension segment can jump in brightness (a 石標 clip went from the
photo's L 132 / spread 62 to L 164 / spread 86). The prompts ask for the
original colours, but only this pass guarantees them: every frame's LAB mean
and spread are matched to the photo's (the same crop Wan saw), with the
per-frame correction smoothed over time so content moving in and out of view
doesn't make it flicker.

## _crop_to_aspect

The centre crop of the photo with the clip's aspect ratio - the part
of the photo the clip actually shows.

## correct_frame

frame_bgr with its LAB mean/spread moved to target_stats (strength
1.0 = fully, 0 = untouched). The lightness gain is clamped so a nearly
flat frame can't be blown up, and the colour (a/b) gain never goes above
1: it only takes back saturation Wan added, so it can never amplify a
faint tint Wan left in a grey area into a visible colour.

## match_clip_to_photo

Rewrites video_path in place with its colours matched to photo_path.
Returns False (leaving the clip untouched) when switched off or on any
failure.
