# services/cli/image_commands.py

Notes moved out of `services/cli/image_commands.py`, by the name they explain (first line numbers as of the move).

## module

Photo import actions for the frontend (main.py convert_images).

Takes the JSON payload dict and returns a JSON-able dict; failures come back as
{"success": False, "error": ...} so the UI gets a readable message.
