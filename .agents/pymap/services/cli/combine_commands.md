# services/cli/combine_commands.py

Notes moved out of `services/cli/combine_commands.py`, by the name they explain (first line numbers as of the move).

## _move_into_dir

Moves `output_path` into `output_video_dir` (created if needed); returns its new path.

mux_audio_to_video always resolves under <project>/assets/video/
(VideoEditor._resolve_output_path) — move it if the caller asked for
somewhere else.

## test_mux_audio

Muxes an existing audio file onto an existing video file, standalone —
the same VideoEditor.mux_audio_to_video the real pipeline calls
internally (render_step.py for the overview, vdoexporter.py for the
final timeline export), exposed on its own so a re-synthesized
narration (or any other audio/video pair) can be checked against an
already-rendered clip without re-running the whole render.

No -shortest (see mux_audio_to_video's own note): the video keeps its
full length regardless of the audio's — a narration shorter than the
clip just leaves it silent after the voice ends, not cut short.
