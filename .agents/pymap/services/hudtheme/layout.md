# services/hudtheme/layout.py

Notes moved out of `services/hudtheme/layout.py`, by the name they explain (first line numbers as of the move).

## module

Where each themed card goes, and in which style: built-in defaults, then the theme's "layout", then the
project's HUD data: settings.hud in job_config.json (older projects: a hud.json beside it; see docs/themed-card-styles.md).

## line 53: `"title": Entry("top-left", 16, 14, scale=1.4),`

the course overview
Bigger so the figures and labels read on a phone; the modes bar sits under the (taller) totals card.

## TEXT_SOURCES

A text item may show a stop's own words instead of typed ones: `source` is which (cards.waypoint_texts); "mode_name" is
the travel mode as a tag in its color (cards.custom_card).

## _items

A banner's items, each {type, x, y, w, h} (fractions of the banner; counters also need a source), or None when
`value` is not a list. A bad item is dropped with a warning, the rest stay.

## custom_for

The user-made banners shown on "legs", "stops", "overview" or "ending", in layout order. "both" is legs and
stops; "all" is every one. `kind` (a stop's kind, model.wp_kind) drops those set for other kinds; None keeps all.

## place

Top-left corner, in video px, of a card `size` video px big on a `frame` that has `unit` video px per
artboard px. Never off the frame.

## _stored

The project's HUD data and the old hud.json it came from (None when it came from the project's settings).
job_config.json `settings.hud` wins; a project that has only a hud.json (made by an older version) still reads it.

## read

The project's HUD data (settings.hud, else an old hud.json) as {"theme", "layout"}, plus "scene" (a picture) and
"names" (the strip's labels) when set; None (the classic look) when there is none, or it names no theme.

## fingerprint

Changes whenever a themed video would look different: hud.json, any style or theme file. None when the
project is not themed.

## fingerprint.built_in

The built-in card designs and themes are hashed in the order they always were, without their addon.json, so a
fingerprint made before they became add-on folders is the same one (tests/test_hud_fingerprint.py).
