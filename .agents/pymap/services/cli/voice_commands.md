# services/cli/voice_commands.py

Notes moved out of `services/cli/voice_commands.py`, by the name they explain (first line numbers as of the move).

## module

Voice library actions for the frontend (main.py tts_voice_* / tts_voices_list).

Each takes the JSON payload dict and returns a JSON-able dict; failures come
back as {"success": False, "error": ...} so the UI gets a readable message.

## voice_preview

`tts`: a project's whole voice settings (the dictionary's Listen), else engine/voice/speed/quality.
`new_take`: skip the phrase cache, so every press is a fresh take.
