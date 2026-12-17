# services/localization/sentence_split.py

Notes moved out of `services/localization/sentence_split.py`, by the name they explain (first line numbers as of the move).

## module

Where a sentence ends, for Japanese (。！？) and English (a period before a space).

One pattern for the narration chunker, the cue code and the subtitle splitter, so an English script is cut at its sentences
and not at "Mt." or "Sta." or the point of "1.5 km". The pattern matches an empty position, so splitting with it loses nothing:
the pieces joined give back the text.
