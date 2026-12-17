# services/shapes.py

Notes moved out of `services/shapes.py`, by the name they explain (first line numbers as of the move).

## module

The shape of a banner or page section, in fractions of its box. No shape = rectangle.

`{"kind": "ellipse"}` or `{"kind": "polygon", "points": [[x, y], ...], "round": r}`; `round` is a share of the box's
shorter side. src/features/page/shapes.ts is the same rule for the editor.
