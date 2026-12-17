# services/tts/voice_pieces.py

Notes moved out of `services/tts/voice_pieces.py`, by the name they explain (first line numbers as of the move).

## module

The sentences one narration file is made of, kept in the project (.navivi/voice_pieces/<file>/).

pieces.json lists them in order: {"voice": the voice fingerprint, "pieces": [{"text", "takes": [file, ...]}]}; each take
is a WAV named by its content hash. A file voiced again reuses every sentence whose text and voice are unchanged, so
only edited sentences (or ones picked in the editor, see `redo`) are spoken again, on any computer the project is on.

## load

{sentence text: its takes} for the kept sentences spoken with `voice`; {} when the voice changed.
`locked_only`: just the ones locked in the editor (they survive a forced remake).

## save

Keeps `pieces` [(text, [take bytes])] as the file's sentences; takes no piece uses any more are removed.
A locked sentence stays locked while its text and takes are unchanged.

## listing

The kept sentences in order: [{"text", "path"}] (path = the first take). The editor reads pieces.json itself
(src/features/editor/VoicePiecesDialog.tsx) and mirrors this.
