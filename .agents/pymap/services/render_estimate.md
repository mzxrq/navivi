# services/render_estimate.py

Notes moved out of `services/render_estimate.py`, by the name they explain (first line numbers as of the move).

## module

Render-time estimate: workload of a project x this machine's measured speed.

Each pipeline stage has a workload size (characters to voice, video seconds to
render, ...). The cost per unit starts from a rough default scaled by the
detected hardware, and is replaced by the median of the last few real runs
once the pipeline has recorded them (render_timings.json). Cached clips make a
run faster than the estimate, so it is an upper bound after a first render.
