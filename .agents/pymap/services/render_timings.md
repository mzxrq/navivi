# services/render_timings.py

What this PC's own renders teach the time estimate. One row per piece really made: its size and its seconds.

## piece

The caller sets `units` once the piece is finished. 0 (reused, or failed quietly) and an exception record nothing: a reused
clip that took 0.1 s used to be learned as this PC's speed. A piece inside another is taken off its parent, so a stage's
own time is only what it does around its pieces (starting, waiting, joining).

## rate

Total seconds over total units, not the mean of the rates: a very short clip must not count as much as a long one.

## StageRecorder

`<stage>:made` and `<stage>:idle` are kept apart, as a stage that reuses everything skips the server starts and waits.
The stage names are the ids in `pipeline.STAGES`.

## clips

`img2vdo._time_clip`: kept raw photo clips take no time, so only the photos really made count (their share of the seconds, under
the slowest effect among them); a clip only joined from kept ones is a `refit`.
