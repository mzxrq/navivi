# services/vdoprocessing/pydeckrecorder/leg_photo_card.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/leg_photo_card.py`, by the name they explain (first line numbers as of the move).

## _shrink_to_card.(line 65: `await clip.page.evaluate(`)

Leader line: a thin callout from the card's near (bottom-left)
corner down to the start marker, with a small dot at the marker
end -- an SVG overlay rather than a deck.gl layer since it needs
to track the CARD's own screen-space animation, not a map
coordinate. Added once here, then just updated in place through
the shrink/freeze/fade phases below.

## _shrink_to_card.leader_grow_frames

The line only draws in once the card has settled at its final
small size -- growing it DURING the shrink (card corner still
moving fast) read as a flickery diagonal streak, not a deliberate
callout.

## _pop_in_card.(line 197: `await clip.page.evaluate(`)

Pop in AT the small card size with the leader line already
drawn (mirrors _play_stopby_photo_pause's own card-then-
fullscreen treatment) -- then grows to fullscreen below,
instead of opening fullscreen and shrinking down.

## _end_as_pip.(line 251: `for _ in range(max(1, int(max(0.5, small_hold_s) *`)

image_display "pip": the photo stays a small card - it never
grows. It holds (at least a beat, longer if the walker is
waiting for the voice), then fades: the clip ends on the plain
map, the frame the next leg opens on (`opening_view`).

## _grow_to_fullscreen.line_alpha

Leader line fades out over the first ~2/3 of the grow so
it's gone well before the card fills the frame (a line
still pointing at a full-bleed image reads as a stray
mark, not a callout).

## _grow_to_fullscreen.(line 319: `return True`)

No fade-out, no cleanup evaluate -- the fullscreen photo
is meant to be the LAST frame this clip ever writes; the
caller ends the clip right after this returns instead of
continuing on to an outro.

## play_leg_photo_card

Shared by every one of this leg's photo beats -- the opening
departure preview (`start_popup_image`, only ever set on the trip's
very first leg), the opening destination preview
(`dest_popup_image`), and the at-arrival destination preview (see
this function's own arrival caller) -- called one after another
(never concurrently) on this leg's single page/DOM, so all three
safely reuse the same element ids; `card_key` only needs to keep
their COPIED IMAGE FILEs distinct (see pedestrian.py's own stop-by
trigger_index comment on why a shared filename risks serving the
wrong cached photo).

`marker_px`: where the card's leader line points -- defaults to the
viewport's own center (correct for the two OPENING previews, whose
camera is centered exactly on the start marker for that whole warm
phase -- see the warm_js call). The at-arrival call passes the
destination pin's own actual on-screen position instead (projected
via `_project_lonlat_to_px`), since the locked camera does NOT
recenter on it.

`grow` (default False): fullscreen photo -> shrink to a small
leader-line card -> freeze -> fade out -- used for the two OPENING
previews. True reverses the direction -- pops in AT the small card
size (leader line already drawn) -> holds -> GROWS to fullscreen ->
freeze -> fade out -- mirroring `_play_stopby_photo_pause`'s own
card-then-fullscreen treatment, so the at-arrival preview reads
consistently with every other in-route popup instead of standing
out as the only fullscreen-first one.

`cut_after` (grow only): skips the fade-out -- holds at fullscreen
for `freeze_sec` then returns immediately, leaving the fullscreen
photo as the last frame written. The caller is expected to end the
clip right there (no outro afterward) rather than write anything
more after this returns.

`hold_seconds`: overrides how long the photo is held at its final
size, replacing both the waypoint's own `freeze_seconds_raw` AND the
POPUP_MIN_DISPLAY_SECONDS floor it would otherwise be clamped to --
the at-arrival caller uses it for a hold deliberately shorter than
that floor.

Returns True if it actually played something (a caller that also
wants to skip its own post-photo steps, like the outro, checks
this instead of re-deriving "did this leg have a photo" itself).

## play_leg_photo_card.marker_px

The camera is centered exactly on the start marker for this whole phase (see warm_js in the caller), so
its on-screen position is simply the viewport's own center -- no need to reproject lon/lat to pixels.

## play_leg_photo_card.route_px

`view` (lon, lat, zoom, pitch): the camera this card is shown in; the card goes where it covers
the least of the route line (it used to sit straight above the pin, on top of the line).
