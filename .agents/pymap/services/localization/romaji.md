# services/localization/romaji.py

Notes moved out of `services/localization/romaji.py`, by the name they explain (first line numbers as of the move).

## module

RomajiConverter (romaji.py)
---------------------------------------------------------------------------
This module provides a utility class for transliterating Japanese text into Romaji
using the pykakasi library. It includes lazy loading of the converter and error handling
---------------------------------------------------------------------------

## _PLACEHOLDER_PATTERN

[HACK] [Translation] Pattern tolerates pykakasi inserting stray spaces inside the
"__PLACE_i__" placeholder token (e.g. "p l a c e") when it transliterates it character-by-character.

## _protect_glossary_terms

`text` with each glossary term swapped for a placeholder token, and the romaji each token stands for.

[NOTE] [Translation] Glossary terms are swapped for placeholder tokens before pykakasi runs,
since pykakasi would otherwise transliterate proper nouns phonetically instead of using the curated romaji/en value.
