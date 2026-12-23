# services/hudtheme/cards.py

Notes moved out of `services/hudtheme/cards.py`, by the name they explain (first line numbers as of the move).

## module

What each themed card shows, handed to its style file (styles.py; the built-in ones are in addons/builtin/default-cards/).

Names are the user's own text: the templates escape them. Theme files are ours and go in as they are (Markup).

## totals_card

The whole route's distance and time, or (on a leg) what is left of them. `leg`: the leg video's top-right
banner, this leg's own numbers, without the picture. `most`: the (km, seconds) a counting-down card starts
at. `photo`: model.photo_scene() of the place ahead, the picture of what is left. `mode`: the leg's travel mode.

## strip_card

The whole route as a schematic. The progress along it is drawn over this picture, frame by frame (see
model.strip_x). Each segment's `start` and `end` are its share (0..1) of the strip's line. `walked`: the picture
with the route travelled, for a style with data-walked; `bare`: without its ferry (etc.) pictures.

## next_card

The place coming up, its circle coloured as its map pin. A stop-by not connected to the route is
announced as an extra sight instead of the next stop. A stop-by's card does not name the place before.
`left` and `left_glyph` always hold the place before, for a theme that wants it on a stop-by's card too (Seigaiha).

## place_card

An attraction clip's place name, top left: the next-stop card's little brother, the stop's number in its
pin color.

## leg_rail_card

One leg: the stop left behind, the one ahead, the stop-bys between, and the traveller `share` of the way.
`layer`: a style with a data-rail line draws the "bar", the "walked" part of it and the "walker" apart, so the
video can move them without drawing them again.

## waypoint_texts

A stop's words for text items (layout.TEXT_SOURCES): its name and its scripts, with the {cue} tags taken out.
`before`: the stop the walker came from, whose name is "recent_place".

## custom_card

A user-made banner (layout.Entry with items). `values`: "glyph" (the stop number), "kind" (the stop's kind, model.wp_kind), "mode", "photo" (a
model.photo_scene), "counters" ({source: text}) and "texts" (waypoint_texts); an item whose value is missing is left out.

## look
The project's card look (`settings.hud.cards`) is read once by `load_theme(..., look=hud.get("cards"))` into `theme["look"]`. `_card` draws the boxed kinds (`look.BOXED`) with `_in_look(theme)`: `look.themed` colors plus `paper` (modes card), `soft` (previous stop) and `line` (strokes on the icon discs) so they read on the new card; Glass adds an alpha byte (`EB`, 92%) to the panel. `Card.look_class` (`look-solid corners-rounded`, `""` for plain Bold) goes on the page `<body>` in `render.render_cards`; `look.LOOK_CSS` (a Python constant, because the design folders are hashed into the leg fingerprint and must not change) is inserted by `render._new_page` after the cards' own CSS when any card has a class; it turns the classes into the look (a transparent border keeps the templates' 3px layout; Minimal hides the totals picture and the box). The Next card's heading/previous/number switches are `next-no-*` body classes hiding parts of the untouched template. The PNG cache keys that hash `card.html` (`clip_card` x2, `layout_preview`) also hash `card.look_class`, because corners and the Next-line switches live only in the class. `layout.read` passes `cards` through, and `layout.fingerprint` leaves it out (like `text_scale`): a look change restyles cards, it must not re-render legs.
