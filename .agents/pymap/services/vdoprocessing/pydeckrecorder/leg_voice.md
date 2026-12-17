# services/vdoprocessing/pydeckrecorder/leg_voice.py

Notes moved out of `services/vdoprocessing/pydeckrecorder/leg_voice.py`, by the name they explain (first line numbers as of the move).

## VoiceClock.card_hold

The small card's hold before it grows fullscreen: the planned wait, or longer while this piece's voice is
still talking (the trigger frame or a one-pace leg can arrive before it ends).

## VoiceClock.open_piece

A new piece's opening is over: hold its last frame until the piece's {start}, as the leg's first piece
does, and record the voice delay beside the clip.

## VoiceClock.begin_walk

The leg's opening is over and the walker moves on the next frame: line the narration up with that
moment (see start_cue_seconds) and record the delay beside the clip.
