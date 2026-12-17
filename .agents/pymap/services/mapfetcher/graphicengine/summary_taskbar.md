# services/mapfetcher/graphicengine/summary_taskbar.py

Notes moved out of `services/mapfetcher/graphicengine/summary_taskbar.py`, by the name they explain (first line numbers as of the move).

## TaskbarCard.create_summary_card_taskbar

Second summary-card template: a narrow vertical list styled like
a Windows taskbar/notification flyout (icon-badge header row, then
one label+value row per travel mode, ending in a Total row) rather
than create_summary_card's wide horizontal pill/column layout.
Sibling to create_summary_card, not a replacement for it — pick
between the two via GraphicsEngine.summary_card_style (see
tuning.DEFAULT_SUMMARY_CARD_STYLE / job_config.json's
settings.summary_card_style) through render_summary_card, the
shared dispatch point every call site should use instead of
calling either template directly.

Width is measured from the actual longest row (label + value text)
rather than a fixed card_width — a fixed width let a long value
string ("10.7 km · 3 hr 35 min") run past the card edge or
collide with its own row's label/icon on the left.

`title` overrides the default "taskbar_card_title" header text
(e.g. a per-leg "{from} → {to}" route line instead of the trip-
wide "旅の概要") — truncated with an ellipsis past
`max_title_width` px so an unusually long pair of place names
can't blow the whole card out to an awkward width.

## TaskbarCard.create_summary_card_taskbar.rows

Same "skip the redundant Total column for a single mode" rule as
create_summary_card — a lone mode's own row already IS the total.

## TaskbarCard.create_summary_card_taskbar.bg_color

Light "white glass" flyout — same family as create_summary_card's
own light palette (this project's actual card theme) rather than
the dark mica look this template first shipped with.

## TaskbarCard.create_summary_card_taskbar.font_label

Bold, not regular — same reasoning as create_summary_card's own
font_label (see its comment): a mode label drawn in its own
accent color (rather than plain text-color gray) needs the extra
weight to stay legible against the card's light background,
especially for a pale accent like the walking mode's yellow.

## TaskbarCard.create_summary_card_taskbar.label_value_gap

Minimum breathing room between a row's label (left) and its value
(right) — without this floor, a wide value could still be laid
out flush against a barely-clipped label at the card's own
measured minimum width.

## TaskbarCard._draw_taskbar_header.accent

BGR, like every other color in job_config.json's settings — reversed here since the canvas is
RGBA->BGR swapped as a whole at the end (same convention create_summary_card uses).

## TaskbarCard._draw_taskbar_rows.(line 184: `draw.text(`)

Label text now shares its row's own accent color (same one
the icon and the route line for that mode use) rather than
a flat gray — a row's label previously didn't visually tie
back to its icon/line color at all, only the value did (and
only for the total row).
