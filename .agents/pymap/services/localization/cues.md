# services/localization/cues.py

Notes moved out of `services/localization/cues.py`, by the name they explain (first line numbers as of the move).

## module

Timing cue tags inside narration scripts.

A script may carry inline tags that mark moments the video has to land on:

    {start}   the walk begins moving here
    {arrive}  "we are nearly there" - the walker nears the stop
    {end}     the stop is reached here
    {n}       overview only: visible waypoint number n is reached here. Said again,
              it is the stop that returns there (recorded as "n#2", its {go} as "gon#2"),
              so the first time is kept
    {go}      overview only: the description of the stop before it ends here -
              the walker waits at that stop until now, then heads on. Recorded
              as "go<n>" (n: the last {n} before it); ignored before any {n}
    {goPreN}  no longer used; still matched so an old script never speaks it
    {distance} overview only: the closing line's distance summary ("…24km
              の旅でした") ends here - the ending highlight holds at least
              until now, so it isn't cut short with that line still playing.
    {open}    intro only: the intro's heading (title text) appears here
    {close}   intro only: the intro's heading fades out here
    {photo:X} intro only: the photo of the stop named X shows from here
              (recorded as "photo1:X", "photo2:X", ... in order)
    {next}    attraction narration only: the stop's next photo comes in here
              (recorded as "next1", "next2", ...; see audio_step._write_photo_cuts)
    {view}    leg narration only: the next street view card pops in here, and {/view} takes
              it down (recorded as "view1"/"viewend1", ...; without {/view} it goes at the end
              of that sentence; see leg_sequence.street_view_cues). {view wait} also stops the
              walker at the street view's spot while its card is up ("viewwait1", ...).
              {view:X} / {view wait:X} pick the street view named X ("viewname1:X") instead of the next one
    {turn}    the same for the leg's automatic turn photos (Mapillary): {turn} … {/turn}, {turn wait}
              ("turn1"/"turnend1"/"turnwait1", ...)
    {at N}    leg narration only: the walker must be at the leg's Nth turn (leg_script.leg_turns, 1-indexed)
              when this cue is reached, rushing ahead of its piece's own pace if it must (recorded as
              "at1:N", "at2:N", ...; see pedestrian._at_points_plan). {at N%}: at N% of the distance of
              its piece (the walk toward this narration's stop) instead ("at1:50%").

Tags are never spoken. They are stripped before TTS and subtitles, and the
position each one had in the spoken text is kept so its time can be worked out
from the real audio afterwards (see `cue_times`).

## Cue.(line 57: `tag: str`)

"start" | "arrive" | "end" | "1", "2", ... | "go1", "go2", ...; the "course"
overview also has "extras" (the stop-bys appear; "route" is an old tag, still matched so it is never spoken);
both styles have
"closed" (the places that can't be visited appear, after the stop-bys); each {scene}
in the opening becomes "scene2", "scene3", ...: the text-led intro cuts to its next scene there

## _close_views

A {view} with no {/view} (or {turn} with no {/turn}) ends with its sentence (the next 。！？ after it, or
the end of the script).

## tags_at_sentence_start

Tags of the cues that open a passage (the very start of the script, or
right after a line break): the voice starts speaking about that place at
the cue, so the video waits a moment there to stay in step with it. A cue
written right after a sentence's 。！？ closes that sentence ("...です。{1}")
and gets no extra wait - the walker simply arrives as the sentence ends
(and still waits if it gets there before the voice).

## cue_times

Seconds into the audio at which each cue's following text starts to be
spoken, mapped the same way subtitles are (characters -> speaking time,
skipping pauses). Keyed by tag; a repeated tag keeps its first time.

## cue_times.(line 202: `_, reached = mapper.allocate([speaking])[0]`)

allocate() walks `speaking` seconds of pure speech across the clip,
skipping pauses; the span it returns ENDS where the cue falls.

## cue_times.at_boundary

The char-proportional estimate assumes one constant reading speed
for the WHOLE clip, but real speech doesn't read at a constant
rate sentence to sentence (pauses between sentences vary too) -
so a cue far into a long script can land up to ~1s off. A cue
right after a sentence's 。！？ (a {go}, or any other tag placed
at a sentence boundary - the common case, see tags_at_sentence_
start) sits right where a real pause almost always falls, so it
can be snapped to that pause's actual edge instead of trusting
the estimate - recovering the exact position, not just a closer
guess.

## _snap_to_pause_end

The end of the pause nearest `seconds` (the moment the voice starts the
next sentence), when one is close: a {go} sits between two sentences, and
the walker should set off as the next one starts, not mid-silence.
