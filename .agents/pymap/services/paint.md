# services/paint.py

Notes moved out of `services/paint.py`, by the name they explain (first line numbers as of the move).

## module

A banner's or section's paint (fill, outline, shadow, tint) and a page's background fill: the rules, and the
pictures ffmpeg stacks for a section. src/features/page/paint.ts refuses the same values.

## over

The tint and the outline over a section's picture, clipped to its shape; None when it has neither.
`factor`: frame height / 1080.
