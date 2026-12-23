# services/hudtheme/styles.py

Notes moved out of `services/hudtheme/styles.py`, by the name they explain (first line numbers as of the move).

## module

Card styles as files: `<card>/<style>.html|.svg`, built in under addons/builtin/default-cards/, the user's own in
Documents/Navivi/Styles (see docs/themed-card-styles.md) and in "card-style" add-ons (docs/ADDON_PLAN.md). A file
wins over a later one of the same name, in that order: add-ons, Styles, built-in.

Filled with Jinja2, sandboxed: a style file someone else wrote must not be able to run Python.

## _folders

Where styles are looked for, first wins: "card-style" add-ons, the user's Styles folder, the theme's own
"cards" folder, the built-in ones.

## _units

"3時間23分" with everything that is not a number set small. `steady`: every digit gets the same room, as the
font's own are not equally wide and a counting figure would push the words around it back and forth.

## _environment

Kept per folder list and file: compiling a card's file again for each of ~120 cards of a walk took 4 of the 7 seconds
a walk needed once its pictures were kept. Jinja itself sees an edited file by its modified time.
