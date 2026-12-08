"""The two example add-ons in docs/addons/examples are the SDK's own tests (docs/ADDON_PLAN.md Phase 2.5): installed
the way a user would and run through the real voice and photo-effect paths."""

import asyncio
import json
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import pytest

from services.addons import loader
from services.tts import clients
from services.vdoprocessing import clips

EXAMPLES = Path(__file__).resolve().parents[4] / "docs" / "addons" / "examples"


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "Addons"
    shutil.copytree(EXAMPLES, folder)
    (folder / loader.ENABLED_FILE).write_text(json.dumps({"enabled": ["silent-voice", "slow-zoom"]}), encoding="utf-8")
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(folder))
    yield folder
    for name in [n for n in sys.modules if n.startswith("navivi_addon_")]:
        del sys.modules[name]


def test_silent_voice_speaks_silence_as_long_as_the_text(home, tmp_path):
    client = clients.make_tts_client({"tts": {"engine": "silent-voice", "addon": {"secondsPerCharacter": 0.1}}}, tmp_path)
    path = asyncio.run(client.generate_speech("x" * 50, "line.wav"))
    with wave.open(path) as wav:
        assert wav.getnframes() / wav.getframerate() == pytest.approx(5.0)
        assert set(wav.readframes(100)) == {0}


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="needs ffmpeg")
def test_slow_zoom_makes_a_clip_of_the_asked_length(home, tmp_path):
    photo = tmp_path / "p.jpg"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x480:d=1",
                    "-frames:v", "1", str(photo)], check=True)
    out = tmp_path / "clip.mp4"
    assert clips.render(clips.Request(str(photo), str(out), 2.0, "addon:slow-zoom")) == str(out)
    seconds = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
        capture_output=True, encoding="utf-8").stdout)
    assert seconds == pytest.approx(2.0, abs=0.2)
