# services/hudtheme/render.py

Notes moved out of `services/hudtheme/render.py`, by the name they explain (first line numbers as of the move).

## _theme_font

The <style> that puts the theme's own font file on every card, served to `page`; "" for none. Written into the
page, as add_style_tag never returns with scripts off.

## _new_page

A page that can load the bundled fonts and nothing else, and runs no script of its own: a style file may
be someone else's. (page.evaluate still works.)

## render_cards

RGBA pictures of `cards`, `scale` video px per artboard px. Each is PAD wider on every side than its
card (a `.grow` card may be bigger than the Card says), so it goes at (card position - PAD) * scale.
