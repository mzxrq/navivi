# services/localization/script_engine.py

Notes moved out of `services/localization/script_engine.py`, by the name they explain (first line numbers as of the move).

## module

Which model drafts the overview narration: the project's online provider when it picked one
(settings.ai_provider, see the online-ai add-on), else the local Ollama model: settings.overview_script_model when set (an override), else the
one picked in Settings > AI models (settings.ai_model), else the default.
