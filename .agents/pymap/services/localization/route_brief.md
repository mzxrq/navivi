# services/localization/route_brief.py

Notes moved out of `services/localization/route_brief.py`, by the name they explain (first line numbers as of the move).

## module

The route as facts a narrator can tell: how each leg is travelled.

An overview narration that guides like a tour ("from the station, walk
north-west through the old town for about 12 minutes to 常行寺") needs facts
the map already has: each leg's mode, length, time, direction, how winding it
is, and the stop-bys it passes. This works them out in plain code from
job_config.json and .routecache.json - no model, no network - so a writer (an
LLM, or `transition_text` below) only has to put them into words, and every
number it may say can be checked against the brief.

## CROSSING_HOP_KM

A walking leg's line can hide a boat: the router follows ferry lines as part
of a walk, and those come as a long run of sparse points (land paths are
points 10-50 m apart). A run of at least CROSSING_MIN_HOPS hops, each at
least CROSSING_HOP_KM, adding up to CROSSING_MIN_KM, is told as a crossing.

## _STOPBY_FACT_CHARS

How long a stop-by's own short fact snippet (below) may run, folded into
the via_batches line alongside its bare name — kept short since several of
these can share one clause (see overview_script.py's via_batches insertion).

## _ARRIVAL_ANNOUNCEMENT

A leading "have arrived at X" announcement sentence - attractionNarration
routinely opens with one before its real descriptive content (_short_fact
below skips it rather than grabbing it as the "fact").

## _is_bare_naming

A sentence that does little more than name the place itself
("こちらは『称念寺』", "『第四砲台跡』です") - not caught by
_ARRIVAL_ANNOUNCEMENT (no 到着/たどり着), but just as empty a "fact":
folded as "{fact}の{name}" in overview_script.py's via_batches line, it
reads as "the X of 'this is X'" - the same place named twice in a row.
Skipped in _short_fact the same way, so it picks the next sentence with
real content instead.

## _balance_brackets

Drops a trailing unmatched opening 『 - a hard character-cut (below)
can land inside a bracketed name, leaving it dangling with no close.

## _fit_fact_clause.within_budget

Too long for the shared clause (this is folded alongside other
names in via_batches's one sentence - see overview_script.py). Cut
at the last comma within budget rather than a hard character cut +
"…": a comma is already a natural clause break in Japanese, so
"天正年間に再建された歴史ある寺院で" reads as a complete noun-phrase
modifier on its own, spoken cleanly - a trailing ellipsis
mid-clause (TTS doesn't pronounce it cleanly, and "…の{name}" sounds
like the sentence just stops and restarts) doesn't. Either way,
_balance_brackets guards against the cut landing inside a
『bracketed name』.

## _short_fact

One short clause of what's known about an UNCONNECTED stop-by, from
whatever the user already wrote in its attractionNarration - the field
meant for the place's OWN descriptive content, same as
audio_step._resolve_attraction_narration_script's own rule: "deliberately
never arrivingNarration", since that field is a leg-arrival announcement
("have arrived at X"), not a description of X, and reads as broken
nonsense spliced into a noun-phrase modifier here ("...に到着しましたの
常行寺や..."). "" when nothing written, so the caller falls back to a
bare name-only mention, same as before this existed.

## _short_fact.sentences

attractionNarration itself often opens with its own "arrived at X"
announcement sentence, or a bare "this is X" naming sentence, before
the real descriptive content (e.g. "『常行寺』に到着しました。天正年間に
再建された歴史ある寺院で…") - skip that leading sentence rather than
grabbing it as the "fact", which read as broken nonsense spliced into a
noun-phrase modifier ("…に到着しましたの常行寺や…") or a duplicated name
("…こちらは『称念寺』の称念寺や…").

## _short_fact.(line 135: `return candidate if re.search(r"[でなの]$", candidate`)

Only usable as the "{fact}の{name}" noun-phrase modifier (see
overview_script.py's via_batches insertion) when it actually ends in a
connector that attaches that way - で/な (the "〜でのX"/"〜なX" pattern,
e.g. "歴史ある寺院での常行寺") or a bare の. A full predicate clause
("小さなお寺ですが") or a plain verb ("…として知られる") doesn't, and
gluing "の" onto one of those reads as broken Japanese
("ですがの常行寺", "知られるの加太春日神社"). Safer to fall back to the
bare name for this one than ship broken grammar.

## is_inaccessible

A place on the course that can't be visited any more (the editor's "Closed" type): never walked to, told
after the stop-bys with its own narration as the reason ({closed}).

## on_route

A waypoint the walker actually goes to (an unconnected stop-by is only
seen from the route).

## split_crossings

The leg as [{"mode", "km"}] pieces: one piece, unless a walking leg
hides a boat crossing (see CROSSING_*), which splits it walk/ferry/walk.

## _terrain_ascent_m

Metres climbed on a leg whose elevation the app read from the map's terrain tiles when it saved (legAscentM), which
is how a routed leg gets one. Trusted only while the leg is the one it was measured on: legAscentKey is the leg's
route cache key, and the leg's key in .routecache.json must still be that one (a moved stop or a new mode changes it).

## _leg_ascent_m

Metres climbed on the leg: from the elevation recorded with its drawn line (Waypoint.customRouteEle, parallel to
[from, *customRoute, to]), else from the terrain lookup saved with the project (_terrain_ascent_m); None when neither
fits. Recorded elevation is smoothed first, so GPS jitter does not add up to a climb.

## stopby_holds

({id(waypoint): seconds}, start seconds): how long the overview freezes
at a waypoint that hosts a batch of stop-by cards, the same way the
renderer groups them (SpatialRenderer._attach_stopby_groups): each real
waypoint hosts the stop-bys after it, unless the first of them is
connected, which then hosts the rest. A host freezes for the post-arrival
hold + its own card + STOPBY_BATCH_SECONDS per stop-by
(overview.py's _hold_frames); the start pin only plays the batch.

## stopby_holds.held

Only STOPBY_BATCH_MAX_HELD of them get a held card in the actual
render (overview.py's _hold_frames / overview_animation.py's
_play_stopby_batch) — mirror that cap here so the script's own
time budget matches what the video actually holds for.

## _leg_pieces.raw_pieces

Only a routed line can hide a crossing: a hand-drawn one ("draw")
is as sparse as the user clicked it, and "direct" is a straight line.

## _brief_leg.(line 368: `"hold_at_to": round(holds.get(id(b), 0.0), 2),`)

seconds the overview freezes on arriving at `to` (a stop-by batch)
and the stop-bys whose cards it shows then

## build_brief

{"start": label, "legs": [...], "total_km", "total_minutes"}. Each leg:
{"from", "to", "to_number" (the overview's {n} for the stop it reaches, or
None), "mode", "km", "minutes", "pieces": [{"mode", "km", "minutes"}] (more
than one when a walk includes a boat crossing), "heading", "winding",
"passes": [labels], "is_return"}.

## _trip.(line 490: `"via_batches": [`)

(host, [stop-bys], [each one's own short fact, "" when none
written]) for every batch shown on the way

## journeys

The legs grouped into the trips between the overview stops the walker
stops at (`stops`: their numbers; default every numbered stop): from the
start (or a stop) to the next, and from the last to the end. Places passed
on the way are `via`; `via_hold` is how long the map freezes on the way
(stop-by batches there, and at the start for the first trip), `hold_at_to`
the freeze on arriving. Same shape as a leg, so `transition_text` tells
either.

## _WALK_WORDINGS

(lead, how the walk ends) for a walking leg, rotated per leg so five legs
in a row don't all say "次は…へ。…歩くと、…です。"

## transition_texts

Ways to tell one leg from its facts only, longest first: the fallback
when no model is used or its text fails the checks. The long form names
what is passed on the way; the shortest only where it goes. `variant`
picks the walking wording; leg["longest"] adds a "longest stretch" lead.

## transition_texts.passes

Every via/passes name, never truncated: this used to cap at the first
2 (via[:2]/passes[:2]), silently dropping any further waypoint from
ever being named ANYWHERE in the script if this leg's own "through"
variant (below) also didn't fit the character budget and lost out to
this fallback. A waypoint not chosen as its own numbered stop by
plan_budget still deserves to be named once, here.

## transition_texts.through

Past several stops: name them all, so the line lasts while the walker
goes by each one (a bare "南西へ33分ほど" is over before the second).

## transition_texts.(line 587: `lead, walk = _WALK_WORDINGS[variant % len(_WALK_WO`)

A winding leg's road phrase can push the longest candidate just over
its budget, dropping straight to the much shorter "heading+time+へ"
one below and leaving most of that budget unused - this middle tier
(same sentence, no road phrase) catches that case.

## transition_text

The longest of `transition_texts` that fits in about `limit` characters
(the shortest when none does) - but never one that drops a via/passes
name the longer candidates named: some of transition_texts's own
shorter fallbacks (e.g. the walk/boat/walk branch's "船で13分渡り、Xへ"
variant) exist for legs with NO via/passes at all, yet still get
offered as a fallback even when one exists, silently dropping the only
place this leg's own via/passes waypoint would ever be named. Filters
to only the candidates that still name everyone first; only falls back
to the unfiltered list if somehow none do (shouldn't happen -
transition_texts's own longest candidate always includes them).

## transition_text.(line 624: `return f"{'、'.join(required)}を経て、{leg['to']}へ。"`)

None of the full-detail named candidates fit even loosely (they
carry mode/time/distance breakdowns on top of every name) -
rather than either falling through to texts[-1] (which drops
every name, defeating the guarantee above) or keeping a
far-over-budget sentence, name everyone in the fewest words:
just the names and the destination.
