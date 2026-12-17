# services/tts/audio_processor.py

Notes moved out of `services/tts/audio_processor.py`, by the name they explain (first line numbers as of the move).

## _scan_pauses

Pause intervals of `audio_np`: runs of quiet windows at least `min_pause_duration` long.

[NOTE] [TTS] Sliding-window peak-amplitude scan: a chunk below silence_threshold
opens a pause, the first chunk back above it closes one — only pauses
meeting min_pause_duration are kept, so brief dips in loudness don't register.
