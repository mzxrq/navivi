# services/tts/ffmpeg_tools.py

Notes moved out of `services/tts/ffmpeg_tools.py`, by the name they explain (first line numbers as of the move).

## apply_speed.(line 132: `with tempfile.TemporaryDirectory() as tmp:`)

[NOTE] [TTS] ffmpeg can't seek back to fill in a WAV's sizes when it writes to a pipe, so it leaves them as
0xFFFFFFFF and the line reads as ~24 hours long. Write to a file so the header is finished.

## get_media_duration

Listing the parts asks for some twenty files after every part made, 50 ms each with ffprobe. A plain WAV's header gives the
same number to the microsecond; one that says more than the file holds (written to a pipe) or is no PCM goes to ffprobe.
