# Overview, recap and ending

Moved out of `.agents/CLAUDE.md`.

- Overview cards (all styles, `docs/OVERVIEW_RULES.md` 8.18, `tests/test_card_layout.py`,
  `tests/test_card_spots.py`): one card per place with a photo, one spot and one size for the whole video, the
  recap / last frame included. `RingLayout._layout_ring_cards` lays them all out before the first frame: freely round
  their pins (`card_spots.place_cards`: leaders ≤ `OVERVIEW_CARD_MAX_LEADER_PX` 250 that cross nothing and pass over
  no other pin, cards facing away from their group; `RingLayout._free_search` tries every size from the largest down, as
  a size can fit where a smaller one does not; counts bound the search, never time), falling back to the
  nearest-free-spot search (`_layout_ring_search`) where nothing fits or one group has over 30 pins. Pins that get no
  card are passed as `others` so cards and leaders keep off them too. walk/map stamp the stay spot
  (`WalkOverview._ov_layout_stay_cards`, via `CardSpot.stamp`), course in `CourseOverview._course_cards`. Typed view of the card
  dict: `services/vdoprocessing/overview_model.py` (`CardSpot`, `PlaceTiming`, `LeaderStyle`, `CardState`,
  `CardStyle`, `Place`); the dict stays the carrier between functions and the painter's API. A place without a photo
  shows its pin only (`no_card`). Route map's big arriving photo (`CardState.big`) becomes the standing card when
  it closes.
  Leaders are straight, pin to the nearest point of the rounded card (`leader_straight`, set in `_ov_style_badges`);
  the course cuts them under the card as DRAWN (`popup_card_geometry`, not the layout footprint). The fallback search
  keeps cards off earlier leaders and `_ring_untangle` re-deals the spots among the pins.
  `settings.overview_cards_stay` off closes cards during the walk (course: when the next one pops, up at least
  `tuning.COURSE_CARD_MIN_SECONDS`); the recap / last map shows them at the same spots.
  There is no pill badge recap setting any more (`overview_recap_style` removed).
- Course overview extras: its progress rail shrinks to the room right of the stop-by / closed notices as they come up
  (`_course_rail_left`), and its summary is always the discs-and-chips `create_summary_card_circles`, whatever
  `summary_card_style` says. The walk overview draws no preview badge for the stop ahead (removed 2026-11-21); the
  top bar is the same in every style (`render_overview_hud`: title left; remaining over whole route right; no
  headline, "A → B", mode times or stop counter, 8.14). `shoot.py` previews the course last frame for a course project.
- Pill badges (`pill_lattice.py::PillLattice._layout_recap_cards`, `tests/test_recap_pill_layout.py`): used by the ending clip
  (`finale_step._recap_badges`) and by a recap whose storyboard keeps no cards up. **No leader lines**
  (`leaders=False`), so the badges pack at `_RECAP_BADGE_TOUCH_GAP`. Numbered stops are never locked into one cluster
  block (each takes its nearest cell, the run ordering keeps S, 1, 2 …), a band of lattice columns slides its rows off
  the route and pins together (`_slots_slide_bands`), and the start's badge claims the free cell nearest its pin
  before the matching (`_recap_cards_lock_start`). A badge pays for the route it buries (`_recap_cards_route_cover`,
  `_ROUTE_COVER_PULL_PX`, per badge WIDTH of line) and far more for a pin head it hides (`_recap_cards_pin_cover`);
  one left more than `_BADGE_FAR_PX` from its pin sets `badge_far` and `PinPainter.draw_dot` then draws the numbered pin.
  A cluster's head is picked by the pins its whole block would hide.
- The course overview passes its drawn path to the layout
  resampled every 6 px (a ferry leg's raw points are only its ends). The course map is fetched
  `tuning.COURSE_OPEN_ZOOM` wider (`overview_framing._widen`) and the video eases out to it (`course._open_zoom`). After the trace,
  stop-bys and closed places come up one by one across their sentence (`_set_reveal_times`, with a ring `_draw_ripple`),
  and the walked stops' cards fade away entirely (`_BADGE_DIM` 0, the user's choice 2026-11-30).
  To the end of the map: `{distance}` said before `{end}` makes the trace wait at the last stop and run the last leg at
  `{end}` (`course.hold_for_goal`); repeating rings go only to permit places, from the warning on (the user found rings
  on every quiet pin too busy, 2026-11-30); a stop-by
  with a `permitNote` (stop editor) is amber and at `{permit}` (else just after the pins) `spatial_renderer/permit.py`
  dims the rest and shows the note in a banner styled like the stop-by notices (no connecting line: the user can't
  control what it would link). Walking legs send one
  such ring (`LEG_RIPPLE_COUNT`) from a `quiet` landmark or quiet destination (`pydeckrecorder/ripple.py`, drawn on the captured frames).
  The intro dissolves into the overview (0.3 s, `timeline_step._apply_fades`).
  The GL ending stays a hard cut (a crossfade was tried 2026-11-21; the user preferred the cut).
  Cluster zoom is off unless a style's storyboard file says `"cluster_zoom": true` (all three say false since
  2026-11-30, the user's choice). When on, camera moves are real map zooms (`spatial_renderer/cluster_zoom.py`, 8.9): a cluster is the
  storyboard's `cluster_min_stops` (2) or more stops in route order, each within one pin width
  (`CLUSTER_PIN_WIDTH_RADII` marker radii) of the next on screen (`cluster_views`; true positions, not decluttered
  pins). The course times it by its trace (`course_timing.zoom_view(t)`: the opening ease-out, then `dense_zooms`, held until
  the trace leaves); walk and map by the walker (`WalkCamera`, counted in written frames so a wait on the voice stays
  in; `_NoticeWriter` swaps in `_walk_zoomed_frame`, and the walk ends back on the whole map). The GL map is captured
  once per distinct view (`_gl_view_frames`, `gl_view_state`, frames saved to a temp dir as they come), and
  `_course_zoomed_map` / `_walk_zoomed_frame` redraw route, pins, walker and cards on it at their zoomed places but
  normal size. A zoomed frame redraws the Route map's card, so it restores `graphics.cards._slide_frames` (one count a frame), and
  that big card fades to its own zoomed spot too (`_walk_zoom_big_spot`; left in place, the pins moved under it).
  A card up during a zoom keeps its size: it fades out at its spot and in at the nearest clear one by its zoomed pin,
  and back (`layout_geometry.zoom_card_alphas`; never sliding). A card whose pin is out of view is hidden meanwhile
  (`_place_zoom_cards`, circle or ring search, all in-view cards at once, kept for the zoom). The overview background
  is always the straight-down GL map in every style (`mapfetcher.fetch_image`, GPU; no key or a failed capture is an
  error, no raster fallback; `raster=True` only for `recap_frame` and `test_overview_map`). If only the zoom capture
  fails, the base map is cropped and the cards redrawn on it. The flat pydeck overview (`use_pydeck_overview`) is
  removed. The ending reads job_config.json from the
  folders ABOVE the output dir, so a test render outside the project silently has no ending.
- Pill badge lattice detail: one badge per PLACE (a return stop shares the first visit's, `_recap_popup_set`), all on one frame-wide lattice
  (`_recap_card_slots`, cells offered nearest-pin-first) so they line up in rows and columns and can never overlap.
  A badge within `_BADGE_BESIDE_PIN` of its own pin may rest on the route line and its leader is not charged the
  route-crossing penalty — every stop sits ON the route, so the old keep-off rule left no cell beside any pin and each
  badge was placed across the water with a long leader. Rows are laid out per COLUMN, from the top clearance down to
  whatever is reserved below that column (the summary card's corner, the stop-by notice), so a blocked column's bottom
  row lands where a full-height badge still clears — one ladder for the whole frame put that row where only a short
  name fitted, and the longest name's badge was pushed out of the block of stops it belongs to. A block shows one kind
  at a time and each kind in the order it was walked — S, 1, 2, 3 … E, then stop-bys, then closed places — trading
  cells only inside the block (two empty cells end it, one does not; rows within `_SAME_ROW_PX` count as one row,
  since per-column rows can differ by a pixel). A long name simply makes a taller badge that hangs below its
  neighbours, their tops aligned. Where the map is empty is measured from the background image itself
  (`_clutter_cost`: local contrast at 1/8 scale, so water and quiet blocks score low) and priced with
  `_CLUTTER_PULL_PX`, kept low (120) because the recap fades its map anyway. There is no
  pull toward the middle of a kind's pins (the old `_KIND_PULL`): on a route split between an island and the mainland
  that middle is open water, and it stranded any stop with no near neighbour of its kind out in it. The background is
  `plain_recap_plate` — the tiles faded `_RECAP_MAP_FADE` toward white with the route redrawn on top at full strength,
  built BEFORE the route goes on (fading the finished plate took the route with it, and holding a band around the
  route out of the fade just restored a ribbon of unfaded sea). Preview a frame without rendering a video:
  `.agents/scratch/recap-layout/shoot.py` (render_mode `recap_frame`, 2D CPU only, ~1 min) — point it at a COPY of a
  project.
