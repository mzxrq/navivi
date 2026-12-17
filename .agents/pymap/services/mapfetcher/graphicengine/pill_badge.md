# services/mapfetcher/graphicengine/pill_badge.py

Notes moved out of `services/mapfetcher/graphicengine/pill_badge.py`, by the name they explain (first line numbers as of the move).

## _paste_pill_photo

The photo bleeding edge-to-edge at the bottom of the pill, clipped to the pill's OWN outline — square at
the top where it meets the name, rounded at the bottom to match the capsule's own corner.

## render_pill_badge

Draws the "pill badge" style used by the end-of-video recap: a
slim VERTICAL capsule, top to bottom — number badge, place name
(one character per line), then the photo bleeding edge-to-edge and
clipped flush to the capsule's own rounded bottom corner (not a
separate inset thumbnail). Narrow enough that many can sit side by
side in the recap's lattice without the capacity wall a full photo
card hits past ~20 waypoints. `popup_info["pill_scale"]` (1.0 for
every badge today) scales the name font and line pitch along with
the capsule itself — total_w/total_h already reflect it (see
pill_badge_footprint), so only the two pieces sized off the fixed
constants directly (font, line pitch) need it applied here too.

## render_pill_badge.order_text

"badge_label" is the glyph its own pin shows — "S"/"E"/"+1"/the
visit number (see overview.py) — so the badge and the pin agree;
"order" is the fallback for a caller that sets no label.

## render_pill_badge.name

2. place name, one character per line, under the number, shown
in FULL (no truncation) — total_h was already sized for this
exact name's length (see popup_card_geometry's is_pill_badge
branch / pill_badge_footprint).
