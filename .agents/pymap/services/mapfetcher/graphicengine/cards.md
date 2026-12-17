# services/mapfetcher/graphicengine/cards.py

Notes moved out of `services/mapfetcher/graphicengine/cards.py`, by the name they explain (first line numbers as of the move).

## _NESTED_LABEL_KEYS

The card-relevant labels (mode names, "distance"/"total", the taskbar
card's title) are a subset of tuning.LABELS_JA — the single combined
assets/config/labels_ja.json every on-video Japanese string lives in
(also used directly by render_step.py/overview.py/outrocard.py for their
own waypoint_fallback/start_prefix/stop_prefix keys).

## _NESTED_LABEL_KEYS

The only two keys that are themselves dicts (mode -> label) — every other
key is a flat string, so a shallow "override replaces the whole value"
merge would let a project's settings.summary_card_labels override ONE
mode's name/duration label but silently drop every other mode's, unless
those two are merged one level deeper instead.

## _CARD_BG_COLOR

Light-theme palette, kept for callers outside the engine; card methods
read the active theme from self.ui (tuning.UI_THEMES).

## merge_summary_card_labels

Merges a job_config.json settings.summary_card_labels override (any
subset of keys, including a partial mode_name/mode_duration_label) over
the current project's language catalog (services/video_text.py) —
never mutates either input.

## _blend_card

Alpha-blends `card_bgra` onto `out` at (x0, y0) in place: the card's own per-pixel alpha channel
together with the caller-supplied fade-in/out `alpha`, so the card can both have soft edges and fade as a whole.

## SummaryCards._draw_stat_group

One stat group in the "icon on the left, label/value stacked to
its right" style (matches the reference walking-time/distance pill
card): the icon sits centered on the vertical midline of its two
text lines, rather than the icon+label sharing a row with the value
centered separately underneath. Returns the group's total width so
callers can lay out multiple groups left-to-right.

## SummaryCards._mode_duration_label

Every summary-card display string (mode names, "distance"/"total"
labels, the taskbar card's title) lives in assets/config/labels_ja.json
by default, layered with this project's own job_config.json
settings.summary_card_labels override (see self.engine.summary_card_labels,
set in GraphicsEngineBase.__init__) — instance methods, not static, so
they can actually see that per-project override.

## SummaryCards._mode_accent

Same color the route line itself uses for this mode
(MODE_COLORS), pre-reversed so it comes out correct after the
canvas-wide BGR swap at the end — ties each mode's stat
column/row back to its own line color on the map instead of
every one sharing one generic accent. "total" isn't a real
travel mode with a line color of its own, so it always gets the
same neutral dark color instead (self.engine.ui["card_text"]) — never one
of the vivid per-mode accents, so it can't end up looking like
whichever mode happens to also be that hue (walking's blue, say).

## SummaryCards._add_card_shadow

Wraps a finished card canvas in the same soft, color-tinted
"elevated card" drop shadow every popup card already gets (see
popup_box.py's render_popup_box) — the summary card was the one
card in the whole video with no shadow of its own, so next to a
popup card on screen it read as pasted flat rather than floating
above the map the same way. Grows the canvas by the shadow's own
padding (matching popup_box's blur radius/offset, scaled to this
card's own 2x supersampling) rather than shadowing in place, so
the blur has room to fall off past the card's edge instead of
being clipped by the original canvas bounds.

## SummaryCards._summary_columns.(line 209: `if not mode_breakdown or len(mode_breakdown) > 1:`)

A single mode's own column already IS the total (same distance,
same time) — appending "Total" too would just repeat it. Only
add it when there's more than one mode to actually total up, or
none at all (nothing else to show).

## SummaryCards._summary_pill

The single-mode card: a light, fully-rounded "pill" — icon on the left of each stat, its
label/value stacked to the right. Returns (canvas, corner radius px).

## SummaryCards._summary_pill.font_label

Bold, not regular — Noto Sans's regular weight read as too
thin for this small a caption; size/color still separate it
from the (also bold) value below it.

## SummaryCards._summary_pill.(line 240: `margin_x, margin_y = 34 * scale, 22 * scale`)

Margin around the content — was a fixed 560x150 box regardless
of how little a 2-tile pill actually needs, reading as mostly
empty padding. Sized to the content instead, with just enough
margin to keep the rounded corners/border from crowding it.

## SummaryCards._summary_pill.probe_draw

Measured on a throwaway canvas (real canvas doesn't exist yet
— its size depends on this measurement) so the whole row can
be centered once the actual card is created at content size.

## SummaryCards._summary_modes

The multi-mode card: the same light "residential" theme as the single-mode pill (white glass, dark
text, thin neutral border); only the layout (one column per mode) differs. Returns (canvas, corner radius px).

## SummaryCards._summary_modes.font_label

Mode header ("Draw"/"Walking"/"Driving"/"Total") is Regular —
LINE Seed JP's regular weight reads fine at this size, unlike
the old Kosugi Maru default this comment used to justify Bold
for. Kept bold for the per-column time caption below it
(font_label_time) and the big distance value, so those two
still stand out from the plain mode name above them.

## SummaryCards._summary_modes.num_columns

Card width used to be a fixed 560px split evenly across
however many columns there were — fine for 2-3 columns, but a
4+ column trip (e.g. Draw/Walking/Driving/Total) squeezed each
column well below what its own value/time text actually
needed, so neighboring columns' text ran together with no gap
between them. Size each column to fit its own widest line
instead (same content-driven approach the single-mode pill
card above already uses), then every column gets the same
width — the widest one's — so the divider lines still land
evenly.

## SummaryCards._summary_modes.label_gap

label_gap was 6*scale — the icon and the mode label ("Draw",
"Walking", ...) sat almost touching with no visible breathing
room, unlike the single-mode pill card's own label/value gap
(line_gap = 12*scale) above. Matched to that same spacing.

## SummaryCards._summary_modes.icon_top_rel

The icon/label/value/time stack used to anchor near the top
(icon_cy fixed at 32*scale) regardless of the card's actual
height, leaving the value and time rows crowded near the top
border with a lot of unused space below them. Center the
whole stack in the card instead, so it has even breathing
room from both the top and bottom borders. Mirrors the same
relative offsets the per-column drawing below uses, just
measured from icon_cy = 0 first to find where icon_cy should
actually land.

## SummaryCards.create_summary_card

A dark glass stat card for the end of the overview video: one
column per travel mode actually used (icon, distance, time), plus a
final Total column. A single-mode trip only shows Total, since one
mode column would just repeat it.

## SummaryCards.create_summary_card.border_rgba

BGR, like every other color in job_config.json's settings —
reversed here since the canvas is RGBA->BGR swapped as a
whole at the end (see _mode_accent's own comment).

## SummaryCards.create_summary_card.(line 488: `if len(columns) == 1:`)

A single mode gets a light, fully-rounded "pill" card — icon on
the left of each stat, its label/value stacked to the right —
matching the reference walking-time/distance design. Multi-mode
trips keep the denser dark glass card with one column per mode,
since that layout (mode header + big number + small time row)
doesn't fit the pill style once there's more than one stat pair.

## SummaryCards.create_summary_card.canvas

Same elevated-card shadow every popup card gets — see
_add_card_shadow's own comment on why the summary card was
missing one. Grows the canvas, so w/h are recomputed from its
new size before the final downscale.

## SummaryCards._stacked_blocks

(blocks of (icon drawer, text, color) rows, the gap between blocks) of the stacked card.

A single-mode trip (or no mode_breakdown at all) is two rows: a walking figure beside the total
distance, a clock beside the total duration; more than one mode gets a block per mode plus a Total block.

## SummaryCards.create_summary_card_stacked

Third summary-card template: the user's own sketch — stacked
rows, each just an icon and a number, no captions explaining what
each one is (create_summary_card's pill/column and
create_summary_card_taskbar's notification flyout both spell that
out with a label; this one assumes the viewer already knows).

A single-mode trip (or no mode_breakdown at all) is two rows: a
walking figure beside the total distance, a clock beside the total
duration, both in plain text color — that single mode already IS
the total, same reasoning create_summary_card's own single-column
pill uses. More than one mode gets a "route mode" block per mode
(distance row, then duration row, each colored in that mode's own
route-line accent — see _mode_accent) plus a Total block in
self.engine.ui["card_text"], the same color language create_summary_card's
multi-column layout already uses, just as rows instead of columns.

## SummaryCards.create_summary_card_stacked.(line 584: `blocks, block_gap = self._stacked_blocks(`)

blocks: a list of rows, each (icon_fn, text, color); the
(slightly larger) gap between blocks can be told apart from the
(smaller) gap between a mode's own distance/time rows.

## SummaryCards.render_summary_card

Shared dispatch point for every summary-card call site: picks
create_summary_card (the original wide pill/column card), the
narrow notification-flyout create_summary_card_taskbar, the
minimal two-row create_summary_card_stacked (icon + number, no
labels), or create_summary_card_columns (columns again, colored per
mode, but a tall icon spanning the label+value inside each one —
the user's own sketch), based on self.engine.summary_card_style, which
GraphicsEngine sets from job_config.json's settings.summary_card_style
(default "glass" — see tuning.DEFAULT_SUMMARY_CARD_STYLE). Call
sites should use this instead of calling any create_summary_card*
method directly, so a project can opt into a different template
without every call site needing its own if/else.

## SummaryCards._render_summary_card_style.(line 670: `kwargs.pop("title", None)`)

create_summary_card (the pill/column style) has no concept of a
custom header title — a caller passing `title` (e.g. a per-leg
"{from} → {to}" route line) only meant it for the taskbar
template; silently drop it here rather than raising a
TypeError for an unexpected keyword.

## SummaryCards.composite_card_on_frame

`margin_y` (default: `margin`) is the gap to the top/bottom edge, which may be negative
to cancel the card image's own transparent padding.

## SummaryCards.composite_card_on_frame.(line 708: `y += int(slide_offset_y)`)

Positive slide_offset_y pushes the card DOWN below its resting
spot — animating this from a large value down to 0 (and back up
on exit) is the "pop up from the bottom" entrance/exit, without
needing a separate drawing path: it's the exact same composite,
just offset, so the fade above still applies identically.

## SummaryCards.composite_card_on_frame.src_y0

A slid-down card can partially (or fully) fall below the frame
— clip the blend region to what's actually still on-screen
rather than letting a negative-height/out-of-bounds slice
silently no-op or raise.
