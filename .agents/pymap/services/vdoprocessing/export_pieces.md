# services/vdoprocessing/export_pieces.py

The quick way of an export: each clip becomes one finished piece in a single encode (its cut, size, hold and fade, the
transition into it, and the captions, titles, pictures and logo over it), three pieces at a time; the pieces are then joined
without another encode. The long way in `vdoexporter.py` (cut, then transition, then burn, up to three encodes one after
another) stays for a timeline whose clips have no `duration`, and for when a piece fails: it knows how to leave out only the
thing that can't be drawn, and warns about it.

Measured 2026-12-28 on the Shirahama sample (199 s, 1080p, 6-core processor, graphics chip off): 128 s before, 54-63 s now,
7 s when no piece changed. Likeness to a near-lossless export (SSIM): 0.976 before, 0.990 now (one encode instead of three).

## PieceWork

- Times in a piece count from the first thing that shows in it (`origin`), at or before the piece's own start. So a piece's
  key does not change when a clip before it gets longer, and a picture that started in the clip before goes on correctly:
  the clip's frames are moved to `lead` before drawing and back to 0 after it.
- The key covers the ffmpeg command, the caption file and each input's size and time. The caption file's own path is taken out.
- `_SAME_TAGS`: the walks carry a color tag, the other clips none. The old last encode dropped them all; without this a player
  could change color at each join.
- `_last_picture`: the transition needs the last picture of the clip before, read from its source, not from its finished piece
  (that one has captions on it).

## Kept pieces

In the shared cache (`export_cache_dir`), forgotten 7 days after their last use. Only `render_from_timeline` keeps them.

## _forget_old

Pieces unused for 7 days go, and the oldest once all are over 5 GB; never the ones this export is about to join.

## make_pieces.drawing

A transition alone is enough to encode every clip: `_SAME_TAGS` is set only on encoded ones, and copied clips between them would
change color at the join.
