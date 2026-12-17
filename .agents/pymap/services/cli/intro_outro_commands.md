# services/cli/intro_outro_commands.py

Notes moved out of `services/cli/intro_outro_commands.py`, by the name they explain (first line numbers as of the move).

## module

Isolated CLI commands for the intro/outro clip steps — on-demand test
hooks mirroring the pipeline's own render_intro_clip/render_outro_clip
(see services/vdoprocessing/videopipeline/intro_step.py and outro_step.py),
so either clip can be sanity-checked without running the whole pipeline.

## test_intro_video

Builds only the intro clip (random waypoint popup image, Ken Burns
zoom-in, project name burned in) — no GPS/TTS/attraction/subtitle
stages. output_video_dir is accepted for signature parity with the
other test_* commands, but render_intro_clip derives its own video_dir
from job_config's directory_path, so it's otherwise unused here.

## test_outro_video

Builds only the outro clip (project name + numbered thumbnail grid
of every waypoint with a popup image) — no GPS/TTS/attraction/subtitle
stages. output_video_dir is accepted for signature parity with the
other test_* commands, but render_outro_clip derives its own video_dir
from job_config's directory_path, so it's otherwise unused here.
