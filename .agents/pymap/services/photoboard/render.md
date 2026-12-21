# Notes: services/photoboard/render.py

## write_photo_board
- One Chromium page (CPU, `--disable-gpu`), gsap and board.js added as classic scripts, viewport = spec size, scale 1.
- Every `img` and the background are `decode()`d before the first seek, or the first frames come out blank.
- Per frame: seek, ask `busy(t)`; screenshot when busy, first, or just after a move (the settled picture). Otherwise the last frame is repeated. Frames stream straight into `outrocard._pipe_frames`; none are kept.
- Centre `powered_by` (the default) ends with `outrocard._barn_door_frames` over the end card (today's closing doors, not `_logo_tail`); footer just ends.
- Any exception is logged and returns False; `generate_outro_clip` then returns None as for the old writer. Page calls time out after 60 s.
- Trails get z-index 0 in board.js so footprints lie under the photos, as on today's page.
- The outro is skipped when unchanged (`outrocard._write_scrapbook_board_clip`): sha256 of spec + fps + end-card pixels + board.js + render.py, kept in `99_outro.board.key` beside the clip; `--force` ignores it.
- Frames stream to ffmpeg and none are kept; while `busy(t)` is false the last still is repeated.
