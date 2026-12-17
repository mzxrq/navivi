# services/tts/tts_config.py

Notes moved out of `services/tts/tts_config.py`, by the name they explain (first line numbers as of the move).

## TTSConfig

Narration-synthesis parameters sent to the Irodori TTS server.

Covers the request's named fields (model/voice/speed/response_format)
directly; anything beyond that — the server's ~30 advanced sampling
knobs (cfg_scale, seed, chunking, ...) — goes through `extra_options`
and is forwarded verbatim as the request's `irodori` sub-object, so this
class doesn't have to mirror each one by hand to stay "fully configurable".
Built once per client/call (frozen, validated up front) rather than
re-validated on every request.

## tts_config_from_settings

Builds a TTSConfig from job_config.json's settings.

Reads settings.tts.engine/voice/kokoro_voice/speed/quality and hardware_spec_override;
an unknown value falls back to its tuning.py default with a warning.
