# services/tts/phrase_cache.py

Notes moved out of `services/tts/phrase_cache.py`, by the name they explain (first line numbers as of the move).

## module

Narration lines already spoken, shared by every project (see projectfiles.tts_cache_dir).

A line is the request that made it (text, voice, speed, caption, sampling options) plus the voice file's content hash, so a changed
voice or preset is a different line. Entries are plain WAV files named by that hash; the oldest are removed past TTS_CACHE_MAX_MB.
