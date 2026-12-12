"""The team's add-on packages (repo `addons/`), loaded the way the app loads an installed one."""

import importlib.util
from pathlib import Path

from services.addons.loader import load
from services.addons.manifest import read_manifest

PACKAGES = Path(__file__).parents[3] / "addons"


def package(addon_id: str) -> type:
    return load(read_manifest(PACKAGES / addon_id), check_enabled=False)


IrodoriTTSClient = package("irodori")
Qwen3TTSClient = package("qwen3")
irodori = __import__("sys").modules[IrodoriTTSClient.__module__]
qwen3 = __import__("sys").modules[Qwen3TTSClient.__module__]
CLASSES = {"online-ai": package("online-ai"), "irodori": IrodoriTTSClient, "qwen3": Qwen3TTSClient, "wan": package("wan"), "ltx": package("ltx")}
ltx = __import__("sys").modules[CLASSES["ltx"].__module__]


def server_module(name: str = "qwen3_server"):
    """The Qwen3 server script, imported under its own name (only stdlib imports at the top)."""
    spec = importlib.util.spec_from_file_location(name, PACKAGES / "qwen3" / "qwen3_server.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
