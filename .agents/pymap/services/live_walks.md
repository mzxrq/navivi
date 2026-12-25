# services/live_walks.py

## live_walks

What the video editor asks (utility mode `live_walks`, beside any running job) when Video opens, after every job and before an export.
Python alone decides what is out of date, with the parts the recorder noted in `02_waypoint_NN_inputs.json`.

- `recorded`: the video has the walk's color now. A video from before the color was noted counts as having it.
- `plan`: only when every part but the color is the one the video was made with. `inputs.json` lies beside `plan.json`, because a plan
  without the themed look is about 15 MB (every info box picture is in it) and this must answer in about 2 s for a whole project.
- Leg 00 is the way from an added start: no stop's color.
- A walk is left out when the project has a themed look and no `.cards.json` lies beside the clip, or the other way round: its info boxes
  are drawn into the picture (or lie on the timeline), so recording it alone would lose or double them. "Make cards editable" does the whole job.

- A walk with a `draft.json` beside its plan (services/draft_timeline.py) is always listed, not `recorded`, and plays its plan: the plan
  is ahead of the video, or there is no video.

## _sweep

The plans are a cache. The open project's folder is touched, others unused for 30 days are removed.
