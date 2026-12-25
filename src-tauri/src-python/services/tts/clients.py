# Notes: .agents/pymap/services/tts/clients.md

from __future__ import annotations

import asyncio
import hashlib
import itertools
import os
import random
import subprocess
import uuid
import wave
from pathlib import Path
from typing import Any, ClassVar, Dict, Final, List, Optional, Tuple

import httpx

from services import runtime_paths, tuning
from services.addons import packaged
from services.logger.logger import setup_logger
from services.projectfiles import replace_into, write_atomic
from services.runtime_paths import server_environ
from services.tts import japanese_names, phrase_cache
from services.tts.artifacts import cut_off_ratio, remove_stray_bursts, shorten_word_gaps, trim_edge_silence
from services.tts.audio_processor import DEFAULT_OUTPUT_DIR, AudioProcessor
from services.tts.errors import TTSNotReady
from services.tts.ffmpeg_tools import FFmpegManager
from services.tts.server_client import DEFAULT_SERVER_PORT, _LocalServerClient
from services.tts.text_split import chunk_limits, split_text_for_tts
from services.tts.tts_config import TTSConfig, addon_voice, tts_config_from_settings

logger = setup_logger("TTSEngine")

VENV_ENGINE_START_TIMEOUT_SECONDS = 300.0

# Engines whose code is an add-on package (the repo's addons/ folder), by what to call them when missing.
PACKAGED_VOICES = {"irodori": "natural voice (Irodori)", "qwen3": "balanced voice (Qwen3)"}


def _wav_seconds(path) -> float:
    """0 when it cannot be read."""
    try:
        with wave.open(str(path), "rb") as w:
            return w.getnframes() / w.getframerate()
    except (wave.Error, EOFError, OSError):
        return 0.0


class ServerVoiceClient(_LocalServerClient):

    _ENGINE: ClassVar[str] = ""

    _server_process: Optional[subprocess.Popen] = None

    # [NOTE] [TTS] A forced regeneration ("Redo voice") must not get the same stored take back, so it skips the read; it still writes the new one.
    bypass_cache: bool = False
    pieces_dir: Optional[Path] = None
    pieces_voice: Optional[dict] = None
    redo_texts: frozenset = frozenset()
    posts: int = 0  # requests answered by the server, not by the line cache
    spoken_pieces: List[Tuple[str, float, float]] = []  # the last file's text, piece by piece, and where each is in it
    _takes_of: List[Tuple[str, int]] = []
    spoken_chars: int = 0  # the characters behind them, a retake not counted again
    # A line -> the spelling whose retake fixed a misread place name in it (name_check), for later retakes of that line.
    _names_spelled: Dict[str, str] = {}

    def __init__(
        self,
        output_dir: Path = DEFAULT_OUTPUT_DIR,
        base_url: str = f"http://127.0.0.1:{DEFAULT_SERVER_PORT}/v1/audio/speech",
        config: Optional[TTSConfig] = None,
        settings: Optional[Dict[str, Any]] = None,  # the add-on SDK passes it; these voices read `config`
    ):
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.base_url = base_url
        self.config = config or TTSConfig()

    # --- one request ------------------------------------------------------

    async def _post_speech(self, payload: Dict[str, Any]) -> bytes:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.base_url, json=payload, timeout=httpx.Timeout(tuning.TTS_REQUEST_TIMEOUT_SECONDS, connect=10.0),
            )

            if response.status_code != 200:
                error_msg = f"API request failed with status {response.status_code}: {response.text}"
                logger.error(error_msg)
                raise Exception(error_msg)

            self._touch_activity()
            self.posts += 1
            return response.content

    def _cached_line(self, key: str) -> Optional[bytes]:
        return None if self.bypass_cache else phrase_cache.get(key)

    def _voice_sha256(self) -> Optional[str]:
        from services.tts import voices

        path = voices.voice_file(self.config.voice)
        return voices._sha256(path) if path else None

    # --- one chunk: retakes for cut-off words, misread names, wrong pitch ---

    async def _speak_chunk(self, text: str, split: bool = True) -> List[bytes]:
        best: Optional[Tuple[float, bytes]] = None
        bypass = self.bypass_cache
        try:
            for attempt in range(tuning.TTS_CUTOFF_RETAKES + 1):
                self.bypass_cache = bypass or attempt > 0
                audio = await self.call_api(text)
                ratio = cut_off_ratio(audio)
                if ratio <= tuning.TTS_CUTOFF_RATIO:
                    return [await self._with_pitch_matched(text, await self._with_names_heard(text, audio))]
                logger.warning("TTS take %d ends mid-word (%.2f): %s", attempt + 1, ratio, text)
                if best is None or ratio < best[0]:
                    best = (ratio, audio)
        finally:
            self.bypass_cache = bypass
        if split:
            halves = split_text_for_tts(text, max(tuning.TTS_MIN_CHUNK_CHARS, len(text) // 2), tuning.TTS_MIN_CHUNK_CHARS)
            if len(halves) > 1:
                logger.warning("TTS speaking the chunk in %d parts instead.", len(halves))
                takes: List[bytes] = []
                for half in halves:
                    takes += await self._speak_chunk(half, split=False)
                return takes
        logger.warning("TTS kept a take that still ends mid-word (%.2f): %s", best[0], text)
        return [best[1]]

    async def _with_names_heard(self, text: str, audio: bytes) -> bytes:
        from services.tts import name_check

        if not tuning.TTS_NAME_CHECK or not name_check.expected_names(text):
            return audio
        # The take kept for this exact text + first take last time: a cached line is not checked and retaken on every run.
        settled_key = phrase_cache.cache_key({"names_checked": text, "take": hashlib.sha256(audio).hexdigest()}, None)
        settled = self._cached_line(settled_key)
        if settled is not None:
            return settled
        best = await self._best_heard_take(text, audio, name_check)
        phrase_cache.put(settled_key, best)
        return best

    async def _best_heard_take(self, text: str, audio: bytes, name_check: Any) -> bytes:
        original = text
        missing = await asyncio.to_thread(name_check.misheard_names, audio, text)
        best = (len(missing), audio)
        bypass = self.bypass_cache
        try:
            for attempt in range(tuning.TTS_NAME_RETAKES):
                if not best[0]:
                    break
                logger.warning("TTS retake %d for misread place names: %s", attempt + 1, ", ".join(missing))
                self.bypass_cache = True
                text = name_check.spell_out(text, missing)
                take = await self.call_api(text)
                if cut_off_ratio(take) > tuning.TTS_CUTOFF_RATIO:
                    continue
                missing = await asyncio.to_thread(name_check.misheard_names, take, text)
                if len(missing) < best[0]:
                    best = (len(missing), take)
                    self._names_spelled[original] = text
        finally:
            self.bypass_cache = bypass
        return best[1]

    async def _with_pitch_matched(self, text: str, audio: bytes) -> bytes:
        """`audio`, or the retake whose dictionary words best follow their high/low patterns (pitch_accent.py)."""
        from services.tts import pitch_accent

        wanted = pitch_accent.wanted(text)
        if not wanted:
            return audio
        settled = lambda take: phrase_cache.cache_key({"pitch_checked": text, "wanted": wanted, "take": hashlib.sha256(take).hexdigest()}, None)  # noqa: E731
        cached = self._cached_line(settled(audio))
        if cached is not None:
            return cached
        spoken = self._names_spelled.get(text, text)  # a retake keeps the spelling that fixed a misread name
        kana = await asyncio.to_thread(pitch_accent.sentence_kana, spoken)
        best = (await asyncio.to_thread(pitch_accent.score_take, audio, kana, wanted), audio)
        takes, bypass = [audio], self.bypass_cache
        try:
            for attempt in range(tuning.TTS_PITCH_RETAKES):
                if best[0] >= 1:
                    break
                logger.warning("TTS retake %d for high/low (%.2f): %s", attempt + 1, best[0], text)
                self.bypass_cache = True
                take = await self.call_api(spoken)
                takes.append(take)
                if cut_off_ratio(take) > tuning.TTS_CUTOFF_RATIO:
                    continue
                s = await asyncio.to_thread(pitch_accent.score_take, take, kana, wanted)
                if s > best[0]:
                    best = (s, take)
        finally:
            self.bypass_cache = bypass
        # The first take and the last retake (what the line cache now holds) both map to the kept one.
        for take in {takes[0], takes[-1]}:
            phrase_cache.put(settled(take), best[1])
        return best[1]

    # --- a whole text -> one wav file --------------------------------------

    def _remove_stray_bursts(self, path: Path) -> None:
        if self._ENGINE in tuning.TTS_STRAY_BURST_ENGINES:
            remove_stray_bursts(str(path))

    async def _speak_redoing(self, chunk: str) -> List[bytes]:
        """Speaks `chunk`, skipping the take cache when the editor picked it to be spoken anew."""
        bypass = self.bypass_cache
        self.bypass_cache = bypass or chunk in self.redo_texts
        try:
            return await self._speak_chunk(chunk)
        finally:
            self.bypass_cache = bypass

    async def _speak_text(self, text: str) -> List[bytes]:
        """Every take of `text`, chunk by chunk; the sentences are kept beside the file for the editor."""
        chunks = split_text_for_tts(text, *chunk_limits(text))
        if len(chunks) > 1:
            logger.info("TTS text of %d characters split into %d chunk(s).", len(text), len(chunks))
        from services.tts import voice_pieces

        # A forced remake still keeps the sentences locked in the editor.
        kept = voice_pieces.load(self.pieces_dir, self.pieces_voice, locked_only=self.bypass_cache) if self.pieces_dir else {}
        takes: List[bytes] = []
        pieces = []
        for chunk in chunks or [text]:
            chunk_takes = None if chunk in self.redo_texts else kept.get(chunk)
            if chunk_takes is None:
                before = self.posts
                chunk_takes = await self._speak_redoing(chunk)
                self.spoken_chars += len(chunk) if self.posts > before else 0
            pieces.append((chunk, chunk_takes))
            takes += chunk_takes
        self._takes_of = [(chunk, len(chunk_takes)) for chunk, chunk_takes in pieces]
        if self.pieces_dir:
            voice_pieces.save(self.pieces_dir, self.pieces_voice, pieces)
        return takes

    def _polish_takes(self, takes: List[bytes]) -> List[bytes]:
        """Trims each take's edge silence and, for Kokoro's English voices, shortens the gaps between words."""
        takes = [
            trim_edge_silence(t, tuning.TTS_EDGE_SILENCE_KEEP_SECONDS, tuning.TTS_EDGE_SILENCE_DB) for t in takes
        ]
        if self._ENGINE == "kokoro" and tuning.kokoro_language(self.config.voice) != "j" and tuning.TTS_WORD_GAP_SECONDS:
            takes = [shorten_word_gaps(t, *tuning.TTS_WORD_GAP_SECONDS, tuning.TTS_EDGE_SILENCE_DB) for t in takes]
        return takes

    @staticmethod
    def _write_parts(takes: List[bytes], file_path: Path, parts: List[str]) -> Tuple[Optional[int], Optional[int]]:
        sample_rate: Optional[int] = None
        channels: Optional[int] = None
        for i, take in enumerate(takes):
            part = file_path.with_name(f"{file_path.stem}.part{i:02d}.wav")
            with open(part, "wb") as f:
                f.write(take)
            parts.append(str(part))
            if sample_rate is None:  # once is enough, every part shares the server's format
                sample_rate, channels = FFmpegManager.get_audio_format(str(part))
        return sample_rate, channels

    @staticmethod
    def _interleave_gaps(
        processor: AudioProcessor, parts: List[str], gaps: List[str], file_path: Path,
        sample_rate: Optional[int], channels: Optional[int],
    ) -> List[str]:
        interleaved: List[str] = []
        for i, part in enumerate(parts):
            interleaved.append(part)
            if i < len(parts) - 1:
                gap_seconds = random.uniform(
                    tuning.TTS_SENTENCE_GAP_MIN_SECONDS, tuning.TTS_SENTENCE_GAP_MAX_SECONDS
                )
                gap_path = str(file_path.with_name(f"{file_path.stem}.gap{i:02d}.wav"))
                processor.make_silent_audio(
                    gap_seconds, gap_path,
                    sample_rate=sample_rate or 44100, channels=channels or 1,
                    as_wav=True,
                )
                gaps.append(gap_path)
                interleaved.append(gap_path)
        return interleaved

    def _join_takes(self, takes: List[bytes], file_path: Path) -> List[Tuple[float, float]]:
        """Joins several takes, with short pauses between them, into `file_path`; returns where each one is in it."""
        processor = AudioProcessor(output_dir=self.output_dir)
        parts: List[str] = []
        gaps: List[str] = []
        try:
            sample_rate, channels = self._write_parts(takes, file_path, parts)
            interleaved = self._interleave_gaps(processor, parts, gaps, file_path, sample_rate, channels)
            joined = file_path.with_name(f".{file_path.stem}.joining{file_path.suffix}")
            processor.concatenate_files(interleaved, str(joined))
            replace_into(joined, file_path)
            self._remove_stray_bursts(file_path)
            edges = list(itertools.accumulate((_wav_seconds(p) for p in interleaved), initial=0.0))
            return list(zip(edges[::2], edges[1::2]))
        finally:
            for p in parts + gaps:
                Path(p).unlink(missing_ok=True)

    async def generate_speech(
        self, text: str, output_filename: Optional[str] = None
    ) -> str:
        """Generates speech audio and saves it to a local WAV file."""
        filename = output_filename or f"{uuid.uuid4()}.wav"
        file_path = self.output_dir / filename

        takes = self._polish_takes(await self._speak_text(text))
        if len(takes) == 1:
            write_atomic(file_path, takes[0])
            self._remove_stray_bursts(file_path)
            at = [(0.0, _wav_seconds(file_path))]
        else:
            at = self._join_takes(takes, file_path)
        self.spoken_pieces = []
        for chunk, count in self._takes_of if all(end > start for start, end in at) else []:
            self.spoken_pieces.append((chunk, at[0][0], at[count - 1][1]))
            at = at[count:]
        return str(file_path)


class VenvVoiceClient(ServerVoiceClient):

    _SERVER_SCRIPT: ClassVar[str] = ""
    _SERVER_PORT: ClassVar[int] = 0
    _SETUP_HINT: ClassVar[str] = ""
    _SERVER_START_TIMEOUT_SECONDS: ClassVar[float] = VENV_ENGINE_START_TIMEOUT_SECONDS
    _IDLE_TIMEOUT_SECONDS: ClassVar[float] = 600.0

    @classmethod
    def is_ready(cls) -> bool:
        return cls._SERVER_VENV_PYTHON.exists() and cls._READY_FILE.exists()

    def _missing_server_message(self) -> str:
        return self._SETUP_HINT

    def _spawn_server(self, port: int, popen_kwargs: Dict[str, Any]) -> subprocess.Popen:
        log_file = open(self._SERVER_DIR / "server.log", "ab")
        proc = subprocess.Popen(
            [
                str(self._SERVER_VENV_PYTHON), str(self.server_script()),
                "--host", "127.0.0.1", "--port", str(port), "--idle-seconds", str(int(self._IDLE_TIMEOUT_SECONDS)),
            ],
            cwd=str(self._SERVER_DIR),
            env={**server_environ(), "PYTHONIOENCODING": "utf-8", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1", **self._server_env()},
            stdout=log_file,
            stderr=subprocess.STDOUT,
            **popen_kwargs,
        )
        log_file.close()  # the child has its own copy of the handle
        return proc

    def _server_env(self) -> Dict[str, str]:
        return {}

    def _start_idle_watchdog(self, server_pid: int) -> None:
        pass  # the server stops itself after --idle-seconds without a request

    async def _post_starting_the_server(self, payload: Dict[str, Any]) -> bytes:
        try:
            return await self._post_speech(payload)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            await self._ensure_server_running()
            return await self._post_speech(payload)


class KokoroTTSClient(VenvVoiceClient):
    """The fast engine: Kokoro, a small model with fixed voices (no cloning): Japanese, and American and British English."""

    _SERVER_DIR: Final[Path] = runtime_paths.engine_dir("Kokoro-TTS")
    _SERVER_VENV_PYTHON: Final[Path] = runtime_paths.venv_python(_SERVER_DIR)
    _ACTIVITY_FILE: Final[Path] = _SERVER_DIR / ".last_active"
    _PIDFILE: Final[Path] = _SERVER_DIR / ".server.pid"
    _READY_FILE: Final[Path] = _SERVER_DIR / ".ready"
    _ENGLISH_READY_FILE: Final[Path] = _SERVER_DIR / ".ready_en"  # the English voices and language data are in
    _PROCESS_MARKER: ClassVar[str] = "kokoro_server"
    _SERVER_NAME: ClassVar[str] = "Kokoro TTS"
    _SERVER_SCRIPT: ClassVar[str] = "kokoro_server.py"
    _ENGINE: ClassVar[str] = "kokoro"
    _SERVER_PORT: ClassVar[int] = tuning.KOKORO_PORT
    _SETUP_HINT: ClassVar[str] = "The fast voice (Kokoro) is not set up yet. Open Settings > Voice and press Set up fast voice."
    _server_process: Optional[subprocess.Popen] = None

    def __init__(
        self,
        output_dir: Path = DEFAULT_OUTPUT_DIR,
        base_url: str = f"http://127.0.0.1:{tuning.KOKORO_PORT}/v1/audio/speech",
        config: Optional[TTSConfig] = None,
    ):
        super().__init__(output_dir=output_dir, base_url=base_url, config=config or TTSConfig(engine="kokoro", voice=tuning.KOKORO_VOICE, model="kokoro", caption=None))

    @classmethod
    def server_script(cls) -> Path:
        return Path(__file__).parents[1] / "addons" / "builtin" / "kokoro" / cls._SERVER_SCRIPT

    def _voice_sha256(self) -> Optional[str]:
        return None  # the voice is built into the model

    @classmethod
    def english_ready(cls) -> bool:
        return cls.is_ready() and cls._ENGLISH_READY_FILE.exists()

    @classmethod
    def require_voice(cls, voice: str) -> None:
        """Raises, with what to do, when `voice` speaks English and the English voices are not set up."""
        if tuning.kokoro_language(voice) != "j" and not cls.english_ready():
            raise TTSNotReady(
                f"The voice '{voice}' speaks English, which the fast voice does not have yet. "
                "Open Settings > Voice and press Add English voices."
            )

    async def call_api(self, text: str) -> bytes:
        self.require_voice(self.config.voice)
        if tuning.kokoro_language(self.config.voice) != "j":
            text = japanese_names.mark(text)
        payload = {"input": text, "voice": self.config.voice, "speed": self.config.speed}
        named = {"ja_names": japanese_names.RULE_VERSION} if "](ja:" in text else {}  # /sounds/ are in the text itself
        key = phrase_cache.cache_key({"engine": "kokoro", **payload, **named}, None)
        cached = self._cached_line(key)
        if cached is not None:
            logger.info("TTS line served from the cache (%d characters).", len(text))
            return cached
        audio = await self._post_starting_the_server(payload)
        phrase_cache.put(key, audio)
        return audio


def qwen3_language(text: str) -> str:
    from services.localization.localization import is_japanese

    return "Japanese" if is_japanese(text) else "English"


def qwen3_device() -> str:
    """Where the Qwen3 server runs its model: NAVIVI_TTS_DEVICE, else tuning.QWEN3_DEVICE ("auto" means the GPU)."""
    device = (os.environ.get("NAVIVI_TTS_DEVICE") or tuning.QWEN3_DEVICE).strip().lower()
    return "cpu" if device == "cpu" else "cuda"


def _addon_client(manifest: Any, config: Any, settings: Optional[Dict[str, Any]], output_dir: Path) -> Any:
    import json

    from services.addon_sdk import VoiceEngine
    from services.addons.loader import load
    from services.addons.manifest import ManifestError, settings_for
    from services.tts.voices import voice_fingerprint

    values = settings_for(manifest, ((settings or {}).get("tts") or {}).get("addon"))
    client = load(manifest)(output_dir=output_dir, settings=values)
    if not isinstance(client, VoiceEngine):
        raise ManifestError(f"{manifest.id}: not a voice engine (it needs generate_speech, stop_server and bypass_cache)")
    if not hasattr(client, "config"):
        client.config = config
    digest = hashlib.sha1(json.dumps(values, sort_keys=True).encode("utf-8")).hexdigest()[:8]
    client._voice_fingerprint = voice_fingerprint(
        config.voice, config.speed, None, f"{manifest.id}@{manifest.render_version}-{digest}")
    return client


def engine_class(engine: str) -> type:
    """The client class of `engine`; raises with what to do when its package is missing."""
    if engine == "kokoro":
        return KokoroTTSClient
    found = packaged.installed(engine)
    if found is None:
        raise TTSNotReady(
            f"The {PACKAGED_VOICES.get(engine, engine)} is an add-on that is not installed or is switched off. "
            "Open Settings > Add-ons to install it and switch it on, or choose another voice in Settings > Voice."
        )
    return found


def make_tts_client(settings: Optional[Dict[str, Any]], output_dir: Path) -> ServerVoiceClient:
    """The client for the project's engine (settings.tts.engine)."""
    config = tts_config_from_settings(settings)
    manifest = addon_voice(config.engine)
    if manifest is not None:
        return _addon_client(manifest, config, settings, output_dir)
    client_class = engine_class(config.engine)
    if client_class is KokoroTTSClient:
        KokoroTTSClient.require_voice(config.voice)  # stop before the run, not as silent narration halfway through
    return client_class(output_dir=output_dir, config=config)


def stop_all_tts_servers() -> None:
    KokoroTTSClient.stop_server()
    for engine in PACKAGED_VOICES:
        found = packaged.installed(engine)
        if found is not None:
            found.stop_server()
