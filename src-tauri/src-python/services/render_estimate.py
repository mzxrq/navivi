# Notes: .agents/pymap/services/render_estimate.md

import os
import subprocess
from typing import Dict, List

from services.logger.logger import setup_logger
from services.render_pieces import Piece

logger = setup_logger("RenderEstimate")

# Which row of the app's list each kind of piece belongs to.
_ROW = {"voice": "tts", "voice_start": "tts", "photo": "upscale", "clip": "attraction", "overview": "route", "leg": "route",
        "intro": "intro", "ending": "intro", "outro": "intro", "export": "export"}
# pipeline.STAGES id -> the same rows.
_STAGE_ROW = {"gps": "gps", "narration": "tts", "subtitles": "subtitles", "photos": "upscale", "attractions": "attraction",
              "route": "route", "finish": "intro"}
_ALWAYS_MADE = ("intro", "outro", "export")

# Seconds per unit (characters, photos, seconds of 1080p video) for pieces this PC has not made yet.
REFERENCE_RATES: Dict[str, float] = {
    "photo|gpu": 2.4, "photo|cpu": 3.3, "clip": 6.0, "clip|still": 0.5, "clip|shots": 18.0, "clip|ltx": 18.0, "clip|refit": 0.2, "clip|footage": 0.3,
    "intro": 2.3, "overview": 1.6, "leg": 4.7, "ending": 14.4, "outro": 2.5, "export": 0.7,
    "stage|gps": 2.0, "stage|narration": 6.7, "stage|subtitles": 1.0, "stage|photos": 4.1, "stage|attractions": 8.4,
    "stage|route": 25.0, "stage|finish": 2.1,
}
_IDLE_SECONDS = 1.0
_LOW, _HIGH = 0.7, 1.5  # around a rate this PC has not measured
_CHARS_PER_REQUEST = 30


def _gpu() -> dict:
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=4,
        ).stdout.strip().splitlines()
        if out:
            name, mem = [p.strip() for p in out[0].split(",")[:2]]
            return {"name": name, "vram_gb": round(float(mem) / 1024, 1)}
    except Exception as exc:
        logger.info("No GPU reading from nvidia-smi (%s).", exc)
    return {"name": None, "vram_gb": 0.0}


def hardware_profile() -> dict:
    cores = os.cpu_count() or 4
    ram = None
    try:
        import psutil

        ram = round(psutil.virtual_memory().total / 2**30, 1)
    except Exception as exc:
        logger.info("Could not read the RAM size (%s).", exc)
    gpu = _gpu()
    return {"cpu_cores": cores, "ram_gb": ram, "gpu": gpu["name"], "vram_gb": gpu["vram_gb"]}


def cpu_narration_seconds(requests: int, chars: int, steps: int, latent_saved: bool) -> float:
    """Narration time of the Irodori voice on a CPU: fixed work per request plus work that grows with the text."""
    from services import tuning

    c, scale = tuning.TTS_CPU_COST, steps / tuning.TTS_BASE_STEPS
    per_request = c["request_fixed"] + c["request_sampling"] * scale + (0 if latent_saved else c["reference_encode"])
    return requests * per_request + chars * (c["char_sampling"] * scale + c["char_decode"])


def kokoro_narration_seconds(requests: int, chars: int) -> float:
    """Narration time of the fast voice: loading the model once, then a little per request and per character."""
    from services import tuning

    c = tuning.KOKORO_COST
    return c["startup"] + requests * c["request"] + chars * c["char"] if requests else 0.0


def qwen3_narration_seconds(requests: int, chars: int) -> float:
    """Narration time of the balanced voice: loading the model once, then a fixed part per request and a part that grows with the text."""
    from services import tuning

    c = tuning.QWEN3_COST
    return c["startup"] + requests * c["request"] + chars * c["char"] if requests else 0.0


def _voice_seconds(variant: str, chars: float, gpu: bool) -> float:
    """One narration by a voice this PC has not been timed with; loading its model is counted apart (voice_start)."""
    from services import tuning

    engine, _, quality = variant.partition(":")
    requests = max(1, round(chars / _CHARS_PER_REQUEST))
    if engine == "kokoro":
        return kokoro_narration_seconds(requests, chars) - tuning.KOKORO_COST["startup"]
    if engine == "qwen3":
        return qwen3_narration_seconds(requests, chars) - tuning.QWEN3_COST["startup"]
    if gpu:
        return chars * 0.12
    preset = tuning.TTS_QUALITY_PRESETS.get(quality) or tuning.TTS_QUALITY_PRESETS[tuning.TTS_QUALITY_DEFAULT]
    return cpu_narration_seconds(requests, chars, int(preset.get("num_steps", tuning.TTS_BASE_STEPS)), True)


def _start_seconds(engine: str) -> float:
    from services import tuning

    return {"kokoro": tuning.KOKORO_COST, "qwen3": tuning.QWEN3_COST}.get(engine, {}).get("startup", 40.0)


def _reference_seconds(piece: Piece, gpu: bool) -> float:
    from services.speed_test import scale

    return _reference_pc_seconds(piece, gpu) * scale(piece.kind)


def _reference_pc_seconds(piece: Piece, gpu: bool) -> float:
    if piece.kind == "voice":
        return _voice_seconds(piece.variant, piece.units, gpu)
    if piece.kind == "voice_start":
        return _start_seconds(piece.variant) * piece.units
    rate = REFERENCE_RATES.get(f"{piece.kind}|{piece.variant}") or REFERENCE_RATES[piece.kind]
    width, x, height = piece.variant.partition("x")
    size = int(width) * int(height) / (1920 * 1080) if x and width.isdigit() and height.isdigit() else 1.0
    return rate * piece.units * size


class _Total:
    """Seconds per row of the list, with how far off each may be."""

    def __init__(self) -> None:
        self.rows = dict.fromkeys(("gps", "tts", "subtitles", "upscale", "attraction", "route", "intro", "export"), 0.0)
        self.low = self.high = 0.0

    def add(self, row: str, seconds: float, measured: bool) -> None:
        self.rows[row] += seconds
        self.low += seconds * (1 if measured else _LOW)
        self.high += seconds * (1 if measured else _HIGH)


def _total(found: List[Piece], gpu: bool, data: dict) -> _Total:
    from services import render_timings

    total = _Total()
    for piece in found:
        rate, samples = render_timings.rate(piece.kind, piece.variant, data)
        total.add(_ROW[piece.kind], rate * piece.units if samples else _reference_seconds(piece, gpu), bool(samples))
    busy = {_ROW[p.kind] for p in found}
    for stage, row in _STAGE_ROW.items():
        # What a stage does around its pieces: starting, waiting, joining.
        seconds, samples = render_timings.rate("stage", f"{stage}:{'made' if row in busy else 'idle'}", data)
        total.add(row, seconds if samples else REFERENCE_RATES[f"stage|{stage}"] if row in busy else _IDLE_SECONDS, bool(samples))
    return total


def estimate(project_config_path: str) -> dict:
    """How long the next render takes, and (`full_…`) one that makes everything again."""
    from services import render_timings, speed_test
    from services.render_pieces import pieces

    found, data, hw = pieces(project_config_path), render_timings.load(), hardware_profile()
    making = [p for p in found if p.make]
    now, full = (_total(some, bool(hw["gpu"]), data) for some in (making, found))
    return {
        "success": True,
        "low_seconds": round(now.low),
        "high_seconds": round(now.high),
        "total_seconds": round(sum(now.rows.values())),
        "stages": {row: round(s, 1) for row, s in now.rows.items()},
        "full_seconds": round(sum(full.rows.values())),
        "full_low_seconds": round(full.low),
        "full_high_seconds": round(full.high),
        "full_stages": {row: round(s, 1) for row, s in full.rows.items()},
        "nothing_new": all(p.kind in _ALWAYS_MADE for p in making),
        "needs_speed_test": not speed_test.is_done() and any(
            not render_timings.rate(p.kind, p.variant, data)[1] for p in found),
        "hardware": hw,
    }
