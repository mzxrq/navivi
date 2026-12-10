"""The built-in Ollama writer listed as a script-writer add-on (phase 7 plan, 7.4c)."""

from pathlib import Path
from types import SimpleNamespace

from services import addons
from services.addon_sdk import ScriptWriter
from services.addons import loader
from services.addons.manifest import settings_for
from services.localization import overview_script, script_engine
from tests.addons.test_manifest import make

REAL_BUILTIN = Path(addons.__file__).parent / "builtin"


def test_it_asks_the_model_in_its_settings(monkeypatch):
    monkeypatch.setattr(addons, "BUILTIN_DIR", REAL_BUILTIN)
    manifest = addons.found().addons["ollama"]
    writer = loader.load(manifest)()
    assert isinstance(writer, ScriptWriter)
    assert settings_for(manifest, None) == {"model": script_engine.DEFAULT_SCRIPT_MODEL}

    monkeypatch.setattr(overview_script, "ollama_generate",
                        lambda model: lambda prompt, chars: f"{model}|{prompt}|{chars}")
    context = SimpleNamespace(settings=settings_for(manifest, {"model": "qwen3"}))
    assert writer.write("hello", 40, context) == "qwen3|hello|40"


def test_a_user_folder_cannot_take_over_the_writer(monkeypatch, tmp_path):
    monkeypatch.setattr(addons, "BUILTIN_DIR", REAL_BUILTIN)
    home = tmp_path / "Addons"
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(home))
    folder = make(home, "ollama", {"id": "ollama", "name": "O", "version": "1.0.0", "api": 1,
                                   "kind": "script-writer", "entry": "main:Other"})
    found = addons.found()
    assert str(folder) in found.problems and found.addons["ollama"].folder == REAL_BUILTIN / "ollama"
