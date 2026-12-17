# services/cli/__init__.py

Notes moved out of `services/cli/__init__.py`, by the name they explain (first line numbers as of the move).

## module

Isolated CLI commands for the GPS-to-navigation-video pipeline — split
out of main.py (which stays a thin argv-dispatch wrapper around these) so
each pipeline step's test_* command lives next to its own concerns:

- helpers: output-dir resolution, filename sanitization, waypoint loading
- gps_commands: GPS parsing, overview video, residential video
- tts_commands: TTS narration generation
- attraction_commands: attraction/pan-zoom video generation
- subtitle_commands: subtitle generation from TTS audio
- intro_outro_commands: intro/outro clip generation
- script_commands: drafting the overview narration from the route
- combine_commands: video concat and audio mux (the whole render is main.py full_pipeline)
