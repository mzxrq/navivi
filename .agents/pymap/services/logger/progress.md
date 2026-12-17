# services/logger/progress.py

Notes moved out of `services/logger/progress.py`, by the name they explain (first line numbers as of the move).

## module

Shared live-status tracker for the CLI and rendering engines.

Both main.py's CLI wrapper functions AND the actual production pipeline
(services.vdoprocessing.videopipeline, route2vdo.py, the spatial_renderer's
per-leg route rendering) import the same `tracker` singleton here, so a
waypoint being processed deep inside the real render engine shows up with
the exact same "[mm:ss] [n/N] ..." status line as running main.py's test_*
commands directly — one live-updating line per process, not a separate
progress mechanism per module.

## warn_user

Something was left out of a video that still gets made: one `NAVIVI_WARNING {"code", "detail"}` line on
stderr, shown on the app's review and finish screens (code: "voice", "music", "subtitles" or "logo").

## StepTracker

Shows what the pipeline is doing right now as a single in-place
terminal line — no persistent step log, just "what's happening at this
moment" (e.g. which waypoint is currently being processed), overwritten
in place and erased once that work is done rather than piling up one
line per step/item. Every line is stamped with elapsed time since the
process started, and — for a multi-stage run (see `stage`) — an overall
"[n/N]" counter, so a long run still reads as "how far along am I"
rather than just "what's happening right this second".

Deliberately silent unless stderr is a live terminal — when Tauri spawns
this script, stderr is a pipe (not a tty), so this never emits ANSI
control codes into the render-error stream or JSON parsed from stdout.

## StepTracker.announce

Tells the app the whole stage list before the first stage: one line `NAVIVI_STAGES [{"id", "label"}, ...]`
on stderr (the app reads it in utils/pipelineLog.ts and names stage n after the n-th entry, so it never
matches titles). It also sets the "[n/N]" total. Every later stage() call is the next entry.

## StepTracker.stage

Marks the start of a new top-level pipeline stage. `total` (the
overall stage count) only needs to be passed once, by whichever
caller knows it up front — every show() call after this, including
ones made deep inside a per-waypoint loop in a totally different
module, then carries this stage's "[n/N]" until the next stage()
call, since the tracker is a single shared instance for the whole
process.

## StepTracker.begin_substeps

Marks the start of a loop of roughly-uniform-cost items (e.g. one
map tile fetch per waypoint leg, one TTS call per line) so
`show_item()` can append a live ETA — average time-per-item so far
in THIS loop, times the items still remaining. Call once right
before the loop starts; `total` doesn't need to match the stage's
own [n/N] counter (a stage can run several substep loops back to
back, e.g. TTS generation then subtitle burning).

## StepTracker.show_item

Like show(), but for the Nth (1-based) item of the loop started
by begin_substeps() — appends an "ETA ~mm:ss" estimate once at
least one prior item's duration is known to average from. Silent
(no ETA suffix) on the very first item, since there's nothing yet
to average.

## tracker

[NOTE] [Core] One shared instance per process — imported by main.py and by the
production render engine (videopipeline/*, route2vdo.py, spatial_renderer)
alike, so all of them report progress on the same live status line.
