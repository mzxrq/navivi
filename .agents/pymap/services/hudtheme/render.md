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

A picture is kept in the shared cache (`hud/`, `NAVIVI_CACHE_DIR` moves it) under a hash of all that decides it, so a
card that did not change costs no browser. The font, figures font and look are picked from every card before the kept
ones are left out: the page is shared, so a card drawn next to a themed one looks different. Pictures no render used
for 30 days are removed once per process.

## _page_key

This file's own text is part of the key, so a change to the page or to `_FIT_JS` draws everything again by itself.
