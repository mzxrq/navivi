"""The built-in Kokoro voice. services/tts/make_tts_client builds it directly; this file is what the add-on list shows."""

from services.tts.clients import KokoroTTSClient

__all__ = ["KokoroTTSClient"]
