# Voice add-ons (`kind: "voice"`)

A voice turns a line of text into a WAV file. Pick it in the voice settings of a project; its settings form is built from `addon.json`
and stored in `settings.tts.addon`; the project's engine is `settings.tts.engine` = your add-on's id.

## The class

`entry` names a class. The core calls `Engine(output_dir=Path, settings=dict)` and expects the `VoiceEngine` protocol from
`services/addon_sdk/protocols.py` (a class needs the methods, no base class):

```python
class VoiceEngine(Protocol):
    bypass_cache: bool                      # the core sets it to ask for a fresh take
    async def generate_speech(self, text: str, output_filename: str | None = None) -> str: ...
    def stop_server(self) -> None: ...      # free what you hold (GPU memory); called between stages, safe twice
```

- `generate_speech` writes a WAV into `output_dir` (use `output_filename` when given) and returns its path.
- `settings` is already checked against your manifest; every key has a value.
- Change `version`/`renderVersion` or a setting and Navivi makes the narration again: they are part of the voice's fingerprint.
- A voice that is not enabled is an error before the render, never a silent switch to another voice.

## Example

`docs/addons/examples/silent-voice/` (manifest, `main.py`, a `tests/` folder). It "reads" every line as silence as long as the text would take.
It is installed and run through `make_tts_client` by `tests/addons/test_example_addons.py`, and `addon_check` on it reports:

```
manifest ok - silent-voice 1.0.0 (voice)
load ok - SilentVoice imported
protocol ok - VoiceEngine: generate_speech, stop_server, bypass_cache
sample line ok - check.wav, 1.44 s
tests ok - 1 passed
```

The three built-in voices (`services/addons/builtin/{irodori,qwen3,kokoro}`) are add-ons of the same shape: a manifest plus a `main.py` that re-exports the client.
