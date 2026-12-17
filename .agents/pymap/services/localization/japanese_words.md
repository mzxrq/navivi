# services/localization/japanese_words.py

Notes moved out of `services/localization/japanese_words.py`, by the name they explain (first line numbers as of the move).

## module

Words that contain kanji, with their readings, for the pronunciation dictionary.

A morphological analyser (fugashi + UniDic) splits the text into real words, so a verb such as
透き通る stays whole (and gets its reading from the dictionary) instead of becoming 透 and 通.
Runs of nouns are joined (三 + 段 + 壁 -> 三段壁), and て / た are kept on the verb or adjective they
follow (透き通った), because the pronunciation dictionary replaces text exactly as written.
Without the analyser installed everything falls back to pykakasi's word guesses.

## PLAIN_SUFFIXES

Endings with one reading, kept in kanji after a spelled-out name (サルサカ峠, not サルサカトウゲ): a shorter katakana run, which the
voice slurs less. Not 寺/城/港: read alone they are also てら/しろ/みなと (クホン寺 came out くほんじら, 2026-10-23).

## phrases

`text` cut where a line may break: between words (葛城 stays whole), never before a particle, a suffix,
a lone kanji or a closing mark. Text without Japanese comes back whole: its spaces already do that.

## analyze_place_words

Place names in `text`, each as {"word", "reading"}: the project's own place `names` that it mentions,
then any word the analyser tags as a proper noun (not a person's name). Readings come from JMnedict first.

## _name_reading

Each part of a name looked up on its own, so 西念寺（二ノ宿観音堂） and 孝子駅 (GOAL) still find 西念寺 and 孝子駅 in JMnedict.
A part's guess is the analyser's reading of it inside the whole name (alone, 葛城 reads かつらぎの).

## spoken_kana

`text` with every kanji word replaced by how it is said, in katakana (漂う -> タダヨウ, 空間 -> クーカン), so an engine that
guesses kanji readings speaks each syllable as written. A counter after a number keeps its kanji (1分 is いっぷん, not 1フン).
