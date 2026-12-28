# services/vdoprocessing/pydeckrecorder/live_plan.py

A walk's video is pictures of a map page that gets instructions. The plan is those instructions in order, with how many came before each
frame, so the editor can show any frame of the walk without the video. Every recording leaves one; `leg NN --live` makes only the plan
(no pictures, no FFmpeg, the project's folder untouched).

## _HEAD

The page's own policy and a loader that runs the script its parent sends. The player itself is in the app (`features/editor/live/page.js`),
so an old plan gets the newest one. The page may reach `https:` only, never the app or local files.

## COLOR_PART

The player paints the line, the ring round the walker and its dot, so a new color is no reason to make a plan again. A line in height
colors keeps them.

## FILES

`live://<name>` stands for the plan's folder; the app puts the folder's address in its place.

## LivePlan.save

The map key becomes `location.hash`; a key anywhere else stops the plan. A failure only warns during a recording: the video is what
counts there. The folder is written as `NN.part` and swapped, so a stopped job leaves the old plan.

## _WatchedPage

Notes every instruction the recorder gives. A frame is noted by the count of instructions before its picture, not before its place in
the video: the recorder takes pictures ahead.

## LivePlan.is_current

Whether the kept plan can be filmed (plan_recording.py): same version, inputs and line color, and `"finished"`, which `_plan_live`
notes last, after the files that lie beside the plan. A job stopped before that, or a plan left by a recording, is not filmed.
