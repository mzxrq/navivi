# services/vdoprocessing/route2vdo.py

Notes moved out of `services/vdoprocessing/route2vdo.py`, by the name they explain (first line numbers as of the move).

## module

Route to Video Animator (route2vdo.py)
---------------------------------------------------------------------------
Main Orchestrator. Parses CLI arguments and JSON data, then routes
the drawing commands to the Spatial renderer.
---------------------------------------------------------------------------

## DEFAULT_LINE_THICKNESS

Shared fallback defaults — reused both as the initial GraphicsEngine
config value and later as the CLI --thickness/--radius/--summary-hold
fallback when neither the CLI flag nor the route JSON's settings supply
one. Named here so both use sites can't silently drift apart.

## LEG_RENDER_VERSION

Bump when the leg rendering code changes what it draws (v2: stop-by
photos always go fullscreen, image_display ignored; v3: legs open on the
departure photo, not the destination's; v4: HUD card is the overview's
summary card; v5: framing clears the corner banners and the caption;
v6: the card's Total counts down the whole trip, not just the leg;
v7: leg card numbers are the overview card's own per-leg numbers;
v8: stop-bys are framed too, and the summary card sits lower;
v9: the 3D leg HUD card sits as low as the 2D one).

## LEG_FAR_STOPBY_VERSION

Bumped when the camera move to a far stop-by changes (only legs with one re-render; v1: fly out and back,
v2: the leg's frame no longer stops at it; v3: the walk's frame no longer widens to hold it).

## _LEG_CHECKPOINT_PARTS

A leg is reused unless its waypoints' route inputs (see route_inputs.py) or
the render version changed, or its files are missing. Not "latlon": the app
can save a different line for the same waypoints.

## _LEG_RECORDED_PARTS

The stops' names on the leg's banner and its narration timing (fix.md #9). Compared only when the leg's
record has them, so a leg rendered before these were checked is not re-rendered for it.

## _split_stopby_chain

(the leg's numbered places in travel order, its stop-bys as [name, index of the chain place they come before,
lat, lon]): the banner shows the stop-bys inline, in the order walked, and switches as the walker passes each.
lat/lon come from the leg's per-point lats/lons (labels run parallel to them) and are None when they don't line up.
The destination always stays in the chain.

## _legs_join

Whether `nxt` can carry on from `prev`'s last frame: both are drawn by the street-level renderer and `nxt`
starts where `prev` ended.

## _brief_leg_stats

(km, seconds) the overview card counts for this leg: its brief legs from
the start waypoint to the end one (several when a connected stop-by splits it).

## _leg_distance_and_seconds

A leg's (km, seconds) as the overview card counts them; legs it has no
match for (a synthetic start/end leg) are measured at the same speeds.

## _leg_fingerprint

Hash of everything a residential leg's clip is rendered from (its
route piece, destination and every render argument - walk length,
photos, cue timing).

## _leg_fingerprint_parts

Short hash per fingerprint input, stored beside the fingerprint so a
mismatch can name what changed.

## _leg_fingerprint_parts.reopen

A connected or walked-past stop-by cuts the leg and the next piece opens on its photo and a camera move; only
those legs re-render when that opening changes (v3: a brief re-open and a shorter hop, which delayed the
narration; v4: the camera moves only when the next stretch doesn't fit the frame; v5: a glide, no zoom-out hop; v6: the next-stop card stays on the stop-by; v7: the
destination's pin is not left at the frame's edge).

## cut_landmark_ids

The stop-bys a leg is cut at, in order: one with a photo that exists and a narration piece of its own
(connected or not). Must match what actually cuts (stopby_pause: `walk_seconds` set, see leg_sequence's
marker_plans) - listing one that does not cut shifts every piece onto the stop before it and drops the
destination's narration off the end, leaving the leg silent.

## leg_clips

A leg's finished pieces in play order (X, X_cont2, ..., X_cont10): leg_pieces.py's "_padded" copies left
out, and sorted by piece number (as text, _cont10 came before _cont2 and got the wrong narration).

## restore_leg

When the leg's kept variant was rendered from these inputs (a setting switched off and back on), swaps it in:
the current files become the kept variant. Returns the restored clips; [] when there is nothing to restore.

## RouteAnimator.__init__.map_font_size

NOTE: `self.config` here is already the flattened settings dict
render_route_video builds (animator_config) — it has no nested
"settings" key of its own, so a `self.config.get("settings", {})`
lookup (the old code) always fell through to `{}` and silently
discarded whatever settings.map_font_size/card_border_* a project
actually configured. Read the keys directly off self.config.

## RouteAnimator.__init__.marker_color

Was hardcoded to (0, 0, 255)/(0, 0, 220) here — both pure red
in BGR — completely independent of (and inconsistent with)
tuning.DEFAULT_MARKER_COLOR's own blue default. Since a
project's job_config.json rarely sets "marker_color"
explicitly, every not-yet-arrived numbered pin (and every
popup card border, which falls back to this same color —
see PinPainter.color/label_and_color) rendered red
instead of the intended blue in every real render. Falling
back to the SAME tuning.py defaults GraphicsEngineBase
itself already uses keeps this consistent regardless of
which one actually ends up supplying the color.

## RouteAnimator.__init__.mode_line_colors

Per-mode line colors: the pipeline puts {"walking": <the
project's own Route Line color>} here when the project
picked one, so the ordinary leg follows the map-appearance
panel instead of tuning.py's walking blue — see
render_step.py's _mode_line_color_overrides.

## RouteAnimator._freeze_video_end.cmd

[HACK] [Editor] FFmpeg has no native "hold last frame" operation on
an already-encoded clip, so tpad's clone mode re-encodes the whole
file just to duplicate the final frame for hold_seconds.

## RouteAnimator._mapbox_token

The app's token (NAVIVI_MAPBOX_TOKEN), else what a project saved by an older version still carries in its
job_config.json settings (this animator's own config is a curated subset without it), else the old env names.

## RouteAnimator._leg_hud_card_png

PNG renderer for the pydeck leg's distance/time card, drawn with
the same summary card the overview uses. The walker's remaining share
of the line is shown as that share of `leg` (km, seconds), the
overview card's own numbers for this leg. Total = what is left of
this leg plus every later leg (`after`), so it counts down over the trip.

## RouteAnimator._render_residential_pydeck

GeoJsonLayer-driven alternative to LegMapRenderer.render_waypoints (flat top-down): a pedestrian-scale
chase camera, one clip per leg.

Reuses each res_sequence entry's own real `lats`/`lons` (already resolved by render_step.py, including
ferry-leg cached geometry and stop-by-merged legs) and mirrors waypoints.py's
`02_waypoint_{start_pos+1:02d}_{safe_suffix}.mp4` filename convention so downstream audio-muxing/timeline
lookups (which parse that number back out of the filename) keep working unmodified.

Mixed per leg: a leg whose mode is in tuning.RESIDENTIAL_2D_FALLBACK_MODES (currently just airplane) is handed
to the flat 2D renderer for that leg alone; render_waypoints names its output from the leg's own `start_pos`,
so it gets the same filename it would have had in a full-sequence run.

## RouteAnimator._render_residential_pydeck.job_config_path

Street view waypoints: a pop-up photo card on the leg passing nearest, timed by its {view} cues.
shortcut: a one-leg re-render only weighs that leg, so a street view near its ends can land on it; fine for now.

## RouteAnimator._read_res_job_config

(raw job_config, waypoints by id, id -> RAW 0-based index in job_config's "waypoints", attraction dir).
[NOTE] The index is the one helpers.attraction_output_filename names a waypoint's attraction video with. It is
built here, not from render_step's res_waypoints (which can have a synthetic start/end PREPENDED and shift every
position by one), so a connected stop-by's attraction lookup matches the file the pipeline produced.

## RouteAnimator._landmark_entry.(line 694: `**({"quiet": True} if no_narration_stop(ctx.wp_by_`)

Nothing to tell here: its photo only pops up as a card, never fullscreen (as a normal stop with
no_narration_stop / `quiet_stop_transition`).

## RouteAnimator._leg_photos

The photos that open and close a leg. render_step stashes the destination's popup as the LAST entry of the
leg's "popups" (a clip only ever ends its route on the arrival stop).

## RouteAnimator._leg_photos.dest_popup_image

With attraction videos on the leg shows the first image (swapped below for the clip's own first frame),
else the last one.

## RouteAnimator._leg_photos.dest_wp

A return stop only pops its photo up as a card (its place had its fullscreen visit already); so does a
place with nothing to tell (no attraction clip follows): the walk goes on.

## RouteAnimator._leg_base_kwargs.target_duration

Narration-synced video length (else a paced distance fallback, see render_step's res_sequence build); real
legs run from meters to kilometers, so literal walking pace would make clips seconds to HOURS long. The HUD's
remaining-time estimate stays real-world.

## RouteAnimator._leg_base_kwargs.bottom_reserve_px

No reserve for the burned caption's band: it squeezed tall/vertical legs for little benefit
(LEG_FRAME_BOTTOM_PIN_PX already keeps the start pin's own label clear).

## RouteAnimator._add_leg_joins

How this leg opens and closes against its neighbours: it carries on from the leg before's last camera
(setting quiet_stop_transition "zoom" turns that off, except at return stops).

## RouteAnimator._add_leg_joins.no_fade

Marks a join the timeline cuts (the same frame on both sides, and between this leg's own pieces): a
dissolve over a moving camera showed two maps at once.

## RouteAnimator._plan_leg.connected_landmark_ids

Each connectToRoute landmark cuts the leg into one more piece, piece[k] being the walk TOWARD landmark[k] (the
last piece targets the leg's destination). Written as a sidecar JSON so leg_pieces.py's narration split knows
which waypoint's narration belongs to which piece.

## RouteAnimator._plan_leg.leg_glob_prefix

A connected stop-by can split ONE leg into several files sharing this "02_waypoint_{N:02d}_" prefix, so
"already rendered" is checked by the whole prefix.

## RouteAnimator._reusable_leg_files

Files to reuse, stale files to remove after a re-render, ignored changes and the leg's parts. Existing files are only reused
when they match what they were rendered from: a bare existence check kept legs rendered with an old walk
timing forever.

## RouteAnimator._reusable_leg_files.baked

Every themed leg renders clean now (`sidecar` always set): the clip is the map alone and `<clip>.cards.json` holds the cards. A leg on disk
with no card file has its cards baked in: it is kept, compared by `_LegPlan.legacy_hud` (the fingerprint it was made with, so nothing
re-renders for this change) and gets no card items. "Make cards editable" asks for the walk again (`make walk:N` / `record:N --force`, which keeps no clip);
any render of a baked leg records the clean fingerprint.

## RouteAnimator._run_leg.leg_paths

render_residential_leg_pydeck always returns a LIST: a connected stop-by's pause can cut one leg into
several files sharing this prefix ("_cont{n}" per cut); leg_pieces.py splits the leg's narration across them.

## RouteAnimator._hold_overview_end

Skips the extra hold when the clip already ended itself on a blur-out (that blur is its last frame) or
was reused.

## RouteAnimator._hold_overview_end.rendered

Narrated: the renderer already fitted the ending to the voice (overview_timing.fit_ending); a fixed
hold would run past it. Only an unspoken gap left (the voice still going) is held - the mux holds that too.

## RouteAnimator.render

Main rendering orchestrator. Decides which rendering engine to use.

render_mode ("both"/"overview"/"residential") gates which of the
two output videos actually gets rendered — "residential" skips the
overview animation entirely (render_overview is never even called,
so none of its compute is paid for); "overview" relies on
render_step.py having already left res_sequence empty, but is also
checked explicitly here so a caller that passes render_mode
without also gating res_sequence itself still gets isolated
output.

## RouteAnimator.render.(line 1164: `if res_sequence and render_mode != "overview":`)

[NOTE] [Core] Render each waypoint-to-waypoint leg. The GeoJsonLayer
PyDeck chase camera (top-down overview -> tilted follow, per leg)
is now the DEFAULT residential engine — set use_pydeck_pedestrian
to false in a project's settings to opt back into the flat 2D
SpatialRenderer.

## _apply_job_config_labels

[HACK] [IO] Walks up from the output dir looking for job_config.json since this CLI has no direct reference
to the job — swallows any read failure and just falls back to the raw route labels.

## _add_leg_joins, _end_view
A walk planned without a recording (`leg NN --live`) leaves its cards, timing, pieces, last camera and `nofade` mark beside
its plan in `Cache/live`. While `draft.json` lies there, the next walk opens on that camera, not on the old video's.

## _film_plan

Films a walk from its live plan, then copies what lies beside it. Any failure falls back to the recorder, with a warning. A module
function: tests call `_run_leg` with a stand-in animator.

The plan is often of older inputs by then, and made again first (about 8 s): walks are planned before the stops' clips are made, and once
a clip exists the walk opens on that clip's own last frame instead of the photo. `_plan_live` points the themed cards' files at its
own folder, so they are put back.
