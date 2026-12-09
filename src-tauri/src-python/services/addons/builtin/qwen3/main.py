"""The built-in Qwen3 voice. services/tts/make_tts_client builds it directly; this file is what the add-on list shows."""

from services.tts.clients import Qwen3TTSClient

__all__ = ["Qwen3TTSClient"]
