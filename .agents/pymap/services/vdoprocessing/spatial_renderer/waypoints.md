# services/vdoprocessing/spatial_renderer/waypoints.py

Notes moved out of `services/vdoprocessing/spatial_renderer/waypoints.py`, by the name they explain (first line numbers as of the move).

## _leg_pin

A leg endpoint as a pin dict. A resolved match carries the waypoint's position in the WHOLE route so
S/E/stop-by/number precedence reflects the trip, not this leg; unresolved falls back to a number-less pin.

## LegMapRenderer._CARD_SLIDE_MARGIN_PX

Extra pixels below the frame a sliding summary card starts from, on
top of its own height, so it genuinely starts off-screen rather than
just below its resting spot. Shared by _play_leg_summary_card's own
entrance and the intro card's hold/exit compositing further down.

## LegMapRenderer._DEFAULT_PASSBY_FREEZE_SECONDS

Default hold time (seconds) for a merged-in mid-route stop-by's
pass-by popup card when it doesn't specify its own freeze_seconds.

## LegMapRenderer._MIN_RESIDENTIAL_POINT_SPACING_PX

Minimum spacing (px) enforced between consecutive residential-map
points before smoothing/animating the path.

## LegMapRenderer._ROUTE_SIMPLIFY_TOLERANCE_PX

[NOTE] [Animation] Looser than the library's 3px default: real routed geometry carries GPS/routing
jitter the default barely touches; this smooths it without cutting real turns.

## LegMapRenderer._MIN_LEG_TOTAL_FRAMES

Floor on total_frames so a very short/near-zero-duration leg still
produces a playable clip instead of 0-1 frames.

## LegMapRenderer._ease_in_out

Same easing curve local_pan_generator.py uses for its Ken-Burns
pans — kept as its own copy rather than imported since that module
is coupled to its own photo pipeline/VideoWriter.

## LegMapRenderer._play_leg_summary_card

Slides this leg's summary card/bar up from off-screen at the
bottom (rather than just fading it in in place), holds it, then
(when `play_exit`) slides it back down and out — same ease-out-
cubic shape _popup_slide_offset_y uses elsewhere for the
overview's own popup cards, just with a distance sized to the
card's own height so it starts genuinely below the frame instead
of a few px below its resting spot. `play_exit=False` for a leg
whose clip ends right here (no next frame for a slide-out to play
into) — it just holds until the clip cuts. `play_hold=False`
skips the static hold entirely (entrance only) — used when the
caller wants to composite the hold/exit itself on top of OTHER,
already-moving frames instead of a static one (see
render_waypoints' own intro_card_hold_frames/
intro_card_exit_frames) so the card stays visible while the route
animation is already playing, not just before it starts.
`margin`/`corner` forward to composite_card_on_frame.

## LegMapRenderer._estimated_real_duration

Real-world travel time from this leg's distance and its mode's configured speed.

[NOTE] total_duration/travel_duration are the animation's length in video-seconds, not a real travel
time, so they are no fallback here (a 6 s ferry ride would read as 6 s); only a leg with no distance
falls back to them.

## LegMapRenderer._leg_chunk_path.leg_file_num

[NOTE] The number is the 1-based departure waypoint's RAW position (render_step.py's "start_pos"):
render_step's audio-mux loop and timeline_step parse it back out (RESIDENTIAL_LEG_RE) to find this
leg's narration, which stop-by leg-merging would throw off a purely sequential `i`.

## LegMapRenderer._mid_marker_pins

Merged-in stop-bys along this leg, drawn as plain pins for the whole clip (not gated on the traveler
having reached them). One with a photo can still show a brief pass-by card.

## LegMapRenderer._mid_marker_pins.(line 399: `"trigger_x": marker_data["px"][0], "trigger_y": ma`)

[NOTE] The pass-by trigger tests the recorded-track pixel, not the display position: a stop-by
reprojected onto its real coordinate can sit far from the walked path and would never fire.

## LegMapRenderer._landmark_labels

Label chips for every stop-by plus the destination: (items, sprites, resolved positions).

[NOTE] A stop-by pin only carries its "+N", so its name would come from the base map tile, which is
inconsistent (OSM may not tag it at this zoom); every stop-by gets the same chip as a numbered stop.

## LegMapRenderer._build_leg_scene.start_label

[NOTE] Resolved once and shared by the intro beat and the animation's own start/end markers, so a leg
through a repeated place name shows the same S/E/stop-by/number in both.

## LegMapRenderer._play_passby_card

A brief pip card for a stop-by the traveler passes: fades in over the live frame, holds, fades out
while the leg keeps animating (not a real stop: no fullscreen, doesn't end the clip).

## LegMapRenderer._play_arrival

The arrival sequence: plain hold, the leg's summary card, then scale-up-with-blur to fullscreen.
Returns whether the summary card was shown.

## LegMapRenderer._play_arrival.(line 597: `LeaderStyle.stamp(popup, border_color=(`)

[NOTE] [Popup] end_pin_color can be None (not-yet-"arrived" pin) and popup_box.py's border_color
lookup only defaults on a missing key, so None would crash it: fall back to marker_color.

## LegMapRenderer._play_arrivals.(line 659: `if popup["index"] == 0:`)

The departure popup already played in the intro; without this the traveler starting on top of
it would trigger it again within the first frames and end the clip almost immediately.
