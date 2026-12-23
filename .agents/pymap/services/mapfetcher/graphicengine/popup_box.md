# services/mapfetcher/graphicengine/popup_box.py

Notes moved out of `services/mapfetcher/graphicengine/popup_box.py`, by the name they explain (first line numbers as of the move).

## _name_breaks

Where a Japanese place name may break onto two lines, two characters or more on each: the tuned points
(CARD_NAME_BREAK_BEFORE / _AFTER), else between its words; [] when neither is found.

## CardPainter.BESIDE_CARD_BASE_W

Base (card_scale=1.0) pixel width of a "beside the pin" popup card —
the single source of truth for both how render_popup_box actually
draws one and how _layout_beside_popups sizes its collision boxes
(see beside_card_footprint below). Keeping these in one place is what
keeps the two in sync — they'd previously drifted apart (280x192
actual vs. a hardcoded 190x150 layout box), which is what let
concurrently-visible cards overlap.
[NOTE] [Animation] Single source of truth for beside-card sizing so render and collision-layout geometry can't drift apart again.

## CardPainter._BESIDE_POPUP_EDGE_MARGIN

Screen-edge inset a "beside the pin" popup card is clamped to, so it
can't be placed flush against (or past) the very edge of the frame.

## CardPainter._PILL_BADGE_W

"Pill badge" style (see _render_pill_badge): a slim vertical capsule
used by the end-of-video recap instead of the big photo card, so many
can sit side by side without the lattice running out of slots at a
waypoint-heavy route (was overflowing past ~20 stops). Fixed WIDTH,
but the name is shown in full (no truncation) — its height grows with
the name's character count, so _layout_recap_cards sizes its lattice
off the longest name among the popups actually being shown, and each
individual badge is only as tall as its own (possibly shorter) name
needs.
Sized 1.4x the original drawing (34/20/46): the badges are what the recap IS, and at the
old size they read as footnotes on a 1920-wide frame. Not larger still - the lattice is
pitched for the longest NAME, and past ~1.5x a ten-character name leaves room for one row.

## CardPainter.beside_card_footprint

Returns the (total_w, total_h) footprint render_popup_box will
actually draw for a "beside the pin" card at this card_scale —
assumes a label is present (has_label=True), a safe upper-bound
estimate for collision-avoidance sizing even on the rare card with
no real label. Sized for a WORST-CASE two-line label (see
_fit_label_caption) since this is called without knowing the
actual label text — a one-line label just leaves a little extra
clearance below its card instead of the two cards ever visually
overlapping because this estimate came in short.

`is_pill_badge`: the vertical pill-badge footprint (see
_render_pill_badge) — also ignores card_scale/has_label. Pass
`pill_name_chars` (the real name's character count) for an exact
fit, or leave it out for the fallback _PILL_BADGE_NAME_CHARS
estimate (e.g. sizing ahead of knowing the real name).

## CardPainter.beside_card_footprint.target_ratio

The photo itself is full-bleed (flush to the card's left/right/
top edges, no white margin) — only a label caption, when present,
adds a strip of height below it.

## CardPainter.latin_names_along

Off: a letter per line. A one-off render turns it on for an all-Latin project, where a 30-letter name
would otherwise be taller than the frame; the badge then budgets half a line per letter.

## CardPainter.pill_badge_footprint

(w, h) of the vertical pill badge (see _render_pill_badge):
number circle + `name_chars` name lines (the full name, no
truncation — pass the real name's character count) + photo. Every
badge draws at the SAME `scale`/text size — only `name_chars`
(and so the height) differs per badge, never the text itself.
`name_chars=None` falls back to _PILL_BADGE_NAME_CHARS, a rough
estimate for a caller sizing ahead of knowing the real name.

## CardPainter._LABEL_MIN_FONT_SIZE

Minimum caption font size _fit_label_caption will shrink to before
giving up and letting a still-too-wide second line clip — matches
the floor every other font-size calc in this file already uses.

## CardPainter._fit_label_caption

Fits a popup's label caption within max_width — one line if it
already fits, otherwise two: a Japanese name breaks at a natural point
(_name_breaks), other text at a space, whichever best balances the two
line widths. Shrinks the font (down to
_LABEL_MIN_FONT_SIZE) only if the longer of the two lines still
doesn't fit even after splitting. Returns (lines, font) — `font`
may be a smaller instance than the one passed in.

## CardPainter.slide_to_card

The "map" overview's pop-up: the photo for map_photo_seconds of being shown, then it slides
left and the stop's leg card (data["leg_card_bgr"], map_style.attach_leg_cards) slides in after it.
Counts the frames each stop's card has been drawn (one draw per frame).

## CardPainter._caption_block

(gap above, height of) the label caption strip under the photo.

"cover" (settings/job_config image_display: "cover") — the photo fills the entire card with no separate
caption strip below it; the label overlays the photo itself instead (see render_popup_box), so it adds
no extra height here.

## CardPainter.popup_card_geometry

Returns (box_x, box_y, total_w, total_h) for the exact card
render_popup_box would draw for this popup_info — the single
source of truth for where/how big that card is, so anything else
that needs to start from (or match) it — e.g. the fullscreen
scale-up transition — can't drift out of sync with what's actually
on screen. Pure geometry, no image I/O, so it's cheap to call
ahead of the real draw.

The photo is always full-bleed within the card — flush to its
left/right/top edges with no white margin around it. A label
caption, when shown (and not the overlaid "cover" style), adds a
white strip of height below the photo instead.

## CardPainter.popup_card_geometry.(line 325: `font_scale *= float(CardStyle.from_popup(popup_inf`)

Caller override (e.g. the overview intro's preview cards, which
want a larger photo via card_scale but NOT a proportionally
larger caption) — defaults to 1.0, a no-op, for every ordinary
popup.

## CardPainter._fade_to_base

Blends `frame` back toward `base_frame` by `alpha` (0-1) — the
shared "fade the whole composited card result as one unit"
behavior render_popup_box uses both for its line_only early-return
and its own final return. Only called when alpha < 1.0.

## CardPainter._cover_fit

The photo scaled to fill the card's 16:9 box and cropped to it.

Cover-fit (scale to fill the 16:9 box, then crop the
overflow) rather than contain-fit — a contain-fit
letterboxes any photo that isn't already 16:9, which
reads as a solid bar of empty space above/below the
photo. Cropping the overflow instead keeps the card
fully filled at the cost of trimming the photo's edges,
matching the "no black bar" look most photo cards use.

## CardPainter._cover_fit.fit_w

Rounded UP (never to nearest, never floored): rounding a
cover-fit's scaled size DOWN can undershoot the target box
by a pixel, leaving a thin sliver of whatever is behind
the photo (the card's own white background) visible along
its cropped edge instead of photo all the way to the edge.

## CardPainter._card_label_font.(line 394: `font_scale *= float(CardStyle.from_popup(popup_inf`)

Must match popup_card_geometry's own font_scale exactly
(that's what text_block_h/total_h were sized against) —
see its own comment on label_font_scale.

## CardPainter._card_label_font.cover_scrim_h

Sized off the FIXED 1:4 scrim zone (ph // 5 — same
formula the scrim itself uses below), not off
font_size*multiplier — a flat multiplier ignored how
big the photo/card actually was, so a short label on
a small card could render far larger than its
reserved text zone could actually hold (clipping
into/past the photo instead of the intended bold-
but-contained title-card look).

## CardPainter._card_label_font.(line 414: `return self.engine._card_font(self.engine.FONT_CAN`)

Regular, not bold — LINE Seed JP's regular weight reads
clearly enough at this size (unlike the old Kosugi Maru
default this used to be bumped to bold for), and matches
the smaller, lighter caption look under the photo.

## CardPainter._card_body_canvas.border_color

Border color is stored BGR (like every other color in
job_config.json's settings) — reversed here since this
canvas is later converted RGBA->BGR as a whole, the same
convention cards.py's mode_accent uses. Defaults to the
global card_border_color, but a caller can pass
"border_color" (e.g. matching this popup's own pin
color) so the card visually ties back to its pin — used
by the recap and flow-through cards, where several
differently-colored pins can be on screen at once.
Computed BEFORE the shadow below so the shadow can tint
to this same color instead of a flat neutral black.
`or` (not just a .get default) — a caller can legitimately
pass "border_color": None (e.g. a not-yet-"arrived" pin's
own color resolves to None — see PinPainter.color),
and a plain dict .get(key, default) only falls back to
the default when the KEY is absent, not when it's present
with value None.

## CardPainter._card_body_canvas.shadow_box

A softer, more pronounced "elevated card" shadow — wider
blur radius and padding, and offset further down than up
(light-from-above cue) so the card reads as genuinely
floating above the map rather than merely outlined
against it. Tinted to the card's own border color
(low alpha) rather than plain black, so the shadow
visually ties back to the same color as the border/pin
instead of reading as a generic drop-shadow.

## CardPainter._card_body_canvas.shadow_rgba

Neutral black for the cover style specifically — no
border to tie a colored shadow back to, and a colored
glow around an otherwise borderless full-bleed photo
read as a border that was never actually removed.

## CardPainter._card_body_canvas.card_box

PIL's rectangle coordinates are INCLUSIVE of the second
point, so [box_x, ..., box_x + total_w, ...] actually
fills total_w + 1 columns (and total_h + 1 rows) - one
pixel wider/taller than the photo below, which uses the
same -1 the mask does. That extra column/row of white
card showed as a thin white line along the photo's right
(and bottom) edge, since the photo never reached it.

## CardPainter._photo_mask

Transparent everywhere but the rounded photo shape.

The mask used to start fully opaque (255), so drawing the rounded rectangle in 255 changed nothing and
the photo was pasted square over the card's rounded top corners. Photo is full-bleed (flush to the card's
left/right/top edges, no white margin) — its mask uses the SAME corner radius as the outer card so the
photo's own rounded corners line up with the card's. With the name printed under it, the photo's bottom
edge meets that white caption area, so only its top is rounded.

## CardPainter._draw_cover_label

Overlaid in the top-left corner, directly on the photo — a dark gradient scrim (fading out
top-to-bottom, not a solid box) sits behind the text just to keep it legible over any part of
the image, rather than covering the photo with an opaque caption strip the way the default
style does below it.

The scrim zone is a FIXED 1:4 ratio of the photo's own height (not sized off the text
content) — text : picture — so the split stays consistent across cards regardless of how
much label text there is, and the text itself sits vertically CENTERED within that zone
(equal top/bottom margin) rather than pinned to its own top edge, for a symmetric, balanced look.

## CardPainter._draw_cover_label.(line 535: `scrim.putalpha(ImageChops.multiply(`)

clipped to the photo's rounded corners, so the dark
gradient does not square them off again

## CardPainter._draw_card_badge

The pin's own number (or S / E / +1) in its colour on the card's top-left corner, so a card that is too small
to carry its name can still be matched to its pin. `badge` = (text, BGR colour).

## CardPainter._draw_spot_label

The spotlight card's name: centred over a dark band at the foot of the photo (fading in above it).
`grown` (0..1) scales the band's room with the text, which grows with the photo as one piece.
`blur` (px) also blurs the photo under the band, and the text then sits low, placed by its ink.

## CardPainter._draw_photo_card.(line 648: `rx0, ry0 = max(0, box_x - 50), max(0, box_y - 48)`)

Composited on the card's own patch (the shadow's reach below), not the whole frame: a full-frame
canvas and two full-frame conversions per card per frame made each card cost ~28 ms.

## CardPainter._draw_photo_card.(line 672: `if has_label:`)

No colored outline on any popup card — the photo is
full-bleed against the card's rounded edges, so a drawn
border would frame it like the old pip card instead of
reading as a clean, borderless photo card. (A stroke
outline was tried here — it didn't follow the photo's
own rounded corners cleanly, leaving a square-cornered
notch at the top instead of tracing the curve.)

## CardPainter._draw_photo_card.(line 689: `label_lines, label_font = self._fit_label_caption(`)

Wraps to a second line (or shrinks the font, as a last
resort) rather than letting a long place name/address
run past the card's own edges — see _fit_label_caption.

## CardPainter._render_popup_box

`alpha` (0-1) fades the whole card — image, caption, leader
line, shadow — as one unit by blending the fully-composited result
back with `target_frame`, rather than needing every drawn piece to
carry its own opacity.

`line_only`/`skip_line` split the leader line from the card box
itself, for callers that draw several cards on one frame at once
(e.g. the end-of-video recap): drawing each card's line+box
together, one popup at a time, lets a LATER popup's line cross
over and render on top of an EARLIER popup's already-drawn card —
since each render_popup_box call composites onto whatever's
already on the frame. Calling with `line_only=True` for every
popup first (drawing just the lines, cheaply — no image I/O),
then `skip_line=True` for every popup afterward (drawing just the
cards on top), guarantees every line sits behind every card
regardless of draw order.

## _painted

The finished patch of each photo card, with what it was painted from. Painting one costs ~10 ms (two blurs), and most
frames of an overview show the same cards on the same map. The patch already holds the map, so it is only right while
the map under it is unchanged: that is compared byte for byte. The photo is a weak reference, so the image cache still
decides how many full-size photos stay in memory; a sliding photo is a new array each frame and never matches. A new
input to `_draw_photo_card` has to go into `spec`, and into `tests/test_popup_box_kept.py`.
