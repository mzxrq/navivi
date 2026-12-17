# services/localization/overview_script.py

Notes moved out of `services/localization/overview_script.py`, by the name they explain (first line numbers as of the move).

## module

Overview narration with timing cues, sized to the overview video.

The overview is a route animation: the intro, then the route reaching waypoint
1, 2, 3, ... and a wrap-up. Narration that only covers the first part leaves
the rest of the video silent. This builds a complete script where every
waypoint (or nearby group of waypoints) gets a passage sized to the seconds
the route spends there, tagged with {n} cues (see subtitle.strip_cues and
spatial_renderer/overview.py) so the video and the voice land together.

The LLM (Ollama/Gemma by default) only writes the short per-place passages;
the timeline, budgets, tags and validation are plain code, so a weak or
failing model degrades to a fact-based sentence instead of breaking timing.

## DEFAULT_CHARS_PER_SECOND

Spoken Japanese speed of the project's TTS, in characters per second.
Re-measured per cue segment on a real rendered overview (22 segments, cue
to cue): ~5.26 at 1x speed - the prior 4.2 badly underestimated it, so
every way/describe line was written short of its own seconds-budget and
then read even faster than that undersized text implied, which is what
left the walk chasing the voice on tight legs. A little under the
measurement on purpose - a passage that runs short is covered by the
route/hold, one that runs long pushes the next cue late.

## describes_stops

Whether the overview describes each stop. On (tuning.DEFAULT_OVERVIEW_DESCRIBE_STOPS):
every numbered stop gets its own short description pulled from its
attractionNarration/arrivingNarration (see _facts), not just a name where
its pin appears - a stop is otherwise a silent pause between "heading to
X" and "leaving X", with nothing said about X itself at the map-overview
level (its OWN narration, played later by its leg/attraction clip, is a
separate pass over the same place). settings.overview_describe_stops
overrides per project.

## visible_waypoints

The waypoints that get a numbered pin, in route order: everything but
the start pin (index 0), stop-bys, waypoints skipped in video export
(drawn as a stop-by dot), return stops (they show an earlier stop's
number again) and the final destination pin. Their position + 1 is the
{n} an overview cue uses.

## _fit_sentences

The leading whole sentences of `text` that fit in about `limit`
characters ("" if even the first is far too long). Small models ignore a
length limit but usually write fine sentences, so cut at a sentence end
rather than throwing the whole answer away or chopping mid-sentence.

## _ARRIVAL_FALLBACK_PHRASES

Rotated instead of a single fixed phrase, so a run with several stops
whose own facts didn't pan out (_looks_ok rejected them) doesn't say
"到着しました" at every one of them - picked by waypoint number, so the
same stop always falls back to the same phrasing across reruns.

## _HERE_FALLBACK_PHRASES

Used instead of the phrases above when the WAY line right before this stop
already named it (check_transition requires that) - none of these restate
the name, so the stop doesn't open with the same place named twice in a row.

## TRANSITION_CHARS

The walker stops at each numbered waypoint while the voice describes it ({n}
to {go}, see localization/cues.py), then walks on while the voice tells the
way to the next one - direction, time, mode, what it passes - from the route
brief (localization/route_brief.py). The model only words the facts; every
piece is checked and falls back to plain text built from the facts.

## TARGET_BASE_SECONDS

The script is sized to a target: 20s plus 7s per stop, no floor or ceiling
(settings.overview_target_seconds overrides). The voice then decides the
video's length, within AUDIO_MATCH_TOLERANCE_SECONDS of it.

## INTRO_SECONDS

Shares of the target: the intro plays over the intro card; a way line is
never shorter than its minimum (the walker cannot outrun it by more than
overview_timing.MAX_WALK_SPEEDUP) nor longer than its maximum (a leg is at
most overview_max_leg_seconds on screen); the stops share what is left.

## WAY_SECONDS_PER_LEG

Passing a stop takes the walker at least this long (the renderer never walks
a leg faster, tuning.OVERVIEW_MIN_LEG_SECONDS), so a way line past several
stops is at least this long per leg.

## DESCRIBE_TARGET_SECONDS

A highlight's description: one short sentence/clause, not two or three -
every numbered stop needs a share of the target (see plan_budget),
so a long per-stop description was crowding several stops out of the
budget entirely (unable to fit their own {n} cue's trip+description
within target at all - see plan's greedy stops.add loop). Short keeps
every stop affordable; DESCRIBE_MAX_SECONDS still lets a stop with real
spare time left over say more.

## ROUTE_PIVOT_TEXT

The course-guide layout (settings.overview_style "course"): an opening over the
intro photos, the pivot line as the map appears, the route told in a few
grouped sentences, then totals and the goal.

## _ROUTE_CLAIM

A sentence claiming a time or distance: the way lines tell those (from the
route itself), so a description keeps out of it.

## _MOVING_ON

A description talks about the place the walker is standing at, not about
heading there ("さあ、次は…へ", "今回の目的地は…").

## _fill_sentences

The leading whole sentences of `text` that come closest to `limit`
characters: a description built from facts should last its time (a stop
that freezes for 9s wants ~9s of voice), not stop at the first sentence.

## _NAME_QUOTE_OPENING

A bracket-quoted term right before a copula/arrival phrase ("『X』です。",
"『X』に到着しました。", "『X』へやってきました。") - the project's own
narration text consistently uses 『』 exactly to introduce THIS waypoint's
name this way (every sample in this project does), so this matches the
naming clause without needing the quoted text to literally equal `label` -
the fact text often names the same place slightly differently than the
waypoint's own label ("友ヶ島 小展望台" the label vs "『小展望台』" in its own
narration, "阿字ヶ峰行者堂" vs "『阿字ヶ峰 役行者堂』") so a literal/substring
match against label missed most of these.

## _drop_named_opening

Drops a leading sentence that names `label` (e.g. "『X』です。",
"神功皇后ゆかりの『X』です。", "『X』に到着しました。" - the name doesn't
have to be the first word, "modifier + name + copula" is exactly as
repetitive). Used on a stop's own fact-derived fallback when the way line
right before it already named the place, so the description doesn't say
the same name a second time right away. Only drops when a later sentence
is left to say instead - a single-sentence fact stays as-is rather than
leaving nothing.

## check_transition

Whether a model's way-telling line only says what the journey's facts
say: the destination is named, a direction (if any) is the real one, every
number is one of its times or distances, and a boat trip is mentioned.

## _GREETING

A model's way0 (the transition right after the opening greeting) routinely
re-greets/re-welcomes despite _transition_prompt's first=True instruction
not to - this catches it so `ask()` falls back to the safe template text
instead of shipping a script with the welcome line said twice in a row.

## _ARRIVED_PHRASE

_transition_prompt / _describe_prompt both ask the model not to write this,
but small local models routinely ignore a single negative instruction (see
_GREETING above) - checked here too so a slip falls back to
_arrival_fallback's rotation instead of shipping the phrase anyway.

## _transition_prompt.via_facts

Each via_batches name's own short fact (route_brief._short_fact, from
its attractionNarration), when it has one - given to the model too,
not just the template fallback (_transition_prompt's caller), so a
model-written line can also say what one of these actually IS instead
of just listing names it has no context for.

## _transition_prompt.(line 348: `+ ("挨拶・歓迎の言葉（「こんにちは」「ようこそ」など）は直前のナレーションで済んでいるので、"`)

This is the FIRST transition, right after the opening greeting
(■ 直前のナレーション above IS that greeting) — without this the
model routinely re-greets/re-welcomes here too, duplicating the
intro word-for-word right at the top of the script.

## _describe_prompt.already_named

The way line right before this (■ 直前のナレーション) is required to
already name the destination (check_transition) - if it did, telling
the model to ALSO name it here just produces "...XXXへ。XXXです。" back
to back, so the naming instruction only fires when it's actually needed.

## overview_target_seconds

How long the overview should be: settings.overview_target_seconds, else
TARGET_BASE_SECONDS + TARGET_SECONDS_PER_STOP per numbered stop.

## closing_seconds

The shortest the overview's ending can be (overview_timing.fit_ending
shrinks it to fit the voice, down to this): the closing line lasts at
least this long, so the video can end with it.

## _way_seconds

A way line's natural length: longer for a longer trip, plus every
second the map is frozen on the way (stop-by batches) - the voice keeps
telling the way through them.

## _chars_per_second.speed

DEFAULT_CHARS_PER_SECOND was measured at the TTS's natural pace; the
voice speaks faster by its speed setting (tuning.TTS_SPEED, or the
project's settings.tts.speed).

## _course_budget

plan_budget for the course style: the route sentences are what they are, the opening takes the rest.
The map never freezes mid-route (the stop-bys come last), so no holds.

## _spend_spare_time

Hands the time left over within the target to the descriptions (not a batch host's - its freeze
is fixed), then to the way lines. `describe` is lengthened in place; returns the ways and the time still spare.

## _spend_spare_time.(line 525: `if flexible:`)

Still short of the target (few stops, little to say): the
descriptions (else the way lines) take it.

## plan_budget

Which numbered stops the walker stops at, and seconds (then characters,
at the TTS speed) for every piece, so the voice lasts the overview's target.

Every numbered stop stops and is described (`overviewHighlight: false`
opts a place out); a stop hosting a stop-by batch is described for
exactly the freeze its batch needs (the map freezes there anyway), every
other stop gets DESCRIBE_TARGET_SECONDS. Time left over (or short) within
`target` lengthens (or, if still short of `target`, further lengthens)
the descriptions, then the way lines - `target` no longer decides which
stops are described, only how their shared time is spent.
{"target", "cps", "intro", "closing", "stops", "trips", "ways",
"describe": {n: s}, "estimated"}.

## plan_budget.stops

Every numbered stop gets described (an explicit overviewHighlight:false
still opts a place out) - previously only as many as fit within `target`
were picked, ranked by _highlight_score, and the rest were only ever
named in passing on the way; a route with more stops than the target
could fit simply never described most of them at all. `target`
still drives how spare time is spent below (longer descriptions/ways),
it just no longer decides WHICH stops are described.

## course_stops

The stops the walker pauses at in the course layout: the end of each
route sentence. Walks run together up to GROUP_MAX_STOPS stops; a crossing,
a ride, the last leg and every stop in `keep` (stop-by hosts, forced
highlights) end a sentence.

## PACE_TOLERANCE

A route sentence keeps the reference wording while every name falls within
this share of the sentence of where its distance puts it.

## _pace_error

How far (share of the sentence up to the destination's name) the worst
name is from its share of the trip's distance. The trace reaches a place as
its name is said, so an even error means an even pace.

## _paced

The walking route sentence, its places named in proportion to their
distance along the trip, with {n} right before every numbered place's name
(the course trace reaches each place as its name is spoken). The reference
wording is kept when it already paces well; otherwise each leg gets as much
of its own facts (heading, minutes) before its place as the distance needs.

## _tag_places

`text` with {n} before each numbered place's name, found in route order
from `start` (past a lead that names where the trip sets off).

## stopby_text

The unconnected stop-bys (black pins) as optional extras, with their own
cautions: "黒色で示した地点は、ルート沿いにある追加の見どころです。A、そしてBです。…".

## closed_text

The places that can't be visited any more (red × pins), each with the reason from its own narration:
"赤色で示した地点は、現在訪れることができません。Aは、…"; told after the stop-bys at {closed}.

## course_summary

The stats card's numbers from the same pieces totals_text speaks (a
crossing hidden in a walking leg counts as the boat), so card and voice agree.

## build_course_script

The course-guide layout:
<opening>{start}これが全体のルートです。<route sentences>{end}<totals>{distance}<goal>.
The opening plays over the intro photos (the intro lasts until {start}); each
route sentence ends at a stop ({go}); every numbered place in it, passed or
stopped at, has its {n} right before its name (see _paced). The
opening is the project's own settings.overview_intro, else the model's (checked),
else a template; everything after it is built from the route facts.

## _opener

The short lead word a line starts with ("さあ", "次は", "続いて"), or ""
when it starts straight away (a place name is not a lead word): two lines
in a row with the same lead sound like a template, so the second is not taken.

## leg_facts_line

The Route map overview's line at a stop, said while its leg card shows: the distance (the way line
before it already told the time).

## _via_batch_lines

`told` with a line for every stop-by batch the map freezes on along the way.

The map freezes on the way to show stop-by cards: tell what they are
while they are up, so the voice does not run ahead of the walker.

## _via_batch_lines.phrases

Every stop-by in the group named, never truncated to the
first 3: a waypoint dropped here was never named ANYWHERE in
the script (it has no {n} cue of its own - this mention is
its only chance). Same reasoning as route_brief.transition_
texts's via/passes uncapping.

Each one gets ITS OWN short fact folded in as "{fact}の{name}"
when it wrote one (route_brief._short_fact is built exactly for
this - see its own docstring), not just the first with the rest
reduced to bare names - a bare list is easy to tune out, and a
stop-by that wrote real content deserves the same "here's what
this actually is" treatment as any other, not just whichever
happened to come first in the batch.

## _via_batch_lines.(line 1037: `head, dot, rest_told = told.partition("。")`)

Always inserted, even past the way segment's own character
budget (unlike before) - a name silently dropped for staying
under budget defeats guaranteeing every waypoint gets named;
plan_budget's overall target absorbs the odd longer line via
its own spare-time redistribution (see plan_budget's "spare"
handling) rather than this dropping content outright.

## _way_acceptable.(line 1052: `and not (first and _GREETING.search(text))`)

The intro (■ 直前のナレーション) already greeted the
listener — reject a way0 that greets again, rather than
ship a script that opens with the same "welcome" line
twice in a row (see _transition_prompt's first=True note).

## _way_acceptable.(line 1062: `and all(`)

The model was GIVEN these stop-by names+facts (■ 途中に見
える場所, above) but is free-form otherwise, and routinely
drops some or all of them — require EVERY one to guarantee
the coverage promise ("every waypoint gets named") holds
regardless of whether the model's own text or the `told`
fallback (which the via_batches loop above always names
every one of them into) ends up used. Also every "via"
(a numbered waypoint skipped over, not its own stop) —
same guarantee, same reasoning.

## _TourWriter

Writes the walk/map overview script one piece at a time, keeping the per-piece report.

Without `generate` (or when its text fails the checks) every piece is built from the facts.

## _TourWriter.stop_piece.names

A stop that hosts stop-by cards freezes the map: say what is
around it (never the stop's own description or name again).

## _TourWriter.stop_piece.already_named

The way line just before this (`previous`) is required to already
name `label` (check_transition) - when it did, the description
shouldn't open by naming it again (see _describe_prompt / _drop_
named_opening docstrings for the "...XXXへ。XXXです。" pattern this avoids).

## _TourWriter.closing

The closing line that plays over the ending.

It lasts at least as long as the ending can shrink to: the shortest of these that does (else the longest).

## build_tour_script

(script with {start} / {n} / {go} / {end} tags, per-piece report).

The intro plays over the waiting map; {start} sets the walker off while the
way to the first stop is told; at each stop {n} the walker stops while it is
described, and {go} sends it on while the way to the next is told; {end}
comes after the way back, and the closing line plays over the ending. Every
piece is sized by `plan_budget` so the voice lasts the overview's target
length. Without `generate` (or when its text fails the checks) every piece
is built from the facts.
