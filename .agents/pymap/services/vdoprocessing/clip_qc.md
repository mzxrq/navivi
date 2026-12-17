# services/vdoprocessing/clip_qc.py

Notes moved out of `services/vdoprocessing/clip_qc.py`, by the name they explain (first line numbers as of the move).

## module

Finds where a generated attraction shot stops being its photo.

Each frame is matched to the photo (SIFT + RANSAC homography: the camera
move), then cut into patches; a patch the photo doesn't have near the spot the
camera model maps it to is content Wan made up - an invented sign, a hand, a
person. Parallax only shifts patches a little, so real camera motion passes.

## frame_problems

(share of patches not found in the photo, size of the biggest
connected group of them, share of patches mapping outside the photo).

## scene_lost_frame

First frame (checked every `step`) sharing too few features with the photo
to still be the same place, or looking past its edge, None if all is well.
Epipolar inliers, not a homography: a real walk changes perspective.
Calibrated 2026-10-07: test23's station walk kept >= 15 of 254 inliers and
<= 4% of the frame outside the photo, 西ノ庄駅's <= 13%; the invented
forest corridor fell to 8 of 647 at 1.0 s; the 葛城第二経塚 walk turned onto an
invented road, 21% outside at 1.5 s and climbing.

## forward_push

How far a clip moves forward: summed frame-to-frame zoom, in percent.
2026-10-07: test23's walk ~103, 西ノ庄駅's ~83; 猿坂峠's (stood still) ~2,
葛城第二経塚's (turned sideways) ~7.
