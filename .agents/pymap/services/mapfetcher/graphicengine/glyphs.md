# services/mapfetcher/graphicengine/glyphs.py

Notes moved out of `services/mapfetcher/graphicengine/glyphs.py`, by the name they explain (first line numbers as of the move).

## module

Letters a bundled font cannot draw (LINE Seed JP, or the themed videos' Zen Maru Gothic), swapped for their
plain base letter.

[NOTE] [Font] PIL has no per-glyph fallback, so a missing letter is drawn as a box: LINE Seed JP lacks ō/Ō
("Jizō" came out "Jiz□"). Japanese is fully covered, so Japanese text never changes.
