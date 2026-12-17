# services/tts/clients.py

Notes moved out of `services/tts/clients.py`, by the name they explain (first line numbers as of the move).

## module

TTS engine clients: the shared server client, Kokoro (the built-in voice) and the factory that picks one.
Irodori and Qwen3 are add-on packages (the repo's addons/ folder) built on these classes.

## ServerVoiceClient

What every voice with a local server shares: one text becomes chunks, takes, retakes, cache and one wav.
A subclass gives the server (`_SERVER_DIR`, `_spawn_server`, ...) and `call_api`.

## ServerVoiceClient.pieces_dir

Where the file being spoken keeps its sentences (voice_pieces.py), the voice they must match, and the
sentences to speak anew (picked in the editor); set by audio_step for the overview narration.

## ServerVoiceClient.__init__.self.config

Built once per client (not per call) — TTSConfig is frozen and
validated in __post_init__, so every later generate_speech() call
just reuses it instead of re-validating speed on every request.

## ServerVoiceClient._speak_chunk

A chunk's audio. A take that stops mid-word (cached or new) is retaken; if every take
does, the chunk is spoken in halves, and only then is the least-cut take kept.

## ServerVoiceClient._with_names_heard

`audio`, or a retake when the voice misread a place name in it; the take with the fewest misses is kept.
A misread name left in kanji is spelled out for the retakes.

## ServerVoiceClient._speak_text.chunks

A long text in one request overloads the GPU (see tuning.TTS_DEVICE): speak it in short chunks
(split_text_for_tts), one request at a time, and join them with a short random gap.

## ServerVoiceClient._write_parts

Writes each take to its own part file (added to `parts` as it goes, so a failure still cleans up);
returns the audio format of the first one.

## ServerVoiceClient._interleave_gaps

The part files with a short, randomized pause after every sentence but the last
(nothing to breathe before at the very end). Gap files are added to `gaps`.

## VenvVoiceClient

An engine that runs as a small server of its own, in a venv of its own.

The venv is bin/<Engine>-TTS/.venv, put there by the engine's setup. A subclass gives `server_script()`, the file beside it.
Everything else (chunking, gaps, the shared phrase cache, server reuse across processes) is ServerVoiceClient's.

## qwen3_language

The language Qwen3 reads a line in: Japanese when it has any kana or kanji, else English (an English
narration read as Japanese comes out with a heavy Japanese accent).

## _addon_client

A voice add-on's engine, ready for the pipeline. It raises (before the run, like a missing Kokoro voice) when the
add-on is not enabled or is not a voice engine: a silent fallback to another voice would be the wrong narration.
The pipeline remakes narration when a clip's voice fingerprint changes, so the add-on's version and settings are
folded into the fingerprint's engine name; `config` is what the preview and the fingerprint read.
