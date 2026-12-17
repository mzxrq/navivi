# services/tts/ffmpeg_tools.py

Notes moved out of `services/tts/ffmpeg_tools.py`, by the name they explain (first line numbers as of the move).

## apply_speed.(line 132: `with tempfile.TemporaryDirectory() as tmp:`)

[NOTE] [TTS] ffmpeg can't seek back to fill in a WAV's sizes when it writes to a pipe, so it leaves them as
0xFFFFFFFF and the line reads as ~24 hours long. Write to a file so the header is finished.
