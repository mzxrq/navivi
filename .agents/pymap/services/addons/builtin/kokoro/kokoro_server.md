# services/addons/builtin/kokoro/kokoro_server.py

Notes moved out of `services/addons/builtin/kokoro/kokoro_server.py`, by the name they explain (first line numbers as of the move).

## module

A tiny HTTP server around Kokoro (the fast narration voice), run by the Kokoro venv's own Python (bin/Kokoro-TTS/.venv).

    python kokoro_server.py --host 127.0.0.1 --port 8089 --idle-seconds 600

GET /health -> 200 once the model is loaded.
POST /v1/audio/speech {"input": text, "voice": "jf_tebukuro", "speed": 1.0} -> a 24 kHz mono WAV.

Imports only what the Kokoro venv has (no Navivi code). The model is loaded once; the server exits by itself after --idle-seconds
without a request, so nothing keeps holding memory after a run.

## japanese_sounds

Phonemes for a kana reading, mora by mora from misaki's table (its G2P read きっしょう as ki-ʔ-shi-yō and こうさつば as kōsaʔba).
っ is left out and こう/くう become long vowels, a long "o" before "n" (Kuhonji was heard as Kuhanji). Checked 2026-11-12 with
Whisper on 12 place names. "" when the reading has no kana. japanese_names.RULE_VERSION goes up when this changes.
