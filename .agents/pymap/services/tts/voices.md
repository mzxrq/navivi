# services/tts/voices.py

Notes moved out of `services/tts/voices.py`, by the name they explain (first line numbers as of the move).

## module

Voice library for the Irodori TTS server: reference audio files in its
voices/ folder, each one a cloneable voice named by its filename stem.

Plain file operations, so listing/adding/deleting never starts the server.
The server rescans the folder on every request.
