# services/addons/deps.py

Notes moved out of `services/addons/deps.py`, by the name they explain (first line numbers as of the move).

## module

Installs what an add-on's manifest asks for (`python_deps`, `requires_browser`) into the pipeline's own Python.
The manifest check already limits each dependency to a plain requirement; this runs only after the user confirmed a code add-on.
