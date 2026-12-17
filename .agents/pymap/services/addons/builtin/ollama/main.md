# services/addons/builtin/ollama/main.py

Notes moved out of `services/addons/builtin/ollama/main.py`, by the name they explain (first line numbers as of the move).

## module

The built-in local script writer. services/localization/script_engine picks and calls the model directly (or an online
one), never through the add-on registry; this file is what the add-on list shows.
