# services/vdoprocessing/videopipeline/leg_sequence.py

Notes moved out of `services/vdoprocessing/videopipeline/leg_sequence.py`, by the name they explain (first line numbers as of the move).

## module

Step 4's walking legs: the stops' pop-up data on the overview route, and each leg's render entry
(positions, mode, ferry geometry, the audio-first walk plan, pins and pop-ups).

## _MIN_FERRY_SAMPLE_POINTS

Bounds on how many points a synthetic straight-line ferry crossing is
sampled into when there's no cached routed polyline for that leg (see the
"No cached route for this leg" fallback below).

## stopbys_near_the_route

{position: index of the closest leg point} for each not-connected stop-by within STOPBY_WALK_NEAR_METERS of
the leg's line, or farther but visible in the leg's frame and closest to a point past the leg's start: the walk
goes there first and its photo pops up on the way. The others (off-frame, or closest to the start, where the
walk would be empty) pop at the stop before them with the camera fly-out instead: a pop-up for a spot that is
not on screen reads as a mistake.
shortcut: distance to the line's points, not its segments; fine while routed points are dense (tens of metres).

## _in_leg_frame

Roughly on screen in the leg's locked framing: that view fits the whole path, so the path's box grows to the
frame's shape (the shorter side gains the slack) and then by STOPBY_VISIBLE_FRAME_PAD each side.
shortcut: no pixel margins (the HUD band), so it reads a little wider than the real frame; the margins only
make it stricter, and a wrongly excluded spot still gets the camera fly-out, which looks right either way.

## _play_order

Sort key for a leg's markers: route order (`pos_in_chunk`), an off-route stop-by ("pops_after") right after
the stop-by it pops up at ("" = the departure stop, first), several in waypoint order, closed places last.

## _with_true_ends

(waypoints, route indices, whether a start was added) with the trip's TRUE start/end prepended/appended.

[NOTE] job_config's "waypoints" excludes start_point/end_point, so without them the first/last leg would begin/end
at the first/last WAYPOINT and the true ends would get no leg, pin or "S"/"E" label. These are LOCAL copies: the
shared lists stay as they are because audio_durations/seg_durations/route_labels are indexed against the originals.
Skipped when the true end already coincides with the first/last row. Neither point has a "popup_image", so
they get a leg and a pin but no photo.

## _pin_tables

The lookups by waypoint id/position: raw position, overview glyph (S, 1, 2 ... E), pin image, the stop a
return stop shows the pin of, and the closed places' route points.

[NOTE] audio_durations/audio_pauses/seg_durations are indexed by the RAW position in `waypoints` (audio_step's
`enumerate(waypoints)`), but stop-by merging can skip a waypoint as a leg boundary, so a leg's position in the
fetcher's sequence no longer equals its departure's raw position: every lookup resolves through id_to_position.
Glyphs count over res_waypoints, which carries the separate start/end points exactly as the overview does.

## _leg_positions

The leg's departure/arrival RAW positions, by id; the positional guess only for a waypoint with no "id"
(older data saved before ids were assigned).

## _ferry_chunk

A ferry leg's own line, with its map refetched around it (leg_item's img_path/extent are replaced).

[NOTE] route_df's GPS track for a ferry crossing may be sparse or road-snapped, so use the routed polyline from
the route cache (the one the map UI draws), else a straight crossing between the stops sampled `count` points.

## _route_stops

(stop positions in walk order, those walked to, {position: id of the stop it pops up at}) for the stop-bys
with a photo between the leg's ends.

An off-route stop-by pops up at the stop before it in waypoint order, without walking: the departure stop ("")
or the connected stop-by before it, right after that one's photo. One close to the leg's line is walked to
like a connected one.

## _piece_plan

(plan, silent) for the piece walking toward `target`: leg_walk_plan's (walk, start cue, wait), None past the
waypoints or when nothing is narrated and the leg is to walk at one pace.

## _piece_plan.(line 305: `return (0.0 if target in at_start else natural, No`)

No voice for this stop (an empty script): it keeps its natural walk (a pop-up at a stop takes none)
instead of dropping the whole leg's plan, which made every piece one slow speed.

## _leg_narration

Audio first: the narration that plays over each walk is its DESTINATION's (leg_pieces.py), so its length
decides how long the walk is (narration_step.leg_walk_plan): the walker may arrive early (waiting there, at
most max_early_arrival_seconds) but never late. A leg cut at connected stop-bys is planned piece by piece.

## _leg_narration.piece_targets

[NOTE] [Cues] A stop-by that only pops up (no walk) is no piece of the walk plan (pedestrian._segment_plan
leaves it out), so cue spans and {start} leads are numbered without it; counting it shifted every later
piece, and the destination's {slow}/{at N}/... then matched no plan entry.

## _leg_cues

(street_view_cues, turn_cues, pace_cues, at_cues) for route2vdo, one list each (cue times from the store).

{view} … {/view} / {turn}: when the street view cards pop in and out; {slow} / {fast} / {stop} … {/…}: the
walker's pace (pedestrian._paced_plan); {at N}: the walker must be at the leg's Nth turn when the voice reaches
it (pedestrian._at_points_plan).

## _leg_map_fields.leg_popups

A residential clip starts at the previous waypoint, so only the destination popup may end its route
animation: including the start popup would end the renderer on the first frame of every leg.

## _leg_map_fields.leg_heights

[NOTE] [Heatmap] The app writes each track point's elevation into raw_track.gpx (GPSBabel's csv: `height`);
only with the switch on, and only when it lines up with the leg's points (a ferry leg's chunk is synthetic).

## _leg_map_fields.(line 460: `"leg_start_popup": route_popups[leg.start_idx],`)

Each leg gets its own departure + arrival pair (shown at its opening, shrink) instead of relying on the
previous leg's arrival preview.

## _leg_map_fields.(line 463: `"trip_end_popup": route_popups[end_idx] if leg.end`)

route2vdo falls back to this when a trailing synthetic end_point leg has no popup of its own (the last
REAL waypoint's), so the video's final clip does not arrive on no photo.

## _leg_pin_fields

The leg's two pins and the HUD's "stop N of total" count: places in the order they are reached (S is 1,
each leg's destination the next); a return stop is not a new place, so it adds nothing to N or the total.

## _leg_mid_markers

The merged-in stop-bys along the leg, in the order the pauses play (the leg's pieces are cut in it): route
order, each off-route stop-by right after the stop it pops up at. "pos_in_chunk" (0-based into the leg's own
points, not the route_df row) is what waypoints.py needs to know the traveler has passed one.

## _leg_identity_fields.(line 544: `"start_pos": -1 if added_start and leg.seq_idx == `)

The departure waypoint's RAW position goes into the output clip's filename (waypoints.py), so the audio-mux
loop and timeline_step resolve the narration by position, not a clip counter that stop-by merging would
throw out of sync. -1 for the leg from a separate start point (file 02_waypoint_00_*): it has no waypoint
of its own and would otherwise share 01 with the first stop's leg, each run deleting the other.

## _leg_identity_fields.(line 549: `"start_waypoint_id": item.get("start_waypoint_id")`)

route2vdo writes the destination into the leg's _pieces.json so leg_pieces.py plays the DESTINATION's
narration over the walk toward it.

## build_leg_sequence.(line 640: `logger.info("Step 4: render_mode=%s — skipping res`)

[NOTE] Overview-only (or just its recap frame): no per-leg residential map tile fetches or clips;
res_sequence stays [], which RouteAnimator.render already treats as "nothing to render".

## build_leg_sequence.sequence_data

[NOTE] Stop-by leg-merging is a per-project toggle; multi-tile chunk splitting stays off (math.inf): enabling
it also needs the audio-mux/timeline position lookups reworked for several clips sharing one leg's narration.

## _waypoint_popup.(line 695: `"is_stopby": bool(wp.get("isStopBy", False) or wp_`)

Like MapArea.tsx, a stop-by is always a "stopby" pin (here with its "+N") and skipped by the others' numbering. A
waypoint skipped in video export is drawn and numbered like one, but only pops up as the walker passes
(is_skipped: never batched, never stopped at - see popups.py).

## _waypoint_popup.(line 706: `"connect_to_route": bool(wp.get("connectToRoute", `)

A CONNECTED stop-by is one the route runs through: an ordinary stop that merely LOOKS different. An
unconnected one is a landmark never walked to, shown with the previous normal stop (overview.py's
_attach_stopby_groups).

## _waypoint_popup.(line 710: `"lat": wp.get("lat"),`)

The waypoint's own GPS coordinates, apart from the nearest TRACK point used for x/y: overview.py
re-projects a stop-by seen from afar to its own lat/lng instead of snapping it onto the route line.

## inject_waypoint_popups.wp["_narration_audio_seconds"]

[NOTE] The waypoint's own narration TTS length (audio_durations, 1:1 with `enumerate(waypoints)`) is
stashed on the waypoint dict ITSELF so it rides along wherever that dict is reused, notably
process_residential_sequence's mid_markers/landmarks: the fullscreen popup's hold must not cut away
before the muxed narration ends ("freeze_seconds" is only the fallback with no narration;
see pedestrian.py's `_min_hold_seconds`).

## _around_photos

2026-12-25, user request: after a photo-only stop-by the walker goes on at once and the voice is told while walking, so
that piece's {start} wait is walked instead of stood (the clip stays as long). The walk to such a stop-by is shortened
so the photo is over when the voice is, unless an {arrive}/{end} cue sets the arrival. Clip lengths stay what they were.
