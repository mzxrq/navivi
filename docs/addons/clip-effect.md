# Photo effects (`kind: "clip-effect"`)

An effect turns one photo of a stop into a video clip (a zoom, a drift...). A stop's photo move is a preset string; an
effect add-on's preset is `addon:<id>` (for example `addon:slow-zoom`), listed with the other moves in the stop editor once the add-on is enabled.

## The class

`entry` names a class the core calls with no arguments, once per photo (never per frame):

```python
class ClipEffect(Protocol):
    def render(self, photo: Path, seconds: float, out: Path, ctx: Context) -> Path: ...
```

Write an MP4 of about `seconds` to `out` and return it. `ctx` (the SDK's `Context`) is all you get: `ctx.work_dir` (an empty scratch folder, cleaned
afterwards), `ctx.settings` (your settings), `ctx.progress.show(text)` (a line in the render log) and `ctx.cancelled()`.

Rules that follow from how results are cached:

- The result is cached under your id, `renderVersion`, and the photo's bytes. Make the output depend on nothing else, and raise `renderVersion` when you change the look.
- Raise an error with a plain message if you cannot make the clip. The stop then has no clip (never a different move than the one picked) and the log names your add-on.
- Per-project values for effect settings are not wired yet: the manifest defaults are used.
- The SDK does not hand you the app's own ffmpeg: find it yourself (the example uses `shutil.which("ffmpeg")`).

## Example

`docs/addons/examples/slow-zoom/`: a steady zoom into the photo with ffmpeg's `zoompan`. `tests/addons/test_example_addons.py` runs it
through the real photo-clip path (`clips.render` with preset `addon:slow-zoom`) and checks the length; `addon_check` makes a 1-second clip from a
generated test photo (it needs ffmpeg on PATH, otherwise the check says "skipped").
