# services/gpu_cooldown.py

Notes moved out of `services/gpu_cooldown.py`, by the name they explain (first line numbers as of the move).

## module

A short cooldown between GPU-heavy jobs: wait for a hot GPU to cool down
before starting the next one (tuning.GPU_COOLDOWN_*).

## wait_for_gpu_cooldown

Blocks while the GPU is at or above GPU_COOLDOWN_START_C, until it is
down to GPU_COOLDOWN_RESUME_C or GPU_COOLDOWN_MAX_WAIT_SECONDS pass.
Returns the seconds waited (0 when the GPU was cool or unreadable).
