# services/draft_timeline.py

`python main.py draft_timeline '{"job_config": …}'` answers with the whole video before its media exist:
`parts` are `timeline.json` tracks (built by the render's own `scene_clips` / `legs_clips` / `assemble`, so names,
order, cards and texts are a render's), `jobs` are what `make <job>` (services/cli/draft_commands.py) can make, in
making order. Read-only for the app: it only writes the notes below. A page-layout project gets no draft
(`page_layout: true`): its clips are composed over the whole list after a render.

## draft
A part adds to its track: `state` (`ready`: the file is there, maybe out of date; `live`: a walk that plays from its
plan and has no current video; `estimated`: nothing yet, `duration` is a guess), `jobs` (what it waits for) and
`voice: "estimated"` with no `audio_path` while its voice is missing. An older version of a part stays in the list
while it is remade. Job states: `missing`, `stale` (it is there, made from something else), `ready`.

Each job also has `seconds`: how long making it takes on this PC (`render_estimate.Speed`), or making it again when it is
ready. The first voice to be made carries the start of the voice server. `record_seconds` is each walk's recording, which
only an export needs; `export_rates` the export's seconds per second of video for each size.

## walk_key
What a walk shows but its color. It errs towards making a walk again: settings are listed by what does *not* show on
a walk (`_NOT_ON_WALKS`), so a new setting remakes walks until it is added there. Every stop's position counts for
every walk, as the walks show how far is left. The words said on the way to a stop, cues included, count for that walk
only, not for the next one, which starts there. The ending has a key of its own (`finale_step.read_finale`), without
the settings in `NEVER_SHOWN`: it takes 3 minutes to make. A setting only the app reads (the export dialog's, the
editor map's) belongs in `APP_ONLY`; forgetting one makes an ordinary export remake a finished video.

## _state
What a part was made from is noted in `.navivi/made/<job>.txt`, one file each, because a draft can be read while a
job writes. `render_pieces` cannot tell: it compares with the last whole render, which this way of working may never
run. A part without a note goes by `render_pieces`, and when that calls it current it is noted as such, so later
edits are seen. A whole render checks every part itself, so it removes the notes and drafts (`forget_notes`).

## _key
What a part is made from, as one text; the app compares it to know whether a failed part is worth another try.
Regenerate by hand (intro, outro, overview, `leg NN --force`) writes the note too, else the worker would make the part
again. `part_key` is read before the work, so an edit made meanwhile leaves the part out of date.

## DRAFT
`Cache/live/<project>/NN/draft.json` means the walk's plan is ahead of its video. The folder then also holds what a
recording leaves beside its clip (cards, `.timing.json`, `_pieces.json`, `endview.json`, `nofade`), which the timeline
builder and the next walk's opening camera (`RouteAnimator._end_view`) read from there. Recording the walk
(`leg NN --force`) removes it.

## _Draft._walks
The last walk is also recorded when the ending opens on its last frame (`finale_step._shrinks` is false).
The first missing walk comes before the voices, as long as its voice is estimated, so something plays soon; it is
made again once its voice is there.

# services/cli/draft_commands.py

## make
Answers with the new draft, which saves the app a second start of Python. `--keep-server` leaves the voice server
running for the next voice (38 s for the first, 10 s for each one after); `make idle` stops it when no voice follows.
`--force` is "Regenerate": no kept take, raw clip or finished clip is used again, but for voices and sentences the user
locked. A walk made again empties its note, so its old recording no longer counts and the export records it anew.

## _script
`voice:script` writes the overview's script with the project's AI model when there is none, or an automatic one for
other stops, as a whole render does. It is a job of its own, before `voice:overview`, because it decides that voice's
length, and because the app must take the text over before it saves. Not listed with "AI features" off. The model is
unloaded afterwards: the voices need its memory.
