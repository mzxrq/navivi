# services/tts/ttsengine.py

Notes moved out of `services/tts/ttsengine.py`, by the name they explain (first line numbers as of the move).

## module

TTS engine service: the import path the rest of the app uses, re-exporting the modules it was split into.

- tts_config.py: TTSConfig and the job_config.json -> TTSConfig mapping
- text_split.py: chunking a narration text for single TTS requests
- ffmpeg_tools.py: FFmpegManager (binary resolution, probing) and the narration speed filter
- audio_processor.py: AudioProcessor (pause analysis, silence, concatenation)
- server_client.py: starting, sharing and stopping a local TTS server subprocess
- clients.py: the shared voice client, Kokoro and make_tts_client (Irodori and Qwen3 are add-on packages)

Code that moved looks its own names up in its new module, so a test that replaces one (cut_off_ratio,
apply_speed, ...) patches it there, not here.
