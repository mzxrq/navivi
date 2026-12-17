# services/vdoprocessing/comfyui_setup.py

Notes moved out of `services/vdoprocessing/comfyui_setup.py`, by the name they explain (first line numbers as of the move).

## module

Sets up the moving attraction videos: ComfyUI under bin/ComfyUI, its own venv, the GGUF node and the video models.

Two model families are needed because the editor's six camera presets run on LTX-Video (ltx_keyframed) and every other
clip runs on Wan2.2 (comfyui_i2v_client). Together that is about 26 GB of models plus about 3 GB for PyTorch, so the
checks happen before anything is downloaded: an NVIDIA GPU (Wan and LTX are unusable on a CPU) and enough free disk.

The source is a pinned ComfyUI release and a pinned ComfyUI-GGUF commit, fetched as zips (no git), because the workflow
graphs in comfyui_i2v_client / ltx_keyframed name nodes that newer releases may rename. Every model file is streamed to a
`.part` file, resumed with a Range request when a download was cut short, and checked against its sha256 before it is used.
Idempotent like the voice setups: finished steps are skipped, so a cancelled or failed run just continues next time.

Rust cancels a running sidecar call when another one starts, so the UI keeps the user on the Setup tab while this runs.
