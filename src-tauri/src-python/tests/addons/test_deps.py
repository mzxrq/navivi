import pytest

from services.addons import deps
from services.addons.manifest import Manifest, ManifestError


def _manifest(**kw):
    return Manifest("robot", "Robot", "1", "voice", None, "main:Robot", 1, {}, **kw)


def test_packages_go_to_uv_and_the_browser_only_when_missing(monkeypatch):
    calls = []
    monkeypatch.setattr(deps, "_run", lambda cmd, what: calls.append(cmd))
    monkeypatch.setattr(deps.runtime_paths, "uv_exe", lambda: "uv")
    monkeypatch.setattr(deps, "browser_installed", lambda: False)
    deps.install_requirements(_manifest(python_deps=("pypdf>=4",), requires_browser=True))
    assert calls[0][:3] == ["uv", "pip", "install"] and calls[0][-1] == "pypdf>=4"
    assert calls[1][-3:] == ["--only-shell", "chromium"][-3:] or "chromium" in calls[1]
    calls.clear()
    monkeypatch.setattr(deps, "browser_installed", lambda: True)
    deps.install_requirements(_manifest(requires_browser=True))
    assert calls == []


def test_missing_uv_is_a_clear_error(monkeypatch):
    monkeypatch.setattr(deps.runtime_paths, "uv_exe", lambda: None)
    with pytest.raises(ManifestError, match="uv was not found"):
        deps.install_requirements(_manifest(python_deps=("pypdf",)))
