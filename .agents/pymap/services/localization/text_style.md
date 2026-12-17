# services/localization/text_style.py

Notes moved out of `services/localization/text_style.py`, by the name they explain (first line numbers as of the move).

## module

One text-look shape shared by the intro title, intro subtitle and burned captions.

Mirrors the frontend's TextStyle (src/types/index.ts) so a single font editor
can drive all three. Sizes are pixels on a 1920x1080 frame; colours are CSS
hex. Bad or unknown fields fall back to the default instead of failing a render.

## parse_color

Returns ((r, g, b), opacity or None) from "#RGB", "#RRGGBB", "#RRGGBBAA",
[r, g, b], or ASS "&H[AA]BBGGRR" (what the old subtitle settings stored).

## wrap_line

Splits one line into balanced lines of at most `max_chars` characters,
at a space when there is one, else between characters (Japanese).
Mirrors wrapLine in src/utils/textStyle.ts.

## TextStyle.has_glow

The editor draws the shadow as a blurred halo around the text (CSS `text-shadow: 0 0 blur`), but
libass's \shad is a hard offset copy, so a shadow wider than the untouched default's _GLOW_MIN_PX is
exported as a glow layer under the text instead (to_glow_tags; the text itself then takes \shad0).

## TextStyle.to_glow_tags

Override tags for the glow event drawn just under the text: the same line in the shadow colour, its
border grown and blurred. `shadow_feather` 0 / 50 / 100 % gives (border, blur) = (r, 0) / (r/2, r/4, the
old fixed look) / (r/3, 5r/6), straight lines between. The border never goes to 0: with no border libass
blurs the glyph fill instead, which hides under the text and leaves almost no halo.

## TextStyle.with_installed_font

Swap a font that isn't installed for `fallback`, rather than letting
libass pick an arbitrary substitute.

## TextStyle.to_ass_style_line

A v4.00+ [V4+ Styles] line in 1080-line units (PlayResY: 1080), for captions.
`drawn_box`: the box is drawn as its own shape, so this style is the bare text.
