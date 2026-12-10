"""Voice library actions for the frontend (main.py tts_voice_* / tts_voices_list).

Each takes the JSON payload dict and returns a JSON-able dict; failures come
back as {"success": False, "error": ...} so the UI gets a readable message."""

import asyncio
import re
from typing import Any, Callable, Dict

from services import ollama_setup
from services.tts import voices

PREVIEW_TEXT = "こんにちは。この声で、旅の案内をお届けします。"

VOICE_ACTIONS = ("tts_voices_list", "tts_voice_add", "tts_voice_delete", "tts_voice_preview", "tts_engines", "tts_cache_info", "tts_cache_clear", "tts_install_kokoro", "tts_install_qwen3", "tts_install_irodori", "comfyui_install", "ollama_install")


def _required(payload: Dict[str, Any], field: str) -> Any:
    if not payload.get(field):
        raise ValueError(f"Missing field: {field}")
    return payload[field]


def voices_list(_payload: Dict[str, Any]) -> Dict[str, Any]:
    return {"success": True, "voices_dir": str(voices.voices_dir()), "voices": voices.list_voices()}


def voice_add(payload: Dict[str, Any]) -> Dict[str, Any]:
    voice = voices.add_voice(
        _required(payload, "path"), payload.get("id") or None, replace=bool(payload.get("replace"))
    )
    return {"success": True, "voice": voice}


def voice_delete(payload: Dict[str, Any]) -> Dict[str, Any]:
    voice_id = _required(payload, "id")
    if not voices.delete_voice(voice_id):
        raise FileNotFoundError(f"Voice '{voice_id}' was not found.")
    return {"success": True, "id": voice_id}


def engines(_payload: Dict[str, Any]) -> Dict[str, Any]:
    """What the Voice tab needs to offer the fast engine: whether it is set up and the voices it has."""
    from services import system_runtime, tuning
    from services.engine_setup import pick_backend
    from services.addons.packaged import installed
    from services.tts.ttsengine import KokoroTTSClient
    from services.vdoprocessing import comfyui_setup

    return {
        "success": True,
        "vc_runtime": system_runtime.vc_runtime_installed(),
        "irodori": _packaged(installed("irodori")),
        "qwen3": _packaged(installed("qwen3")),
        "comfyui": {"ready": comfyui_setup.is_ready(), "nvidia": pick_backend() == "cu128"},
        "kokoro": {
            "ready": KokoroTTSClient.is_ready(),
            "english_ready": KokoroTTSClient.english_ready(),
            "default_voice": tuning.KOKORO_VOICE,
            "voices": [{"id": vid, "label": label} for vid, label in tuning.KOKORO_VOICES.items()],
        },
    }


def cache_info(_payload: Dict[str, Any]) -> Dict[str, Any]:
    from services.tts import phrase_cache

    return {"success": True, **phrase_cache.info()}


def cache_clear(_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Only the shared spoken-line cache: narration already in a project folder is untouched."""
    from services.tts import phrase_cache

    return {"success": True, **phrase_cache.clear()}


def install_kokoro(_payload: Dict[str, Any]) -> Dict[str, Any]:
    from services.addons.builtin.kokoro.kokoro_setup import install_kokoro as run

    return run()


def _packaged(client: Any) -> Dict[str, bool]:
    return {"installed": client is not None, "ready": client is not None and client.is_ready()}


def _install_packaged(engine: str) -> Dict[str, Any]:
    from services.tts.errors import TTSNotReady
    from services.tts.ttsengine import engine_class

    try:
        return engine_class(engine).install()
    except TTSNotReady as error:
        return {"success": False, "error": str(error)}


def install_irodori(_payload: Dict[str, Any]) -> Dict[str, Any]:
    return _install_packaged("irodori")


def install_qwen3(_payload: Dict[str, Any]) -> Dict[str, Any]:
    return _install_packaged("qwen3")


def install_comfyui(_payload: Dict[str, Any]) -> Dict[str, Any]:
    from services.vdoprocessing.comfyui_setup import install_comfyui as run

    return run()


def voice_preview(payload: Dict[str, Any]) -> Dict[str, Any]:
    """`tts`: a project's whole voice settings (the dictionary's Listen), else engine/voice/speed/quality.
    `new_take`: skip the phrase cache, so every press is a fresh take."""
    import hashlib

    from services import tuning
    from services.tts.ttsengine import make_tts_client

    tts = payload.get("tts") if isinstance(payload.get("tts"), dict) else None
    if tts is None:
        engine = str(payload.get("engine") or tuning.TTS_ENGINE_DEFAULT)
        voice = str(payload.get("voice") or "").strip()
        if engine != "kokoro" and not voices.voice_exists(voice):
            raise FileNotFoundError(f"Voice '{voice}' was not found.")
        tts = {"engine": engine, "voice": voice, "kokoro_voice": voice}
        if payload.get("speed") is not None:
            tts["speed"] = payload["speed"]
        if payload.get("quality"):
            tts["quality"] = payload["quality"]
    out_dir = voices.voices_dir() / ".preview"
    out_dir.mkdir(parents=True, exist_ok=True)  # a fresh install has no voices folder yet
    client =make_tts_client({"tts": tts, "hardware_spec_override": payload.get("hardware")}, out_dir)
    client.bypass_cache = bool(payload.get("new_take"))
    config = client.config
    text = str(payload.get("text") or PREVIEW_TEXT).strip()
    if isinstance(payload.get("entry"), dict):  # a dictionary word, spelled for the voice the way a narration line spells it
        from services.vdoprocessing.videopipeline.audio_step import apply_pronunciation_dictionary

        entry = payload["entry"]
        text = apply_pronunciation_dictionary(str(entry.get("word") or "").strip(), [entry]) or text
    voice = str(config.voice)
    # One file per word, so playing one never overwrites another mid-play.
    word = f"_{hashlib.sha256(text.encode()).hexdigest()[:8]}" if payload.get("entry") else ""
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", f"{config.engine}_{voice}{word}")
    # Server left running on purpose: the next preview is fast, the idle watchdog stops it.
    path = asyncio.run(client.generate_speech(text, f"{safe}.wav"))
    return {"success": True, "voice": voice, "speed": config.speed, "text": text, "path": path}


_HANDLERS: Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]] = {
    "tts_voices_list": voices_list,
    "tts_voice_add": voice_add,
    "tts_voice_delete": voice_delete,
    "tts_voice_preview": voice_preview,
    "tts_engines": engines,
    "tts_cache_info": cache_info,
    "tts_cache_clear": cache_clear,
    "tts_install_kokoro": install_kokoro,
    "tts_install_qwen3": install_qwen3,
    "tts_install_irodori": install_irodori,
    "comfyui_install": install_comfyui,
    "ollama_install": ollama_setup.install_ollama,
}


def run_voice_action(action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return _HANDLERS[action](payload or {})
    except (ValueError, FileNotFoundError, FileExistsError) as exc:
        return {"success": False, "error": str(exc)}
    except Exception as exc:  # e.g. the TTS server failed to start
        return {"success": False, "error": f"{type(exc).__name__}: {exc}"}
