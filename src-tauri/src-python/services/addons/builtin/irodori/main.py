"""The built-in Irodori voice. services/tts/make_tts_client builds it directly; this file is what the add-on list shows."""

from services.tts.clients import IrodoriTTSClient

__all__ = ["IrodoriTTSClient"]
