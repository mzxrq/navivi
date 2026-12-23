# Notes: services/photoboard/model.py

## LEGACY
- Equals `outrocard._scrapbook_timeline`: photos pop from 0.3 s, 0.725 s apart; trails start at pop + 0.175 (0.475) with the same gap, one walk per photo, the last walk running into the stamp; the stamp follows the last layer (`start` None).
- `out` defaults to `none` (a piece stays to the end), as today's clip.
- `powered_by` defaults to `center` (today's closing doors); the editor's factory board uses `footer`.

## read_board
- Never raises: a bad or missing field falls back to the LEGACY value; seconds are clamped. `gap` and `place` exist only where LEGACY has them.

## board_key
- Hash of the validated layers (not used for the outro skip: that fingerprint covers the whole spec, see `outrocard._write_scrapbook_board_clip`).
