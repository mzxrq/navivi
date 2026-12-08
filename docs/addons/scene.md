# Scenes (`kind: "scene"`)

**Status, honestly: third-party scene add-ons cannot be loaded yet.** The `scene` kind is accepted in `addon.json` and `addon_check` verifies a
class against the protocol, but the render only runs the built-in scenes below (`scene_list.py` says: "only the built-in scenes can be listed").
This page documents the interfaces and the built-in scene list; the loading of add-on scenes is future work.

## The interfaces (`services/addon_sdk/protocols.py`)

```python
class Scene(Protocol):
    def plan(self, ctx: SceneContext) -> ScenePlan: ...              # cheap: is this scene part of this video?
    def render(self, ctx: SceneContext, plan: ScenePlan) -> list[Clip]: ...   # clips in play order; none = could not be made

@dataclass
class SceneContext:       # project_dir, config_path, settings (the project's), force, shared (a note board between scenes)
@dataclass
class ScenePlan:          # enabled, narration_starts_in_previous
@dataclass
class Clip:               # path, kind, duration, audio_path, audio_offset, subtitle_path, subtitles, texts,
                          # extra_audio_path/_volume, audio_start, fade_into_next_seconds
```

A `Clip` carries everything the timeline needs, already worked out: its length, narration, captions (`subtitles`: `{start, end, text}` in seconds from the
clip's start) and on-screen `texts`. A scene never raises for a missing result; it returns no clips and the video goes on without it.

## The built-in scenes

`services/vdoprocessing/videopipeline/scenes.py` has `IntroScene`, `OverviewScene`, `LegsScene`, `AttractionsScene`, `FinaleScene`,
`OutroScene` and `SubCourseScene`; `run(scene, ctx)` returns a scene's clips or none when its plan says it is not part of the video.
They wrap the steps that already made the clips, so a project's video did not change.

## The project's `scenes` list

`services/vdoprocessing/videopipeline/scene_list.py` decides which scenes make up the video and in what order. In `job_config.json`:

```json
"scenes": [
  {"use": "navivi.intro"},
  {"use": "navivi.overview"},
  {"use": "navivi.legs"},
  {"use": "navivi.finale"},
  {"use": "navivi.outro"},
  {"use": "navivi.sub-course"}
]
```

- Allowed `use` values: `navivi.intro`, `navivi.overview`, `navivi.legs`, `navivi.finale`, `navivi.outro`, `navivi.sub-course`
  (the attraction clips are placed beside the legs, so they are not an entry).
- Without `scenes` the list is built from the settings (`enable_intro`, `enable_outro`, `enable_finale`, a sub path) and is exactly the video made before the list existed.
- The order of the list is the order of the video. Rules: `navivi.overview` and `navivi.legs` cannot be left out; `navivi.intro`, if listed, comes right before `navivi.overview` (its voice starts on the intro);
  `navivi.sub-course`, if listed, is last; no scene twice. A bad list stops the run with a message naming the entry.
- The settings still switch a scene off (`enable_outro: false` makes no outro, even if listed).
