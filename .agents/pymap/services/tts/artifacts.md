# services/tts/artifacts.py

Notes moved out of `services/tts/artifacts.py`, by the name they explain (first line numbers as of the move).

## module

Removes the stray "あ" the Irodori TTS sometimes emits inside a pause.

Seen at the comma pauses of a sentence: a burst of 40-80 ms, about as loud as speech, sitting alone
between two stretches of silence (real words are longer and sit inside phrases). It is not speech,
so it is silenced (with a short fade so the edit itself doesn't click) and nothing else changes:
the file keeps its length and every other sample.

## find_stray_bursts

(start, end) sample ranges of short sounds isolated by silence. `samples` is mono float in -1..1.
The file's start and end count as silence.

## find_stray_bursts.(line 60: `lo, hi = a, b`)

Truly silent on both sides: 「セ」 before a devoiced キ (セキヒョウ) is a short vowel too, but the
consonants after it are quieter than speech, not silent.
Up to _FADE_WINDOWS each side are the burst's own fade (a "sh" hiss fades in over 20 ms).

## trim_edge_silence

A take with its leading and trailing silence cut to `keep_seconds` (quieter than `threshold_db`
below full scale), so the pause between sentences is the join's gap, not the server's padding.
The take unchanged when it can't be read or is all silence.

## shorten_word_gaps

A take with every silence inside it of `min_seconds` … `max_seconds` cut down to `keep_seconds`: Kokoro's English
voice hesitates before an unfamiliar word ("stroll along | the Katsuragi no Michi", 0.12-0.23 s), while its comma
pauses are ~0.45 s and stay. The take unchanged when it can't be read or has no such gap.

## cut_off_ratio

How loud a take's last 80 ms is against its speech level (90th percentile of 20 ms windows),
trailing digital silence (the server's end pad) ignored. Measured: <=0.12 for lines that end
properly, 0.44 for one cut mid-word. 0.0 when it can't be read.
