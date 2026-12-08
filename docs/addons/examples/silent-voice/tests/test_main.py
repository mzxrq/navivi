"""The add-on's own test: `python main.py addon_check` runs everything in tests/ with pytest."""

import asyncio
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from main import SilentVoice  # noqa: E402


def test_a_line_is_as_long_as_its_text_takes(tmp_path):
    voice = SilentVoice(output_dir=tmp_path, settings={"secondsPerCharacter": 0.1})
    path = asyncio.run(voice.generate_speech("x" * 20, "a.wav"))
    with wave.open(path) as wav:
        assert round(wav.getnframes() / wav.getframerate(), 2) == 2.0
