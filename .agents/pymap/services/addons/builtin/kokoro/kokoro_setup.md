# services/addons/builtin/kokoro/kokoro_setup.py

Notes moved out of `services/addons/builtin/kokoro/kokoro_setup.py`, by the name they explain (first line numbers as of the move).

## module

Sets up the fast voice (Kokoro): its own venv under bin/Kokoro-TTS, the packages, and the model files.

Why a venv of its own: the Japanese text analysis (pyopenjtalk) has no ready-made wheel for current Python on Windows, only the prebuilt
fork, which needs NumPy 1.x; the Irodori venv has NumPy 2. The pins below are what was tested together (without the transformers and
huggingface_hub pins uv resolves transformers 4.12.2, which cannot work).

Needs `uv` (https://docs.astral.sh/uv/). Idempotent: steps that are already done are skipped, so it can also repair a half-finished setup.

## ENGLISH_DATA_URL

English voices need the English language data (spaCy's small model). misaki would fetch it with pip, which this venv does not have, so
it is downloaded here, checked against this hash and installed with uv. The venv's spaCy is 3.8: the model must be the 3.8 build (the copy
on Hugging Face is 3.7.1) and the file must keep its release name, which pip and uv read the version from.
