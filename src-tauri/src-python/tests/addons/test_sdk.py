import ast
from pathlib import Path

import pytest

from services import addon_sdk
from services.addon_sdk import ClipEffect, VoiceEngine
from services.addons import manifest

SDK = Path(addon_sdk.__file__).parent


def test_the_sdk_imports_nothing_from_the_rest_of_the_app():
    for source in SDK.glob("*.py"):
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            for name in names:
                assert not name.startswith(("services.", "tests")) or name.startswith("services.addon_sdk"), (
                    f"{source.name} imports {name}")


def test_the_manifest_and_the_sdk_share_one_api_number():
    assert manifest.API_VERSION == addon_sdk.API_VERSION == 1


@pytest.mark.parametrize("engine", ["irodori", "kokoro", "qwen3"])
def test_the_builtin_voice_clients_are_voice_engines_unchanged(tmp_path, monkeypatch, engine):
    from services.tts.clients import make_tts_client

    monkeypatch.setattr("services.tts.clients.KokoroTTSClient.require_voice", classmethod(lambda cls, voice: None))
    client = make_tts_client({"tts": {"engine": engine}}, tmp_path)
    assert isinstance(client, VoiceEngine)


class _Silent:
    bypass_cache = False

    async def generate_speech(self, text, output_filename=None):
        return "x.wav"

    def stop_server(self):
        pass


class _Zoom:
    def render(self, photo, seconds, out, ctx):
        return out


def test_a_plain_class_with_the_methods_satisfies_an_interface_and_one_without_does_not():
    assert isinstance(_Silent(), VoiceEngine) and isinstance(_Zoom(), ClipEffect)
    assert not isinstance(_Zoom(), VoiceEngine) and not isinstance(_Silent(), ClipEffect)
    assert not isinstance(object(), VoiceEngine)
