"""Example voice add-on: "reads" every line as silence as long as the text would take to say.
Useful for timing a video before spending GPU time on a real voice. Needs only the standard library."""

import wave
from pathlib import Path


class SilentVoice:
    bypass_cache = False

    def __init__(self, output_dir, settings):
        self.output_dir = Path(output_dir)
        self.seconds_per_character = float(settings["secondsPerCharacter"])

    async def generate_speech(self, text, output_filename=None):
        self.output_dir.mkdir(parents=True, exist_ok=True)
        path = self.output_dir / (output_filename or f"silent_{abs(hash(text)) % 10**8}.wav")
        rate = 24000
        frames = int(max(0.3, len(text) * self.seconds_per_character) * rate)
        with wave.open(str(path), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(b"\x00\x00" * frames)
        return str(path)

    def stop_server(self):
        pass  # nothing is held
