"""Voices through the add-on registry (docs/ADDON_PLAN.md Phase 2.2)."""

import asyncio
import json
import shutil
import sys
from pathlib import Path

import pytest

from services import addons, tuning
from services.addons import loader, packaged
from services.addons.manifest import ManifestError, read_manifest
from services.tts import clients
from services.tts.errors import TTSNotReady
from services.tts.tts_config import addon_voice_ids, tts_config_from_settings
from services.vdoprocessing.videopipeline.audio_step import _client_fingerprint
from tests.addons.test_manifest import make
from tests.voice_packages import PACKAGES

REAL_BUILTIN = Path(addons.__file__).parent / "builtin"
REAL_INSTALLED = packaged.installed  # before conftest replaces it
ROBOT = """
from pathlib import Path


class Robot:
    bypass_cache = False

    def __init__(self, output_dir, settings):
        self.output_dir, self.settings = Path(output_dir), settings

    async def generate_speech(self, text, output_filename=None):
        path = self.output_dir / (output_filename or "x.wav")
        path.write_bytes(b"RIFF" + bytes([self.settings["loudness"]]))
        return str(path)

    def stop_server(self):
        pass


class NotAVoice:
    def __init__(self, output_dir, settings):
        pass
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "Addons"
    folder.mkdir()
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(folder))
    yield folder
    for name in [n for n in sys.modules if n.startswith("navivi_addon_")]:
        del sys.modules[name]


def _robot(home, render_version=1, entry="main:Robot"):
    shutil.rmtree(home / "robot", ignore_errors=True)
    folder = make(home, "robot", {
        "id": "robot", "name": "Robot", "version": "1.0.0", "api": 1, "kind": "voice", "entry": entry,
        "renderVersion": render_version,
        "settings": {"loudness": {"type": "number", "default": 3, "min": 0, "max": 9}}})
    (folder / "main.py").write_text(ROBOT, encoding="utf-8")
    (home / loader.ENABLED_FILE).write_text(json.dumps({"enabled": ["robot"]}), encoding="utf-8")


def test_kokoro_is_the_only_built_in_voice_and_the_default(monkeypatch):
    monkeypatch.setattr(addons, "BUILTIN_DIR", REAL_BUILTIN)
    found = {i: m for i, m in addons.found().addons.items() if m.kind == "voice"}
    assert sorted(found) == ["kokoro"] and loader.load(found["kokoro"]) is clients.KokoroTTSClient
    assert tts_config_from_settings({}).engine == "irodori"  # an older project, never re-voiced
    assert tts_config_from_settings({"tts": {"engine": "nope"}}).engine == "kokoro" == tuning.TTS_ENGINE_DEFAULT
    assert addon_voice_ids() == []  # built-ins are not "add-on voices"


def test_a_user_folder_cannot_take_over_the_builtin_voice_or_its_server(home, monkeypatch):
    monkeypatch.setattr(addons, "BUILTIN_DIR", REAL_BUILTIN)
    folder = make(home, "kokoro", {"id": "kokoro", "name": "K", "version": "1.0.0", "api": 1, "kind": "voice",
                                   "entry": "main:Robot"})
    (folder / "kokoro_server.py").write_text("raise SystemExit", encoding="utf-8")

    found = addons.found()
    assert str(folder) in found.problems and found.addons["kokoro"].folder == REAL_BUILTIN / "kokoro"
    assert clients.KokoroTTSClient.server_script() == REAL_BUILTIN / "kokoro" / "kokoro_server.py"


@pytest.mark.parametrize("engine", ["irodori", "qwen3"])
def test_a_packaged_voice_installs_switches_on_and_runs_from_its_own_folder(home, tmp_path, monkeypatch, engine):
    """The real lookup, not the conftest stand-in."""
    monkeypatch.setattr(packaged, "installed", REAL_INSTALLED)
    with pytest.raises(TTSNotReady, match="Settings > Add-ons"):
        clients.make_tts_client({"tts": {"engine": engine}}, tmp_path / "a")
    monkeypatch.delitem(sys.modules, f"navivi_addon_{engine}.main", raising=False)  # load the installed copy, not the repo's
    shutil.copytree(PACKAGES / engine, home / engine, ignore=shutil.ignore_patterns("__pycache__"))
    with pytest.raises(TTSNotReady):  # installed but not switched on
        clients.make_tts_client({"tts": {"engine": engine}}, tmp_path / "b")
    (home / loader.ENABLED_FILE).write_text(json.dumps({"enabled": [engine]}), encoding="utf-8")
    client = clients.make_tts_client({"tts": {"engine": engine}}, tmp_path / "c")
    assert client._ENGINE == engine
    if engine == "qwen3":
        assert client.server_script() == home / engine / "qwen3_server.py" and client.server_script().is_file()


def test_an_enabled_voice_addon_is_built_with_its_checked_settings(home, tmp_path):
    _robot(home)
    client = clients.make_tts_client({"tts": {"engine": "robot", "addon": {"loudness": 7, "extra": 1}}}, tmp_path)

    assert client.settings == {"loudness": 7}  # checked against the manifest: "extra" is gone
    assert Path(asyncio.run(client.generate_speech("hello", "a.wav"))).read_bytes() == b"RIFF\x07"
    assert client.config.engine == "robot"
    out_of_range = clients.make_tts_client({"tts": {"engine": "robot", "addon": {"loudness": 99}}}, tmp_path)
    assert out_of_range.settings == {"loudness": 3}  # a value outside the schema is the default


def test_a_voice_addon_that_is_not_enabled_stops_the_run_and_never_runs(home, tmp_path):
    _robot(home)
    (home / loader.ENABLED_FILE).unlink()
    with pytest.raises(ManifestError, match="robot: this add-on is not enabled"):
        clients.make_tts_client({"tts": {"engine": "robot"}}, tmp_path)
    assert not [n for n in sys.modules if n.startswith("navivi_addon_robot")]


def test_the_config_accepts_an_addon_voice_without_importing_it(home):
    _robot(home)
    (home / loader.ENABLED_FILE).unlink()
    assert tts_config_from_settings({"tts": {"engine": "robot"}}).engine == "robot"
    assert addon_voice_ids() == ["robot"]


def test_an_unknown_engine_still_falls_back_to_the_default(home):
    assert tts_config_from_settings({"tts": {"engine": "nope"}}).engine == tuning.TTS_ENGINE_DEFAULT


def test_a_class_that_is_not_a_voice_engine_is_refused(home, tmp_path):
    _robot(home, entry="main:NotAVoice")
    with pytest.raises(ManifestError, match="not a voice engine"):
        clients.make_tts_client({"tts": {"engine": "robot"}}, tmp_path)


def test_changing_the_addons_settings_or_render_version_remakes_narration(home, tmp_path):
    def fingerprint(render_version, loudness):
        _robot(home, render_version)
        for name in [n for n in sys.modules if n.startswith("navivi_addon_")]:
            del sys.modules[name]
        client = clients.make_tts_client({"tts": {"engine": "robot", "addon": {"loudness": loudness}}}, tmp_path)
        return _client_fingerprint(client)

    first = fingerprint(1, 3)
    assert first["engine"].startswith("robot@1-")
    assert fingerprint(1, 3) == first
    assert fingerprint(1, 4) != first and fingerprint(2, 3) != first


def test_the_voice_preview_reads_the_config_of_an_addon_voice(home, tmp_path):
    _robot(home)
    manifest = read_manifest(home / "robot")
    assert manifest.runs_code
    from services.cli.voice_commands import voice_preview

    reply = voice_preview({"tts": {"engine": "robot"}, "text": "hi"})
    assert reply["success"] and reply["path"].endswith("robot_" + reply["voice"] + ".wav")
