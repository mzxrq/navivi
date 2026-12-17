# services/vdoprocessing/spatial_renderer/overview.py

Notes moved out of `services/vdoprocessing/spatial_renderer/overview.py`, by the name they explain (first line numbers as of the move).

## module

The overview map render entry point: sets up the route (labels, speed-
weighted path, intro beat), delegates the frame-by-frame animation to
_OverviewAnimationMixin, then closes out with the recap/summary/ending
highlight. The mode-breakpoint/path-pacing helpers live in
overview_pacing.py and the animation loop itself in overview_animation.py —
both split out of this file to keep it to the setup/wrap-up orchestration.

## WalkOverview._render_sub_course_part

After the main course's summary: the main route stays, faded, the marker sets off again from the branch
stop along the sub course (config "sub_course_overview", render_step._sub_overview_frame), then its own
summary card (main start -> sub course end).

## WalkOverview._ov_reset_hud

The persistent top bar (title; what is left over the whole route), drawn per frame by
overview_animation.py's _NoticeWriter; each piece is skipped when its value is missing.

## WalkOverview._ov_walk_theme

The walk overview's title and totals in the project's hud.json design, or None (no hud.json, another
overview style, an unknown theme): then the plain top bar is drawn. Totals sit bottom right here, and the
recap's summary card goes top right (_ov_reserved_boxes).

## WalkOverview._ov_attach_groups

Which stop-bys ride along with which stop (see _attach_stopby_groups). Closed places (red ×) never stop
the walk: they pop up as it passes, then all come in together at {closed} at the end.

## WalkOverview._ov_style_badges

Card border = the waypoint's own pin color, and its badge shows the glyph its pin does ("S", "E", "+1" or
its visit number). Set once here: nearly every card downstream starts from a .copy() of these entries.

## WalkOverview._ov_obstacle_arrays

(route_avoid_points, route_obstacle_arr, recap_obstacle_arr): the static footprint (full route line + every
pin), computed once from the whole route so a waypoint's card lands in the same corner whenever it triggers.

## WalkOverview._ov_reserved_boxes

(summary_card, reserved_boxes): built up front so the cards laid out later keep off the summary card's
bottom-right corner and the fixed spot of the "passing a stop-by" / "closed place" notice.

## WalkOverview._walk_rail_marks

The progress rail's ticks for the walk: the course's, one per stop on the route, at the share of the walk
where the walker reaches it. Stop-bys it only passes get none.

## WalkOverview._ov_layout_stay_cards

One spot and size per place, for the whole video (storyboards with cards_stay): stamps "stay_box" and
"stay_scale" on one popup per place that has a photo, round the groups of pins and off the route
(`route_path`, the drawn line) and the HUD. Every other popup gets "no_card" and shows its pin only.
"card_scale" is left alone.

## WalkOverview._ov_spotlight_spots

Gives every card that stays its pin's number badge, and then, by the storyboard's stop_card_spotlight: the
spot its spotlight card rests at (spotlight.py), clear of the HUD and notices, the route, the pins and the
other cards; or the name inside the photo of the card as it is (walk_card_hud).

## WalkOverview._ov_recap_preview_plate

The plate the walk stashes at its last frame, built straight from the background since no walk ran, with
each point's own travel mode so ferry and car legs are colored as in the real render.

## WalkOverview._ov_fit_ending

With narration the ending lasts as long as its closing line: the summary hold and the last pause stretch
or shrink so the video ends with the voice (overview_timing.fit_ending).

## WalkOverview._ov_play_ending_highlight.remaining_for_highlight

However fit_ending split the remaining voice, what's STILL left after the summary hold is what the
highlight needs to stay up for.

## WalkOverview._ov_play_ending_highlight.distance_cue

The {distance} cue is a direct audio measurement: a floor, so the highlight can't let go before that
line is spoken even if the whole-duration estimate drifted.

## WalkOverview._ov_begin_checkpoint

Fingerprint the inputs and decide whether the finished file is reused (last_overview_reused: a reused
file already has its end hold, so the caller must not add another). Returns the callable that records the
fingerprint once the file is final. Reused only while its own inputs are unchanged, so an edit to one leg's
narration no longer re-renders the whole overview.

## WalkOverview._ov_plan_path

(smooth_path, mode_breakpoints, cum_smooth_dist, total_smooth_dist); also stashes the color breakpoints
and the lat/lon route the ending highlight redraws.
