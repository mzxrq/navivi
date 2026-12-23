# services/vdoprocessing/videopipeline/narration_step.py

Notes moved out of `services/vdoprocessing/videopipeline/narration_step.py`, by the name they explain (first line numbers as of the move).

## module

Narration timing cues, and the walk length they decide.

Audio is the priority: how long a leg's narration is, and where its cues fall,
decide how long the walk is, so the walker speeds up or slows down to match
the voice (render_step -> pydeckrecorder.pedestrian).

A script with no cue tags gets the project's usual placement (`cued_script`).
The tagged text is stored next to job_config.json, which is never edited, and
after TTS the second each cue is spoken is recorded from the real audio
(`record_cue_times`). `leg_walk_plan` turns those into the walk's length.

## TAIL_SECONDS

How much of the narration is left to speak after the walker arrives. 0: the
voice ends as the walker reaches the destination, and all that follows is the
quick arrival photo transition. Used when the script has no {end} cue.

## MAX_EARLY_ARRIVAL_SECONDS

The walker may reach the destination up to this many seconds before the voice
ends (it waits there), no more: a walk that would arrive earlier is slowed
down so the wait never exceeds it. settings.max_early_arrival_seconds.

## CueStore

<project>/.navivi/narration_cues.json: per waypoint, the cued script (made from
a given base script) and the cue times measured from its audio.

## CueStore.cued_text

The stored cued script for `key` if it was made from this exact base - and, when `skip` is given,
with those cue kinds switched off.

## cued_script

The waypoint's narration with timing cues. The user's own tags win; a
script with none gets: {start} once the arriving line has set the scene
(the walk begins) and {end} where the attraction text begins - the stop
is reached by then, because that text opens by naming the place ("こちら
が加太の石標です"). {end} used to sit after the attraction text's first
sentence, so the name was spoken while the walker was still moving.

## add_default_cues

Stores a cued version of every waypoint narration that has none yet.
Tags never change what is spoken, so audio already made stays valid.
Returns how many were added. On by default (tuning.DEFAULT_AUTO_NARRATION_CUES);
settings.auto_narration_cues=false turns it off.

## _overview_source_ids

The waypoint ids the overview script was made from. A middle waypoint
that isn't a numbered stop is marked "-", a stop-by that is one "+", so
toggling either renumbers the script's {n} cues instead of reusing stale ones.
The overview type is part of it (each type has its own script), and for
"course" so is the course introduction (settings.overview_intro), which opens it.

## _store_overview_narration

Sets the auto overview script in job_config.json, read again just before: the model can take a minute,
and writing back the copy read before it overwrote whatever the app saved meanwhile.

## ensure_overview_narration

Auto-generates job_config.json's top-level "overview_narration" from
the route itself (services/localization/overview_script.build_tour_script
-- route facts, distances/times, each stop's own narration, fed to the
LLM, with {start}/{n}/{go}/{end} cues already placed in the output --
the exact same logic services/cli/script_commands.test_overview_script's
CLI mode uses) whenever it's missing or stale for the project's current
waypoints. The map editor's overview panel can also write the field (the
user's own text with overview_narration_is_auto false, or a draft taken
from the overview-script mode with it true), so this always runs ahead of
add_overview_cues below (which tags a HUMAN-written overview_narration
that has none yet; here the generated text already carries its own
cues, so add_overview_cues's own `store.cued_text(...)` check then
correctly finds nothing further to do).

Skipped (returns False, no LLM call) whenever overview_narration is
already non-empty AND either (a) it predates this feature --
project["overview_narration_is_auto"] isn't set, meaning it was
hand-written/legacy, which this never overwrites -- or (b) it WAS
auto-generated and still matches the project's current set of
waypoint ids (project["overview_narration_source_ids"]), i.e. the
route hasn't changed since. Only an auto-generated script that's gone
stale (ids differ) or a truly blank field ever triggers a fresh
generation -- a human-written script is never silently replaced.

## ensure_overview_narration.saved_path

The generated script is kept beside the config and restored while the
waypoints are the same. That covers a blank field (older saves blanked
it) and an auto script the editor still holds from before a render
wrote a newer one: the app saves what it loaded, which then looks stale.

## add_overview_cues

Stores the overview narration with {n} / {go} tags placed (see
localization/overview_cues.py), so the walker stops at each waypoint while
the voice describes it. Words are never changed, so audio already made
stays valid; the user's own tags win. On by default (tuning.DEFAULT_AUTO_OVERVIEW_CUES);
settings.auto_overview_cues=false turns every kind off, settings.auto_cue_<kind>=false one of OVERVIEW_CUE_KINDS.
Returns whether a new tagged version was stored.

Always calls ensure_overview_narration first (see its docstring) so a
project with no hand-written overview_narration gets one auto-generated
-- with its own cues already placed -- before this function's own
(human-script-only) auto-tagging logic runs.

## record_cue_times

Stores, per waypoint, the second of its narration audio at which each
cue tag is spoken.

## pace_spans

[(piece, kind, start, end)] from one narration's {slow}/{fast}/{stop} … {/…} cue times (slow1/slowend1, …),
in voice seconds, ordered; a span that runs into the next one ends where it starts.

## at_spans

[(piece, voice seconds, turn number N)] from a narration's {at N} cues (at1:N, at2:N, ...): the walker
must be at the leg's Nth turn (leg_script.leg_turns, 1-indexed) when the voice reaches each one. {at N%}
keeps N as the string "N%": N% of the piece's distance.

## leg_walk_plan

(walk seconds, {start} cue seconds or None, wait seconds) for the leg
that ends at waypoint `pos`, from its narration's real length and cues;
None when there is no narration to follow.

The script says WHEN the walker has to be there: its {end} cue (or, if it
has none, {arrive}) marks the moment the destination is reached - "at this
moment it should already have arrived". With no such cue the deadline is
the end of the voice. The walker never arrives after the deadline; it may
arrive early, by at most `max_wait_seconds` (a faster natural pace is
slowed down to that, a slower one sped up to the deadline). After arriving
it waits (`wait`) until the voice is done, and only then does the
fullscreen photo transition start.

{start}: the voice starts with the walk, so times are counted from it
(`ignore_start` for a piece that does not begin with the leg's opening).
The voice is delayed by the clip's opening (see pydeckrecorder.pedestrian).
`use_cues` False: cues are ignored, only the audio's length counts.

## needed_overview_script
One rule for the render and the editor's background work (`voice:script`): a script the user wrote is never replaced.
