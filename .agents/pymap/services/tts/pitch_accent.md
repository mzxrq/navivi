# services/tts/pitch_accent.py

Notes moved out of `services/tts/pitch_accent.py`, by the name they explain (first line numbers as of the move).

## module

High/low pattern of one word in a voice take, to keep the take whose intonation matches the one asked for.

A pattern is one letter per mora of the word's reading: H (high) or L (low), e.g. かつらぎ "LHHH"; a Latin reading
(an English line) has one per syllable, e.g. Katsuragi (ka-tsu-ra-gi) "LHLL". The word is
found in the take by its share of the sentence's kana over the voiced stretch (sentence takes are short, so this
is close enough), the pitch is measured per mora, and the pattern read off it is compared with the one asked for.

## sentence_kana

The line as kana only (kanji words read out, punctuation and Latin dropped), to place a word among its morae;
an English line keeps its words.

## morae

かつらぎ -> [か, つ, ら, ぎ]; a small ゃ/ゅ/ょ joins the kana before it, っ ん ー are morae of their own.
Latin words count by syllable; anything else (spaces, punctuation, kanji) is left out.

## word_frames

Voiced frames of the n-th `word_kana` in the take, from its place among the sentence's morae (pauses,
which take no morae, are left out first).

## score

How well the steps between neighbouring morae match the pattern's: the share of its rises and falls that
are there, held down by the share of its level steps that stay level (a wrong rise or fall fails the word).
