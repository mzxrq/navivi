# services/tts/text_split.py

Notes moved out of `services/tts/text_split.py`, by the name they explain (first line numbers as of the move).

## _cut_to_chars

A single sentence (or any piece), forced under `max_chars`: cut at its
commas, and only as a last resort in the middle of a clause.
split_text_for_tts then re-packs the pieces up to max_chars.

## split_text_for_tts

Splits `text` into pieces of at most `max_chars` characters for separate
TTS requests: whole sentences, grouped until a chunk has `min_chars`; a
sentence that is too long is cut at its commas, and only as a last resort
in the middle of a clause. The pieces joined give back exactly `text`.

`min_chars` (tuning.TTS_MIN_CHUNK_CHARS): a trailing chunk left shorter
than this - typically just the closing line, once nothing else remains
to pack it with - is merged into the chunk before it, even past
`max_chars`. See TTS_MIN_CHUNK_CHARS's own comment for why: sent alone,
a too-short chunk risks the TTS server hallucinating a "ghost sentence"
past the end of the real text.

## split_text_for_tts.(line 64: `chunks, cur = [], ""`)

A chunk closes at the first sentence end once it has min_chars, not packed up to max_chars: editing one
sentence then changes only its own chunk, and the others are served from the phrase cache.
