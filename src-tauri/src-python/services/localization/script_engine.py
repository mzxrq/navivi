"""Which model drafts the overview narration: the project's online provider when it picked one
(settings.ai_provider, see the online-ai add-on), else the local Ollama model: settings.overview_script_model when set (an override), else the
one picked in Settings > AI models (settings.ai_model), else the default."""

from typing import Callable, Optional, Tuple

from services.addons import packaged
from services.logger.logger import setup_logger

logger = setup_logger("ScriptEngine")

DEFAULT_SCRIPT_MODEL = "schroneko/gemma-2-2b-jpn-it"

Generate = Callable[[str, int], Optional[str]]


def script_generator(settings: Optional[dict]) -> Tuple[Generate, str]:
    """(generate, a label for logs and the result: the model's name, with its provider when online)."""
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
