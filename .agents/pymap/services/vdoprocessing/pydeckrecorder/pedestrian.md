# services/vdoprocessing/pydeckrecorder/pedestrian.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/pedestrian.py`, by the name they explain (first line numbers as of the move).

## module

GeoJsonLayer-driven walking leg rendering: the RESIDENTIAL/leg clip (chase
camera, turn-by-turn HUD banner + distance/time card, stop-by photo moments).

A self-contained, plain-argument function — no RouteAnimator/job_config
coupling. Its pieces live beside it: pin_icons.py (pins and labels),
leg_camera.py (framing/projection), leg_hud.py (HUD), stopby_pause.py (a
stop-by's photo moment). See
recorder.py/renderer.py for the sibling DRIVING-mode (vehicle scenegraph)
pipeline this deliberately does not touch.

## _segment_plan

[(last raw point index, seconds)] for a leg cut at a stop-by, from each landmark's own `walk_seconds` (the
last piece gets what is left of `total_seconds`). None when the leg has no cut, a landmark has no time, or the
stop-bys don't come in route order - the leg then walks at one speed.

Every landmark that `walk_seconds` was planned for counts, connected or not: a stop-by near the route cuts the
leg too (the pip beat), and leaving it out made the whole leg one speed, so the cut fell wherever the walker
happened to be and each piece's narration no longer matched its walk (leg_pieces then padded the gap with a
frozen frame - 7 s on one leg of tomogashimashuhen).

## _piece_of

`entry`'s true narration piece: its own tag (4th element) if tagged, else its position -
true only for an untouched seed plan, where position already equals piece.

## _wait_view_plan

Splits `plan` ([(last raw index, seconds)], one segment per narration piece) so the walker reaches each
{view wait} street view when the voice gets to its {view}, stands still until {/view}, then walks on: the
walk loses that hold, so the piece keeps its length. A cue that comes before the walker could get there
(e.g. at the start of the script) walks there at the piece's own pace and waits from then on.
Returns (plan, [(walk seconds at the spot, card, hold seconds)], held seconds). A wait that doesn't fit its
piece (spot out of order, or too late) stays a plain {view}. Cue times are voice seconds; the first piece's
walk only starts at its {start} cue (`start_cue_seconds`), so they are counted from there.

## _paced_plan

{slow} / {fast} / {stop} … {/…} spans ([(piece, kind, start, end)] in voice seconds) applied to `plan`
([(last raw index, seconds)], one entry per narration piece): inside each piece the walker covers distance at
`slow` / `fast` times its other pace and stands still in a {stop}; every piece still ends where and when it
did, so arrivals stay on their cues. Returns (plan, [(walk seconds, "stop", hold seconds)], held seconds).
Cue times count from the piece's voice; the first piece's from its {start} cue (`start_cue_seconds`).

## _at_points_plan

{at N} cues ([(piece, voice seconds, turn number N)], see narration_step.at_spans) applied to `plan`
([(last raw index, seconds)], one entry per narration piece): splits the piece so the walker is at the leg's
Nth turn (services.localization.leg_script.leg_turns, 1-indexed) exactly when the voice reaches that cue,
rushing ahead of the piece's own pace if it must - every piece still ends where and when it did. A cue whose
turn index is out of range, or whose target point/time doesn't fall strictly between the piece's own start
and end (or an earlier {at} cue already placed in it), is skipped (logged) rather than rushed anyway. Cue
times are voice seconds; the first piece's walk only starts at its {start} cue (`start_cue_seconds`).
{at N%} (N the string "N%"): the point N% of the piece's distance along, from its start to its stop.

## _at_points_plan.origin

Cue times count from the piece's voice, but an earlier {slow}/{fast}/{stop} split the piece into several entries
and a {stop} hold is voice time outside `plan`: take both off, or the cue lands late / "doesn't fit".

## _insert_stands

{stop}: the walker's frame at each stand repeated for its hold, so everything timed per frame ({view} photos
on the voice, cards, HUD) carries on while it stands. `stands`: [(walk seconds to the spot, "stop", hold seconds)].

## _leg_layers.base_layers

This leg's own grey guide line -- from this leg's start waypoint to
its destination only. Neighboring legs' routes are deliberately never
drawn here (they used to be, as static blue/green "context" lines,
but on an out-and-back route they frequently retrace the same street
as this leg and just painted over/confused this leg's own guide line
with an irrelevant one) -- each leg's clip shows only its own path.

## _leg_layers.line_width_scale

Exactly the walked trail's own thickness (see _record_leg's
'walker-trail' layer) -- the guide line is the SAME road, just
not yet travelled, so a thinner stroke made the trail look like
it was widening as it advanced rather than filling the line in.

## _leg_layers.(line 305: `base_layers.insert(0, pdk.Layer(`)

The leg walked just before: the walk carries on from it, and it fades away while the camera moves into
this leg (_prior_trail_opacity).

## _leg_layers.label_space

One space for every pill on this leg, so a name lands on neither another name nor a marker. The markers go
in first (the pins below are added to the deck later, but the pills are placed against all of them).

## _leg_layers.(line 324: `hw, hh = output_size[0] / 2, output_size[1] / 2`)

The HUD's own corners, in the same centre-relative px: the top pill row, the compass under it and the
summary card. A name placed there was hidden behind (or peeked out between) the HUD pills.

## _leg_layers.big

Slabs just outside the frame: a spot that leaves it counts as taken, so a pill beside an edge stop moves
to another side (it still wins if every spot is out, rather than vanishing).

## _leg_layers.(line 341: `start_lat, start_lon = df_raw.iloc[0]["lat"], df_r`)

The start pin is static (this leg's starting point never moves) so it
goes straight into base_layers and is visible for the whole clip, same
as the destination pin below.

## _leg_layers.start_label

The departure's own place name, in the same pill every other label
uses. route_chain is this leg's places in travel order, so its FIRST
entry is the waypoint this pin marks (the chain is omitted on a leg
that has no names at all, in which case the pin just goes unlabelled).

## _leg_layers.(line 385: `dest_lat, dest_lon = df_raw.iloc[-1]["lat"], df_ra`)

Destination pin + name pill, shown for the whole leg (stop-by-cut
pieces included) so the viewer sees where the route is headed.

## _leg_framing.fit_end

The whole-leg "locked" camera: fits the leg's entire path in frame
(not a close street-level follow) and, once the intro's zoom-in
finishes, stays fixed there for the rest of the leg's walking
animation -- see _record_leg's main loop, which no longer re-centers
on the walker every frame the way the old chase-cam did. Capped at
follow_zoom so a very short/tight leg's fit-zoom can't exceed the
level the rest of this module treats as "close" street level.
The whole-leg "locked" camera: fits the leg's entire path in frame.
SPECIAL CASE: if the leg is interrupted by a connected stop-by photo pause,
compute the bounding box only up to that first stop-by so the camera
tightly frames the segment actually being walked in this clip, instead
of zooming out to fit the entire multi-segment route at once.

## _leg_framing.fit_end

Use only a minimal +2 buffer. The previous +10 included points
much further down the route, which skewed the bounding box center
and pushed the visible portion off-center.

## _leg_framing.whole

When the whole leg fits within LEG_TIGHTEN_ZOOM_LEVELS of the first stop-by stretch's zoom, the whole leg is framed.
Framing only the stretch left the route's far end off to one side, and `_fit_clear_of_cards` then slid it just inside
the edge, so the route sat right of the middle (犬鳴山総門, 2026-12-24).

## _leg_framing.(line 475: `locked_lon, locked_lat, locked_zoom = _view_keepin`)

A frame of the walk up to a stop-by, or one keeping the last leg's zoom, can press the destination's pin
against the edge.

## render_residential_leg_pydeck

Renders one leg as a straight-down, locked-camera video with a live
turn-by-turn HUD (destination banner + time/distance card) -- the
GeoJsonLayer-route analogue of pydeckrecorder.recorder's driving-mode
leg rendering, but with no vehicle scenegraph, and with actual
on-screen HUD chrome recorder.py/renderer.py's driving path doesn't
have. Unlike a chase camera, the view never re-centers on the walker:
after the intro's zoom-in (see `topdown_transition_seconds` below) it
stays fixed on a framing that fits the leg's whole path, and only the
walker dot/trail/destination pin move within that fixed frame.

`leg_latlon`: [(lat, lon), ...] this leg's raw route points -- drawn
two-tone: `walker_color` (default blue) behind the walker, growing as
the leg progresses, and `upcoming_color` (default grey, a neutral
"guide line" for the not-yet-walked path ahead) for the remainder.

`landmarks`: optional [{"lat", "lon", ("label"), ("connect_to_route"),
("popup_image"), ("freeze_seconds")}, ...] -- unnumbered brown markers
for points the route passes near without stopping (e.g. a leg's
merged-in stop-by waypoints), drawn statically. One with
`connect_to_route` True AND a `popup_image` gets MORE than just the
static dot, though -- mirroring the overview's own rule that a
connectToRoute stop-by acts like a real waypoint rather than a silent
pass-through pin: the moment the walker reaches it, the walk pauses,
its own photo fades in fullscreen, holds for its (floored/capped)
`freeze_seconds`, then shrinks back down and fades out right onto that
marker's own on-screen position before the walk continues. One with a
`popup_image` but `connect_to_route` False/absent (the route only
passes NEAR it) gets a lighter touch instead: a small pip card pops in
beside its marker as the walker nears it, holds, and fades back out --
no fullscreen growth, no leg cut, since the walk never actually visits
it (see `_play_stopby_photo_pause`'s `pip_only` path).

`arrival_hold_seconds`: after the chase camera finishes traveling the
leg, holds the final (arrived) frame on screen for this many extra
seconds before the clip ends -- a plain freeze-frame so a viewer
actually has time to register the destination and its marker rather
than the clip cutting away the instant the walker arrives.

`route_chain`: optional ["友ヶ島", "深山ノ鼻", "加太", ...] -- this leg's
own place names in travel order (start through destination, minus its
stop-bys). `stopby_chain`: those stop-bys as [name, index of the route_chain place they come before, lat, lon], drawn
inline in the same banner (A → stop-by → B), lighter than the numbered places.
Shown as a static breadcrumb pill in the
top-left corner (e.g. "友ヶ島 → 深山ノ鼻 → 加太"), separate from the
top-right destination banner, so a viewer can place this leg within
the wider trip at a glance. Omit to leave the corner empty.

`topdown_transition_seconds`/`topdown_zoom_delta`: each leg opens on a
big establishing shot -- north-up bearing, zoomed out `topdown_zoom_delta`
levels below the leg's own locked/fit-to-path zoom, centered exactly on
the walker's starting marker -- then eases zoom/position in a bit, over
`topdown_transition_seconds`, into that locked framing as the walker
starts moving; the camera then stays there, unmoving, for the rest of
the leg. It closes (after `arrival_hold_seconds`) with the reverse:
the locked view eases back out to the same big establishing framing,
centered on the destination marker. Since each leg is its own clip,
cutting one leg's outro straight into the next leg's intro reads as the
camera changing focus to a new stretch of road -- matching the
reference video's tile-to-tile refocus beat between legs. Set
`topdown_transition_seconds` to 0 to disable and render the leg at a
constant locked view from the first frame, as before.

`dest_popup_image`: this leg's destination waypoint's own popup photo
(route2vdo.py passes it from render_step.py's `res_data["popups"][-1]`).
When set, the clip OPENS on this photo full-bleed (covering the whole
frame), then shrinks down to the normal small popup-card size and
freezes there for `dest_popup_freeze_seconds` (floored/capped the same
way every other popup's freeze_seconds is -- see tuning.
POPUP_MIN_DISPLAY_SECONDS/POPUP_FREEZE_SECONDS_MAX) with the map's own
marker + grey route guideline already visible behind/around the card --
a "here's where you're headed" preview before the card fades and the
top-down establishing shot (see `topdown_transition_seconds` above)
zooms in toward the start marker and the walk begins. Skipped entirely
(clip opens straight on the establishing shot) when there's no photo.

`start_popup_image`: only ever set on the trip's very first leg (its
departure is the trip's own true first waypoint, which is never
anyone's destination and so never otherwise gets a residential popup
moment — every other leg's departure IS the previous leg's destination,
already previewed there via `dest_popup_image`). Gets the exact same
fullscreen -> shrink-to-leader-card treatment as `dest_popup_image`
(see `leg_photo_card.play_leg_photo_card`, the shared implementation) and plays
FIRST, right after the warm-up frame, before the destination preview.
Skipped entirely when there's no photo.

`dest_label`: the destination waypoint's display label for the banner.
`mode`: one of _MODE_HUD's keys ("walking", "ferry", "driving",
"airplane") -- drives the HUD's icon/label/banner-suffix AND (when
`travel_speed_kmh` is left as None) the default pacing speed used to
time the leg. An unrecognized mode falls back to walking's HUD chrome
but keeps whatever `travel_speed_kmh` was actually passed.

`target_duration_seconds`: overrides the VIDEO's own length (how long
the camera actually takes to travel the leg), decoupling it from
`travel_speed_kmh`/`total_leg_km` -- real routes range from a few
meters to several kilometers per leg, and playing every one of them
out at literal real-world walking/ferry pace would make some clips
seconds long and others HOURS long. `travel_speed_kmh` still drives
the HUD's own displayed remaining-time estimate (the real-world
"X 分" a viewer would actually take), which is deliberately left
independent of the animation's compressed playback length. Leave this
None to fall back to real-world pacing (fine for a short/standalone
leg, e.g. in an isolated test) -- route2vdo.py's real pipeline always
passes this from the leg's own already-computed target duration.

`dest_popup_narration_seconds`/`start_popup_narration_seconds`: the
narration length of the destination/departure waypoint, passed by
route2vdo.py. The arrival card (and each stop-by's, from its landmark's
`narration_audio_seconds`) stays small until its voice is done, then grows
fullscreen. The departure's is not used.

`start_cue_seconds`: when the leg's narration carries a {start} cue, the
second of the narration at which the walker should START moving. The
narration then plays from the clip's first frame: if the opening (warm-up,
photos, intro zoom) ends before that, its last frame is held until the
cue; if it ends after, the narration is delayed by the difference. Left
None, the narration is delayed by the whole opening so the voice starts
with the walk. Either way the delay is written next to the clip as a
`.timing.json` (see services/vdoprocessing/cliptiming.py) for the
subtitle burn and final export to apply.

`piece_start_cues`: the same per narration piece of a leg cut at stop-bys
(the first equals `start_cue_seconds`): each later piece holds its opening's
last frame until its own {start}.

`arrival_photo_hold_seconds`: how long the at-arrival photo stays fullscreen
AFTER it has finished growing. The clip's last frames are these, so the
caller can dissolve them into the attraction video that follows: the photo
grows to fullscreen first, then fades - the fade never overlaps the grow.
Defaults to tuning.RESIDENTIAL_ARRIVAL_POPUP_HOLD_SECONDS (0).

`arrival_wait_seconds`: the walker got to the destination before its
narration ended. It stays put on the arrived map for this long (the voice
finishing), and only then does the at-arrival photo start to grow. Left
None, the old fixed pauses apply (tuning.RESIDENTIAL_ARRIVAL_FREEZE_SECONDS,
`arrival_hold_seconds`).

`dest_image_display`: the destination waypoint's `image_display` from
job_config.json decides how its at-arrival photo ends: "pip" keeps a small
card (no fullscreen), anything else ("cover"/"fullscreen") grows to
fullscreen. Either way the clip then dissolves into the attraction video.

Returns a LIST of output paths, not a single one -- normally just
`[output_path]`, but a connected stop-by's fullscreen photo pause (see
`landmarks` above) cuts the leg into an extra file right at its
fullscreen beat, so a leg with one or more of those produces that many
additional paths, all still using `output_path`'s own filename with a
"_cont{n}" suffix so downstream (audio mux, subtitles, timeline) still
resolves every one of them back to this SAME leg by filename.

## render_residential_leg_pydeck.current_stop

The merged top bar's progress segment: "Stop N of total". None (no segment at all) when either end
is unknown.

## render_residential_leg_pydeck.chain_badges

The chain pill's own start/end circle badges -- the same S/E/number glyph already on that
waypoint's map pin (pin_icons' numbered teardrop), not a fresh number of our own.

## _record_leg

`wait_spots`: [(walk seconds, card, hold seconds)] for {view wait} street views (see _wait_view_plan).
`hold_end_card`: the arrival photo card (pip) stays up at the end instead of fading: the next leg slides on with it
(its box goes into the end view file, `opening_view["card"]` of that leg).

## _leg_framing.max_zoom

A walk whose whole length is a few dozen metres (tuning.LEG_FRAME_TINY_SPAN_KM) was about 90 px long at the usual zoom cap, so it gets a
closer one. The walker and the stop dots are capped in pixels because their sizes are in metres. The cap is not in a
walk's fingerprint: one made before keeps its old zoom until it is made again.
