# Notes: .agents/pymap/services/addons/builtin/ollama/main.md

from typing import Optional

from services.localization import overview_script


class OllamaWriter:
    def write(self, prompt: str, max_chars: int, ctx) -> Optional[str]:
        return overview_script.ollama_generate(ctx.settings["model"])(prompt, max_chars)
