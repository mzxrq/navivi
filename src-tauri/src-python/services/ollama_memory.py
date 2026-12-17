# Notes: .agents/pymap/services/ollama_memory.md

import httpx

from services.logger.logger import setup_logger

logger = setup_logger("OllamaMemory")

OLLAMA_URL = "http://127.0.0.1:11434"


def unload_ollama_models(base_url: str = OLLAMA_URL, timeout: float = 3.0) -> list:
    try:
        loaded = httpx.get(f"{base_url}/api/ps", timeout=timeout).json().get("models", [])
    except Exception:
        return []
    unloaded = []
    for model in loaded:
        name = model.get("model") or model.get("name")
        if not name:
            continue
        try:
            httpx.post(f"{base_url}/api/generate", json={"model": name, "keep_alive": 0}, timeout=timeout)
            unloaded.append(name)
        except Exception as exc:
            logger.info("Could not unload %s from Ollama (%s).", name, exc)
    if unloaded:
        logger.info("Unloaded %s from Ollama to free memory for the render.", ", ".join(unloaded))
    return unloaded
