# Notes: services/photoboard/spec.py

## FOOTER_HEIGHT, FOOTER_LIFT
- The footer logo plate is scaled to 48 px high, 24 px off the bottom edge. The footer has no tail: the clip just ends.

## _with_walk_defaults
- More than 10 stops shorten the walk to 6 s / N (`scrapbook_walk_seconds`), as the old writer did. Only fields the user did not set are filled, so a saved timing wins.

## _sprite
- Pieces are PNG data URIs so the same spec works in Chromium (render) and in the editor preview without file access.

## board_spec / spec_from_pieces
- Built from `outrocard.scrapbook_pieces`, so the board looks like today's page. PIL angles are counter-clockwise, the board's clockwise: photos are negated.
- Read-only: also served by the `photo_board_spec` utility mode, which must not stop other jobs.
