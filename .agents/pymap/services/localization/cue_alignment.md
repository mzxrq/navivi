# services/localization/cue_alignment.py

Notes moved out of `services/localization/cue_alignment.py`, by the name they explain (first line numbers as of the move).

## module

Cue times measured from the voice, not guessed from the script.

cues.cue_times spreads the speaking time over the characters, which is up to
~5 s off by the end of an 80 s overview (numbers, names and pauses are not read
at an even rate), so the walker stopped at stops before the voice named them.
Here a speech recogniser (the one that checks place names, on the CPU) listens
to the take, the script and what it heard are both turned into kana, and the
two are lined up; each cue gets the time of the sentence the voice says there.
Anything that does not work - no recogniser, a poor match - leaves the estimate.

## align_cue_times

Seconds into the take at which each cue's text is said, or None when the
heard text does not match the script well enough.
