# services/vdoprocessing/overview_model.py

Notes moved out of `services/vdoprocessing/overview_model.py`, by the name they explain (first line numbers as of the move).

## module

Typed view of an overview card popup dict (docs/REFACTORING_PLAN.md Phase 1).

Each type owns a group of popup keys. ``from_popup`` reads them, ``apply`` writes them back. A key the source
did not have stays absent unless the value differs from its default, so ``to_popup(from_popup(d)) == d`` holds
for the keys a type owns. The dict stays the carrier between functions; the types are a read/write view of it,
share its values (lists, ``data``) and never copy them. Never keep one across a stamp: read again.

## scale_if_set

`card_scale` as the dict code read it: None when the popup never set one. Not the typed default (1.0),
because `popup.get("card_scale")` was falsy when absent and the map stop test depends on that.

## Place.pin

Where the card's leader meets the map: ``pin_x``/``pin_y``, falling back to ``x``/``y``. Not cast:
the layout does int arithmetic on them.

## CardSpot.fixed

A card with a fixed spot the walk never re-lays out. Truthiness, as the dict code always tested it:
an absent, None or empty stay_box is not fixed.
