# services/localization/jmnedict.py

Notes moved out of `services/localization/jmnedict.py`, by the name they explain (first line numbers as of the move).

## module

Readings of Japanese place names from JMnedict, the names dictionary jisho.org's name search uses.

Downloaded once (about 12 MB) into the shared cache, then reduced to place, station, organisation and
unclassified names (the types temples and mountains come under) and kept as a small index. Lookups are
offline. JMnedict is the property of the Electronic Dictionary Research and Development Group and is used
under its licence (CC BY-SA 4.0); the credit is in Settings > About.

## place_reading

The reading of `name`: JMnedict's own (the one matching `guess` when it lists several), else the longest
name it knows at the start (南海本線 + 孝子駅, 鳴滝不動 + 尊), the rest read the same way. `guess` is the analyser's
reading of the whole name; a one-kanji rest takes its part of it (尊 alone would read みこと). A start the guess disagrees with is
skipped: it is often another name sharing the kanji (神福 = かみふく would make 神福寺跡 かみふくてらあと, not しんぷくじあと).
None when it knows nothing.
