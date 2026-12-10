"""The built-in local script writer. services/localization/script_engine picks and calls the model directly (or an online
one), never through the add-on registry; this file is what the add-on list shows."""

from typing import Optional

from services.localization import overview_script


class OllamaWriter:
    def write(self, prompt: str, max_chars: int, ctx) -> Optional[str]:
        return overview_script.ollama_generate(ctx.settings["model"])(prompt, max_chars)
