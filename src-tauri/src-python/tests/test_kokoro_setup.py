"""The fast voice's installer reaches its end (no network, uv or venv): a missing import in it once passed every test."""

from services import system_runtime, tuning
from services.addons.builtin.kokoro import kokoro_setup


def test_setup_downloads_the_model_and_voices_and_marks_it_ready(monkeypatch, tmp_path):
    python = tmp_path / "python.exe"
    python.write_text("")
    client = kokoro_setup.KokoroTTSClient
    for name, path in (("_SERVER_DIR", tmp_path), ("_SERVER_VENV_PYTHON", python), ("_READY_FILE", tmp_path / ".ready"),
                       ("_ENGLISH_READY_FILE", tmp_path / ".ready_en")):
        monkeypatch.setattr(client, name, path)
    runs = []
    monkeypatch.setattr(system_runtime, "missing_runtime_message", lambda what: None)
    monkeypatch.setattr(kokoro_setup, "_imports_work", lambda p: True)
    monkeypatch.setattr(kokoro_setup, "_install_english_data", lambda p, uv: None)
    monkeypatch.setattr(kokoro_setup, "find_uv", lambda: "uv")
    monkeypatch.setattr(kokoro_setup, "_run", lambda cmd, what: runs.append(cmd))

    result = kokoro_setup.install_kokoro()

    assert result["success"], result
    assert any(f"voices/{tuning.KOKORO_VOICE}.pt" in " ".join(cmd) for cmd in runs)
    assert (tmp_path / ".ready").exists()
