"""Which model drafts the overview narration: the project's online provider when it picked one
(settings.ai_provider, see the online-ai add-on), else the local Ollama model: settings.overview_script_model when set (an override), else the
one picked in Settings > AI models (settings.ai_model), else the default."""

import json
import re
from typing import Callable, Optional, Tuple

from services import addons
from services.addons import packaged
from services.logger.logger import setup_logger

logger = setup_logger("ScriptEngine")

DEFAULT_SCRIPT_MODEL = "schroneko/gemma-2-2b-jpn-it"

Generate = Callable[[str, int], Optional[str]]


def style_instruction(settings: Optional[dict], prompt: str) -> str:
    """The one line a "narration-style" add-on (settings.ai_narration_style) adds in the prompt's language; "" for none."""
    ident = (settings or {}).get("ai_narration_style")
    folder = addons.data_folders("narration-style").get(ident) if ident else None
    if folder is None:
        return ""
    try:
        said = json.loads((folder / "style.json").read_text(encoding="utf-8-sig")).get("instruction", {})
    except (OSError, ValueError):
        return ""
    text = said.get("ja" if re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", prompt) else "en", "") if isinstance(said, dict) else ""
    return text if isinstance(text, str) else ""


def script_generator(settings: Optional[dict]) -> Tuple[Generate, str]:
    """(generate, a label for logs and the result: the model's name, with its provider when online)."""
    generate, label = _generator(settings)

    def styled(prompt: str, max_chars: int) -> Optional[str]:
        line = style_instruction(settings, prompt)
        return generate(f"{prompt}\n\n{line}" if line else prompt, max_chars)

    return (styled if (settings or {}).get("ai_narration_style") else generate), label


def _generator(settings: Optional[dict]) -> Tuple[Generate, str]:
    writer = packaged.installed("online-ai")
    if writer is not None:
        online = writer().generator(settings)
        if online:
            return online
    elif (settings or {}).get("ai_provider") not in (None, "", "ollama"):
        logger.warning("The online AI add-on is not available: using the local model instead.")

    from services.localization.overview_script import ollama_generate

    settings = settings or {}
    model = settings.get("overview_script_model") or settings.get("ai_model") or DEFAULT_SCRIPT_MODEL
    return ollama_generate(model), model
