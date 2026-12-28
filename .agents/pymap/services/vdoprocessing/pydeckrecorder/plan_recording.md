# services/vdoprocessing/pydeckrecorder/plan_recording.py

A walk's live plan (live_plan.py) already holds every instruction the recorder would give its page, so a walk that is recorded for the
export is filmed from it: nothing is worked out again, and the frames can be shared out over several browsers.

## _shares

Each page gets a run of neighboring frames. A page first gets every instruction before its first frame, so it starts from the same
state. A frame with a camera move costs about three still ones (`_MOVE_COST`): the shares are cut by cost, not by count.
`tuning.WALK_PAGES_AT_ONCE` is 2: on 6 cores 3 and 4 browsers were no faster (20.2 / 20.9 / 22.2 s), because each draws with all of them.

## _film

The map is waited for only at the first frame and after a real camera move (`_camera_moves`): the plan often sends a `viewState` that
says what the page shows already.

## Limits (6-core PC, no graphics chip)

One picture costs 33 ms at best, 77 ms in practice; a camera move 0.3 to 0.7 s, because new map tiles load and are drawn.
