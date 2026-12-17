# services/tts/name_check.py

Notes moved out of `services/tts/name_check.py`, by the name they explain (first line numbers as of the move).

## module

Hears a narration take back and lists the place names the voice got wrong (サルサカ峠 spoken as さらさかとうげ).

The names are the katakana the pronunciation dictionary put into the line, with a plain kanji ending (峠, 神社, ...). The take is
transcribed with faster-whisper on the CPU. A name counts as heard as often as the transcript has its original spelling
(木ノ本 written 木の本) or its reading, read back by MeCab or pykakasi; voicing marks and long-vowel bars are ignored, so 坂 heard
as ざか is not a miss. The recogniser writes a misheard name in kana (さらさか峠), which no reading turns back into the name; a
homophone written in other kanji (西年寺 for 西念寺) is a false miss and only costs a retake. Without faster-whisper installed
nothing is checked.

## spell_out

`text` with the names among `names` spelled another way, for a retake after the voice misread them: a kanji name
spelled out, a katakana one in hiragana (Irodori says サルサカ峠 さらさか every take, but さるさか峠 right).
