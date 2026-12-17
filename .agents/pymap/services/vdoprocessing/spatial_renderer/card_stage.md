# services/vdoprocessing/spatial_renderer/card_stage.py

Notes moved out of `services/vdoprocessing/spatial_renderer/card_stage.py`, by the name they explain (first line numbers as of the move).

## CardStage._RECAP_LEADER_WIDTH

Leader lines in the recap are drawn thicker than the default 2px — a
hairline is easy to lose against a busy map with this many cards up.

## CardStage.plain_recap_plate

The map the recap's badges sit on: the tiles faded back toward white, with the route
drawn on top at full strength. The recap is a page of badges, not a map to read — faded,
the tiles' greys and place names drop away and a badge can sit against its own stop
without burying anything that mattered, while the route it is a recap OF still carries.

Built from the background BEFORE the route goes on, rather than fading the finished
plate: fading that took the route with it, and holding a band around the route out of
the fade just restored a ribbon of unfaded sea around it.

## CardStage.plain_recap_plate.(line 52: `self.layout.graphics.draw.draw_path(plain, [(int(p`)

Plain (x, y) tuples: draw_path's own _mode_segments tests each point for
truthiness, which a numpy row raises on.

## CardStage._render_recap_frame

End-of-video recap: every waypoint with a photo gets its popup
card, each with a leader line back to its own pin — start and end
(see pins.draw's "S"/"E" pins) treated the same as every other
waypoint, no special fixed corner or enlarged card. Replaces just
showing the LAST waypoint's card alone in a fixed HUD corner
through the whole summary.

Purely a draw pass: where each card sits, how big it is and what
color its line is were all decided once by _layout_recap_cards,
which the caller runs over the WHOLE set before the first frame.

`group_popups` (a caller-chosen subset — see
_render_recap_and_summary's progressive reveal) restricts which
popups get a CARD drawn this frame; `active_popups` below still
draws EVERY pin regardless, so the whole route's stops stay
visible even before their own card has appeared.

## CardStage._render_recap_frame.(line 99: `LeaderStyle.stamp(hud_popup, draw_leader_line=not `)

A near-pin cluster shares one leader line (see
_layout_recap_cards) — every member but the cluster's own
representative is marked "suppress_leader_line" there.

## CardStage._render_recap_frame.line_color

By recap time every waypoint has "arrived", which collapses
pins.label_and_color down to two flat colors (one shared by
every numbered stop, one by every stop-by landmark), so
matching each line to its own pin's color would leave most
of them identical. _layout_recap_cards hands out a distinct
palette color per card instead, which is
what makes an individual line followable back to its card.

## CardStage._render_recap_frame.(line 119: `if not CardStyle.from_popup(ap).is_pill_badge:`)

Override the card's own border_color (set once, early in
render_overview's setup, back when no waypoint had "arrived"
yet — see pins.color) with this SAME color the line uses, so
each card visually matches the line leading to it. NOT for a
pill badge: border_color is the colour of its number circle,
and the walk already showed that badge — in its own pin's
colour — long before the recap, so recolouring it here makes
the same badge change colour as the recap opens. Its line
still gets the palette colour, which is what has to be
distinct.

## CardStage._render_recap_frame.(line 134: `for hud_popup in hud_popups:`)

Three passes — every line, then every pin, then every card —
rather than each card's line+box together in one pass per
popup: with several cards on screen at once, a later popup's
line drawn together with its own card would otherwise land on
top of an earlier popup's already-drawn card (or pin) whenever
it happened to cross it. This guarantees every line sits behind
every pin AND every card, regardless of draw order — the pins
are already baked into `recap_frame` from the main animation
loop, so without redrawing them here on top of the lines, a
line whose path crosses near a DIFFERENT waypoint's pin would
visually run right through/over it.

## CardStage._POPUP_FADE_SECONDS

Target fade in/out duration for a popup, in seconds — kept within a
1-3s window so it reads as a deliberate soft transition rather than
either an abrupt snap or a slow dissolve. Still capped per-popup (see
_make_baked_popup) to at most 25% of that popup's OWN display time on
each end (was 40% — for a short leg, fading in and out ate up to 80%
of its total display time, leaving the card looking half-transparent
for most of a quick, closely-spaced-waypoint stretch), so a short leg
still gets a solid, mostly-opaque hold rather than being dominated by
the fade.

## CardStage._make_baked_popup

A baked_popups entry: `popup` is the waypoint dict itself (later
copied and handed to render_popup_box); the rest is bookkeeping for
_composite_baked_popups. `total_frames` is fixed at creation and,
together with `fade_frames`, defines the fade envelope (see
_popup_fade_alpha); `frames_left` counts down as it's actually
shown.

## CardStage._make_baked_popup.floor

Floored at POPUP_MIN_DISPLAY_SECONDS: this is the single point
every popup's display duration passes through on its way to
frames, so enforcing the minimum here covers every caller.
`min_display_seconds`: an explicit override for a caller that
deliberately wants a shorter floor than the global default (e.g.
a stop-by batch card, tuning.STOPBY_BATCH_SECONDS - several of
these play back to back, so the usual "long enough to read one
name" floor stacks into a much longer freeze than intended; see
_play_stopby_batch). Falls back to POPUP_MIN_DISPLAY_SECONDS.
`min_hold_seconds`: fully shown at least this long between its
fades - for a card that stays up while the walker moves on
(tuning.OVERVIEW_POPUP_MIN_HOLD_SECONDS). Not for a card played
over a frozen map: that would lengthen the freeze itself.

## CardStage._popup_fade_frames

The `fade_frames` window (in frames) for a baked popup: the
explicit value set at creation (see _make_baked_popup) when
present, else a default of 1/5 of its total display duration —
shared by _popup_fade_alpha and _popup_slide_offset_y, which both
ramp their own envelope over exactly this same window so the fade
and the slide finish together.

## CardStage._popup_fade_alpha

Fade envelope (0-1) for a baked popup at its current countdown
position — ramps up over its first `fade_frames` and back down
over its last, full opacity in between.

## CardStage._POPUP_ENTER_SCALE

A card grows from this fraction of its size as it fades in (and shrinks
back toward it as it fades out), about its centre - a soft pop rather
than a flat cross-fade.

## CardStage._popup_enter_scale

Size factor for a baked popup's card at its current countdown
position: ease-out cubic from _POPUP_ENTER_SCALE to 1 over its fade-in,
back down over its fade-out, 1 in between.

## CardStage._POPUP_SLIDE_DISTANCE_PX

How far below its final resting spot a popup card starts before
sliding up into place (and how far it slides back down when it's
dismissed), in pixels — a fixed distance (not proportional to card
size) so the slide reads the same regardless of how big any
particular card is.

## CardStage._popup_slide_offset_y

Downward Y offset (pixels) for a baked popup's card at its
current position in its lifecycle: eases DOWN from
_POPUP_SLIDE_DISTANCE_PX to 0 while entering (so it slides UP into
its real spot as it fades in), sits at exactly 0 for the rest of
its display, then eases back UP from 0 to
_POPUP_SLIDE_DISTANCE_PX while leaving (so it slides back DOWN —
"archived" away — as it fades out), over the same `fade_frames`
window _popup_fade_alpha ramps opacity over on each end, so each
slide finishes right as its matching fade does. Ease-out cubic on
both ends — no overshoot, just a smooth glide, not a bounce.

## CardStage._active_card_boxes

The on-screen rectangles of every baked popup that currently has
a leader-lined card placed — for handing to a layout call that is
only positioning ONE new card (see overview_animation.py's
trigger-time placement).

Without this, a card laid out on its own has an empty `placed`
list and so happily lands exactly where an already-visible card
sits: two waypoints close together on the same side of the frame
seed their search from nearly the same point and both get clamped
into the same corner, and since a freshly placed card is then
pinned there for tuning.POPUP_POSITION_LOCK_SECONDS, the
per-frame full layout in _composite_baked_popups cannot pull
them apart either — they simply sit stacked on top of each other
for the whole lock window.

## CardStage._composite_baked_popups

Draws every currently-active popup (flow-through or lingering
frozen) onto `frame` for this one frame, fading each in/out per
_popup_fade_alpha, and returns (frame, survivors) — the entries
whose countdown hasn't run out and haven't given up waiting.

Flow-through cards (no freeze_frame) are capped to
MAX_CONCURRENT_FLOW_POPUPS competing for layout space at once —
oldest-triggered first, and already-visible ones keep priority
over any new arrival so a shown popup is never evicted early — see
_layout_beside_popups for how each one's position is found. Frozen
ones always draw, in their fixed HUD corner, uncapped.

Leader-lined (beside_box) cards are drawn line-first, then every
already-triggered pin in `active_popups` is redrawn on top, then
the cards themselves — same three-pass ordering as the recap and
the per-leg intro — so a card's own leader line (or one it merely
crosses on its way to a differently-placed pin) never renders on
top of any pin. `active_popups` is optional only so callers that
never have leader-lined cards (none currently) don't need to pass
it; every real caller does.

## CardStage._composite_baked_popups.(line 354: `if any_leader_line:`)

Pins were already drawn once this frame, before this function
ran (see overview_animation.py) — only worth redrawing them here
(on top of the line(s) just drawn above) when there's actually a
leader line that could have crossed one; skip the redundant
redraw on every other frame.

## CardStage._composite_baked_popups.(line 374: `if drawn:`)

A popup's countdown only ticks while it's actually being
shown — one sitting out this frame (no free spot/no
concurrency slot) doesn't burn its display time invisibly
and get cut short once it does get a slot.

## CardStage._composite_baked_popups.(line 381: `if bp["frames_left"] > 0:`)

Every waypoint the traveler actually reached must eventually
be shown: a popup only leaves the survivors list once it has
been displayed for its own full duration (frames_left only
decrements while drawn, so a still-waiting popup can't run out).

## CardStage._composite_layout_flowing.(line 415: `card_w, card_h = self.layout.graphics.cards.beside`)

Room for the biggest card drawn (a "map" overview's stop card is OVERVIEW_MAP_CARD_SCALE), not the
default size: a spot clear of the route for a small card was covered by the big one.

## CardStage._composite_hud_popup.(line 448: `if not known(CardSpot.from_popup(hud_popup).beside`)

Slide-up: a leader-lined card eases up into its real spot
from slightly below as it fades in, rather than just fading
in place — see _popup_slide_offset_y. Only for leader-lined
(beside_box) cards; a fixed-HUD-corner freeze_frame card has
no "below its real spot" that would read as a slide. NOT for
a card that stays (stay_box, the walk's own): it is wired to
its pin by a leader line that would have to sweep along with
it, and a line swinging into place every time the walker
passes a stop is the one thing on this map that should hold
still. Those cards simply fade in where they belong.

## CardStage._HIGHLIGHT_TIGHT_WIDTH_M

Bounds for the highlight's close-up: a plain fixed ~300m-across crop
(this used to be the ONLY option) is the tightest the search may go;
roughly 4x that across is the widest it'll pull back to in order to
keep the route through the point in shot. Anything wider than that
stops reading as a "close-up" at all.

## CardStage._fetch_highlight_image

Fetches a fresh, higher-zoom map image centered on one lat/lng
for the end-of-video "zoom into this place" highlight — framed by
choose_route_focus_view so the shot shows as much of the route
running through this point as it can, rather than a fixed ~300m
crop that happens to catch the line or happens to cut it off
depending on where the point sits relative to it.

Returns (path, extent) so the caller can still project the same
lat/lng onto this new image's pixels (for the marker/popup), or
None (rather than raising) on any failure — a tile-download hiccup
here shouldn't take down a render that's otherwise already
finished.
