# services/localization/caption_box.py

Notes moved out of `services/localization/caption_box.py`, by the name they explain (first line numbers as of the move).

## module

Rounded caption boxes for burned-in .ass captions.

libass only draws square boxes (BorderStyle=3), so a caption with a corner radius gets its
box drawn as a vector shape under bare text. The shape is one \p1 drawing holding a
rounded rectangle per line; libass fills it once, so lines that overlap don't double up
the box's transparency.

[NOTE] [Captions] libass sizes a font by its cell height (ascent + descent), so a line is
`font_size` tall and its width is measured at that scale, not at PIL's em-based size.
