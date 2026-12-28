# services/vdoprocessing/pydeckrecorder/stopby_pause.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/stopby_pause.py`, by the name they explain (first line numbers as of the move).

## module

A stop-by's photo moment during a walking leg: the small leader-line card, its growth to fullscreen and
the cut into the leg's next piece (or a passing pip card).

## _FRAME_SHOT

Screenshot options for every frame a residential leg pipes into ffmpeg
(read as mjpeg - see _record_leg's _spawn_ffmpeg). All frames of one pipe
must share this format.

## screen_props

[(left, top, w, h)] of the props on screen now (banners, stop chain, compass, summary/elevation card, caption,
plus the `extra` selectors): a photo card is placed off them (leg_camera._clear_card_spot).

## _back_from_the_clip.reopen_and_shrink

The new piece opens on the photo fullscreen and shrinks into its card
above the marker (as a leg opens on its photo), holds, then fades out.

## _back_from_the_clip.(line 115: `await cut_to_new_clip()`)

The canvas never stopped rendering across the cut: the walk's map/trail
are underneath the photo the whole time. Without a video the photo was already held fullscreen for freeze_sec
above, so the new piece only re-establishes it briefly; holding freeze_sec again showed the same still for
twice as long and pushed this piece's narration that much later.

## _passing_card.idx

Unconnected landmark: no growth, no attraction video, no leg
cut, and (unlike the shared pop-in/hold below) no freeze either
-- each rendered step also advances the walker one frame via
the caller's own `advance_frame`, so the dot/trail keep moving
under the card for the whole pop-in/hold/fade-out beat instead
of stalling. Falls back to a plain repeated screenshot (the old
frozen behavior) if the caller didn't wire up `advance_frame`.

## _passing_card.(line 191: `if not stopby.get("passing") and stopby.get("walk_`)

Only a stop-by the leg planned a piece for ends a clip here; it is the one that carries `walk_seconds`
(leg_sequence's marker_plans). A street photo is "passing", and a stop-by the plan skipped (not visited
and not closed, see leg_sequence's stop_positions) must not cut either: the piece after it would inherit
the destination's whole narration with only the leftover walk, and leg_pieces froze the last frame to
cover the rest - 7 s of a held photo on tomogashimashuhen's 第四砲台跡.

## _put_card.card_w

Small leader card, same aspect ratio as the frame itself (keeps the
object-fit:cover crop identical at every size -- see the leg-opening
sequence's own note on why this matters), floated just above the
marker with a leader line connecting its bottom edge down to it. Same
size for every card regardless of pip_only -- a pip stays this size
the whole time, a connected stop-by's card only starts here before
growing to fullscreen, but there's no reason for the two to look
like different card sizes in the moment before that growth.

## _put_card.card_gap

64, not 26: the stop-by's own name pill can land above, below or beside its marker (whichever clears
the route), with only ~12px of its own clearance -- 26 wasn't enough room, so the card (a DOM image,
always painted over the canvas pill underneath it) ended up sitting right on top of the pill.

## _put_card.card_left

Clamped to stay fully inside the frame -- a marker near an edge (see
the screenshot that prompted this: 石標 sitting right near the top
edge) used to float this card straight off-screen, floating it
centered/above the marker unconditionally with no bounds check at
all. The leader line's own anchor point is recomputed from the
CLAMPED box below (its bottom-center), not the marker's raw
position, so it still visibly connects to wherever the card actually
ended up instead of pointing at empty space.

## _play_stopby_photo_pause

`avoid_lonlat`: the leg's route; the card goes where it covers the least of it.
`hold_seconds` (pip_only): the card's whole time on screen, from a street view's {view}…{/view}; else ~1.2 s.

Pauses the walk right where it is, for a connected stop-by (see
`landmarks` docstring): its own photo pops in as a small leader-line
card anchored on the marker's own on-screen position (computed from
the LOCKED camera's known, unmoving viewState -- see
`_project_lonlat_to_px`), holds, then the ending depends on whether
this waypoint already has a GENERATED attraction video (the separate
img2vdo.py/attraction_step.py pipeline stage -- `stopby["attraction_video"]`,
set by route2vdo.py):

- No attraction video: the card GROWS to fullscreen, then CUTS the
  leg into a new file (`cut_to_new_clip` closes the current one and
  opens a fresh one, mid-function -- the underlying page/deck.gl
  canvas never stops running, only the ffmpeg sink changes); that new
  file opens on the same fullscreen photo, holds, and shrinks back
  down to nothing right on the marker before the walk resumes.
- Has an attraction video (`image_display` is ignored - always
  fullscreen): `popup_image` is that video's first frame, so the clip
  cuts the moment it is fullscreen; the new file opens on
  `popup_image_after` (the video's last frame) and shrinks it the same way.

`pip_only`: for an UNCONNECTED landmark with its own photo -- the
route only passes NEAR it, so unlike a connected stop-by the walk
never actually stops there, has no attraction video, and never cuts
the leg into an extra file. The walker keeps moving along the route
for the whole pop-in/hold/fade-out beat (via `advance_frame`, the
caller's own per-frame walker-draw callback) instead of freezing --
a "look, passing this" aside, not an arrival. Returns the next
unconsumed frame index so the caller's own loop can resume exactly
where this left off.

## _play_stopby_photo_pause.img_ext

A per-call UNIQUE filename (not a fixed "stopby_preview.jpg" reused
every time this runs) -- a leg with more than one connected stop-by
otherwise has every one of them request the exact SAME URL, and the
browser's own HTTP cache happily serves back whichever photo it
fetched FIRST for every subsequent stop-by, regardless of the file on
disk having been overwritten with the next one's actual photo -- the
"duplicate image" this trigger index makes impossible. Two cards can share a frame index (a {view wait} card
ending where the next {view} starts showed the first photo under the second name), so each copy is unique.

## _play_stopby_photo_pause.pop_frames

Pop-in: card + leader line fade/ease in together at their fixed,
already-final position (no motion yet -- see the growth phase below
for that) -- mirrors the leg-opening sequence's own pop-in beat.

## _play_stopby_photo_pause.hold_png

The small card stays up for `small_hold_seconds` when the walker got here
early and is waiting for the narration to finish; only then does it grow.

## _play_stopby_photo_pause.grow_frames

Grow: card -> fullscreen, leader line fading out as it goes (there's
nothing left to "point at" once the photo covers the whole frame).
This is the LAST beat of the CURRENT clip -- cut_to_new_clip below
closes it the instant this loop ends.

## _play_stopby_photo_pause.(line 428: `await page.evaluate(`)

The leader line/dot have no further use once fullscreen -- gone
before the cut so the NEW clip never inherits a stray leftover node.

## _play_stopby_photo_pause.grown_png

Hold at fullscreen size BEFORE cutting -- the grow animation used to run
straight into the cut, leaving the photo at full size for a single frame
before vanishing; a viewer never actually got to register it fullscreen.

## _passing_card.slide

A photo-only stop-by's card (and a passed landmark's): it grows out of the pin while sliding to the free spot nearest
the middle of the frame (leg_camera._open_spot), holds, and slides back into the pin (tuning.STOPBY_PHOTO_*). No
leader line: a line that long would cross the route and the names. A street view keeps the small card with its line.

## _map_boxes

The name pills and pins as drawn, read from the map's own layers, so the photo keeps off them after a camera hop too.
