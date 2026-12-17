# services/localization/overview_cues.py

Notes moved out of `services/localization/overview_cues.py`, by the name they explain (first line numbers as of the move).

## module

Cue tags for an overview narration the user wrote themselves.

A hand-written overview script has no {n} / {go} tags, so the walk cannot stop
at a waypoint while the voice describes it. This places them with plain rules,
never changing a word of the script:

    {n}   before the first sentence that names visible waypoint n (in route
          order: a name mentioned before the previous stop's is a passing
          mention, not the stop's description)
    {go}  before the first later sentence of that stop's passage that sets
          off for somewhere else ("次は…", "ここから…"): the stop is described
          until there, then the walker heads on
    {start} before "これが全体のルートです。" (the map appears and the route is
          traced; the opening before it plays over the intro, and its names are
          not stops)
    {extras} before "黒色で示した地点は…" (the stop-bys appear; not stops either)
    {closed} before "赤色で示した地点は…" (the closed places appear, after the stop-bys)

Tags the user wrote win: a script with any {n} keeps its own, and one with any
{go} keeps its own. After a {start} of their own, nothing is placed or searched in
the opening before it.

## add_scene_cues

`script` with a {scene} before each sentence of the opening (the part before {start}) that
starts the text-led intro's next scene, so the opening is split in `shares` (each scene's part of
the intro) by spoken length. Unchanged when the opening already has a {scene}, has no {start},
or has too few sentences to give every scene one.

## _named_starts.mentions

The full name first: a short form (加太 for 加太駅) is often also
the town's name, so it only counts when the full one never appears.

## _named_starts.hit

"次は常行寺へ向かいます" only announces the place: its description
is the next sentence naming it (the announcement if none does).

## auto_tag_overview

`script` with {n} / {go} tags placed; `labels[i]` is visible waypoint
i + 1's name. `skip` names the kinds not to add ("n", "go", "start",
"extras", "closed"). Returns the script unchanged when nothing could be placed.

## _place_tags.pivot

"これが全体のルートです。": the map appears there, so the opening before it plays
over the intro, and the route is traced from there ({start}).
"黒色で示した地点は…": the stop-bys appear ({extras}); their names are not stops.

## _tag_route_names

The course layout's route sentences (sentences[first:limit]) with {n}
right before each stop's name, found in route order (the trace reaches a
place as its name is said), and {go} after each sentence that names one.

## cue_name_mismatches

[(n, what the script says after {n}, stop n's name)] for each {n} not followed by stop n's name
(`labels[n - 1]`, see visible_waypoints): a script written before stops were added, removed or
connected puts every later cue on the wrong place.
