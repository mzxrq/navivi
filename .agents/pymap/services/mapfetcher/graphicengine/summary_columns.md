# services/mapfetcher/graphicengine/summary_columns.py

Notes moved out of `services/mapfetcher/graphicengine/summary_columns.py`, by the name they explain (first line numbers as of the move).

## ColumnCards._columns_spec

(label, mode, distance, duration, color) per column of the columns card: one per mode plus a Total
when there is more than one, a lone mode with its own total, or just the distance without a breakdown.
`remaining`: the Total column is what is LEFT of the trip (a leg's card), labelled remaining_label.

## ColumnCards._draw_stat_column

One column of the columns card: divider, the mode icon and the clock icon on one vertical line,
then label, distance and time sharing one left edge.

## ColumnCards._draw_stat_column.time_y

Clock icon, directly below it, centered on the time line's
height - same icon_cx, so the two icons line up vertically.

## ColumnCards._draw_stat_column.text_x

Text column: one shared left edge for every line, including
the time line - no icon glued to it here anymore.

## ColumnCards.create_summary_card_columns

Fourth summary-card template: still split into columns like
create_summary_card's own multi-column layout, colored per mode like
create_summary_card_stacked. Each mode-column is itself two columns
(the user's own sketch, refined over four rounds): a fixed-width
icon column on the left holding BOTH icons — the mode icon on top
(sized to span the label+value pair beside it) and the clock icon
below it, each horizontally centered on the SAME vertical line so
the two icons align — then a text column on the right where the
label, value and time all share one left edge (the time line is
just its own text now, no icon glued to it — that icon lives in the
icon column instead). Weights differ per line: label Regular, value
ExtraBold, time Bold (tuning.SUMMARY_CARD_LABEL_FONT_SIZE/
VALUE_FONT_SIZE size the label/value; time reuses the label size).
A single mode (or no breakdown at all) is one column, no dividers,
in plain text color; more than one mode gets one column per mode
plus a Total column, colored via _mode_accent / self.owner.engine.ui["card_text"]
— same reasoning create_summary_card's own single-vs-multi split
uses. `total_km`/`total_seconds` override the Total column (a leg's
card shows the whole trip still ahead there).

`banner_theme`: the card as one more of the overview's accent pills — accent ground,
cream content, the headline's own corner — for a frame where it sits beside the
headline and the totals chip rather than alone in a corner of the map. The per-mode
accents go with it: a blue ferry on an accent ground fights the ground.

## ColumnCards.create_summary_card_circles

Fifth summary-card template: no card behind it at all. One disc per travel mode
holding that mode's icon, and under each disc two chips, its distance and its time,
with the whole trip's own disc last. For a frame whose corners are already accent
pills (the headline, the totals chip): a sixth panel there would be one too many, and
these discs read as part of the map instead.

## ColumnCards._draw_disc_columns.ink

The disc and the chips share the card's own ground/ink pair, so the icon reads
against the disc whichever theme is on.
