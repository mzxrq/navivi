# services/tts/sentences.py

Notes moved out of the source to keep it lean. Current code wins if they disagree.

## module

Where each sentence of a voice is in its file, so the editor can show, move and remake one sentence.
`<wav>.sentences.json` keeps where each recorded piece of the text was put (written by `audio_step._speak`), with
a digest of the audio: a file that was recorded again without a note, or copied over, does not get old times.

## read

Sentences that were recorded alone have exact starts. Several in one recording, and voices from before
2026-12-25, are looked for at the pauses (`cues.cue_times`). Measured on real voices: 12 of 13 within 0.15 s.
When a start is not right after a pause, or two are closer than 0.2 s, the voice stays one piece ([]):
a wrong cut inside a word is worse than none.
`words`: the subtitles, because the spoken text has respelled names in katakana. Used only when it has as many sentences.
Found gaps give back the 0.05 s of silence every recording keeps at its edges, so a cut never clips a breath.
