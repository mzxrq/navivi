# services/ollama_memory.py

Notes moved out of `services/ollama_memory.py`, by the name they explain (first line numbers as of the move).

## module

Hands Ollama's memory back before the heavy pipeline stages.

The app keeps the script model loaded for 30 minutes so the next script starts fast (ollamaApi.ts KEEP_ALIVE). On a PC where that model
is most of the RAM, the narration and rendering stages would then fight it for memory, so the pipeline unloads whatever Ollama holds
before them. Every failure is silent: Ollama not running is the normal case.
