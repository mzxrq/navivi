# services/tts/japanese_names.py

Notes moved out of `services/tts/japanese_names.py`, by the name they explain (first line numbers as of the move).

## module

Japanese names in English lines for the fast voice (Kokoro). A dictionary word whose reading is kana is sent as
`[Kuhonji](ja:くほんじ)` (kokoro_server.py turns the kana into sounds); one whose reading is sounds between slashes,
`/kuhoːnʤi/`, is sent as `[Kuhonji](/kuhoːnʤi/)`, which Kokoro speaks as written.
The other engines never see the marks (they skip such entries, see audio_step.apply_pronunciation_dictionary).
