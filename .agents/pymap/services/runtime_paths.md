# services/runtime_paths.py

Notes moved out of `services/runtime_paths.py`, by the name they explain (first line numbers as of the move).

## module

Where the app's tools and engines live.

From the repo (development) everything sits next to the code in `src-python/bin`. In the installed app the code is in the
read-only install folder, so the Rust shell sets two variables for the Python it starts:

  NAVIVI_BIN_DIR    a writable folder in the user's local app data: the voice engines, ComfyUI, Ollama, recorded voices
  NAVIVI_TOOLS_DIR  the tools shipped inside the installer: ffmpeg/, gpsbabel/ and uv.exe

Nothing else should build a path to `bin` itself; ask here.

## server_environ

The environment for a helper server we start (ComfyUI and its custom nodes, the TTS servers,
Ollama): ours without the API keys and tokens, which none of them needs.
