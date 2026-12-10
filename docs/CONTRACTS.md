# Public contracts

What an add-on, a script or a refactor must not break: the `timeline.json` file, the `main.py` command line and the
events Rust sends to the window. Checked against the code on 2026-12-09; when you change one of them, change this page
in the same commit. The frame comparison (`tests/framediff*.py`) guards the pictures, this page guards the shapes.

## 1. `timeline.json`

One file per project, at `<project>/timeline.json`. Two writers, one reader.

| Writer | When | Code |
|---|---|---|
| Pipeline | end of `full_pipeline` | `timeline_step.build_timeline` / `build_timeline_from_clips` |
| Editor | on save | `src/features/editor/model.ts::toManifest`, written by `services/projectfs/timeline.ts` |

Reader for export: `pipeline.render_from_timeline` (`main.py render_timeline`). Reader for the editor:
`readTimelineData`. Python writes through `write_json_atomic`; the editor through `writeFileSafely`.

### Shape

```jsonc
{
  "project_name": "…",                 // editor only
  "total_duration_seconds": 123.4,
  "video_tracks": [ Track, … ],         // play order
  "unlinked_audio": [ { "path", "start", "volume" } ],   // editor only: narration placed on its own time
  "subtitles": [ { "start", "end", "text", "style"? } ], // whole-video seconds
  "texts": [ Text, … ],                 // title / place / credit blocks, whole-video seconds
  "burn_subtitles": true,
  "export_height"?: 720,                // editor only, absent = clip size
  "fps"?: 30,                           // editor only, absent = 30
  "save_srt"?: true,                    // editor only
  "caption_style"?: { … },              // absent = the project's saved style
  "music": { "path", "volume", "duck"? } | null,   // editor only
  "editor"?: { "version": 1, "segments", "subtitles", "texts", "music" }   // editor only
}
```

`Track` (both writers): `order`, `clip_name`, `file_path`, `duration` (seconds the clip plays), `audio_path`,
`audio_offset`, `subtitle_path`, `extra_audio_path`, `extra_audio_volume`, `fade_into_next_seconds` (only where there is a
dissolve), `scene` (the add-on id that made the clip; only when set).
Pipeline only: `subtitles` (this clip's cues, clip-relative), `texts`, `audio_start`.
Editor only: `trim_in`, `trim_out` (null = whole clip), `volume`, `muted`, content-shift keys for the outro.

`Text`: `start`, `end`, `title` and `subtitle` (`{text, style?, animation?, delay?, margin_top?}`), optional `kicker`,
`position`, `margin_v`, `align`, `margin_h`, `box`, `animation`, `wipe_out`, `burned_in`, `kind`
(`intro | outro | place | credit`), `picture` (`{path, x, y, width, height, text}`).

### Rules

- Paths: the pipeline writes absolute paths; the editor writes project-relative ones. `render_from_timeline` resolves
  relative paths against the folder of `timeline.json`, and the editor makes absolute ones relative on load.
- **`editor` wins on load.** If `editor.version` equals `EDITOR_VERSION` (1) the editor reads only `editor.*`; otherwise it
  rebuilds from `video_tracks` (`timelineFromPipeline`). Bump `EDITOR_VERSION` only with a migration.
- The editor never overwrites a pipeline timeline with an empty one (`saveTimelineManifest`).
- A key may be added; one may not be renamed or removed, because an old project's file is read by a new build.
  New optional keys are written only when set, so existing timelines stay byte-identical (`scene` does this).
- `tests/golden/` holds a golden timeline. Update it only with `NAVIVI_UPDATE_GOLDENS=1`, and ask first (CLAUDE.md).

## 2. `main.py` command line

`python main.py <command> [payload] [flags]`, cwd `src-tauri/`. Rust passes `<command>` and `<payload>`; a payload too long
for the Windows command line goes on stdin with `NAVIVI_PAYLOAD_STDIN=1`.

**Output.** Stdout ends with one JSON value. On failure it is
`{"success": false, "error", "error_type", "traceback"}` and the exit code is 1. Progress text goes to stderr
(`services/logger/progress.py`); `render_timeline` also writes `EXPORT_PROGRESS <percent>` lines to stderr.

**Flags** (anywhere on the line): `--force` (regenerate), `--retake=[…]` (voice these again), `--no-llm`.

### Whole runs

| Command | Arguments |
|---|---|
| `full_pipeline` | `<job_config.json> [output_dir]`. Calls `tracker.stage()` exactly `PIPELINE_STAGES` (7) times on every path. |
| `render_timeline` | `<timeline.json> [output_video]`; last stdout line is the video path as JSON. |
| `estimate` | `<job_config.json>`; render time estimate. |

### Stage modes: `main.py <job_config.json> <mode> [args]`

Default mode is `overview`. An unknown mode is an error, never a render.

`gps`, `upscale-images`, `map`, `residential`, `leg <NN>`, `tts [waypoint_index]`, `tts-all`, `overview-tts`,
`attraction-tts [i]`, `attraction-tts-all`, `attraction [i]`, `attraction-all`, `attraction-finalize [i]`,
`intro`, `outro`, `subtitle [i]`, `subtitle-all`, `concat [clip paths…]`, `mux <video> <audio> [name]`,
`overview-script`, `leg-scripts`, `overview`.
(`overview` and `map` accept an optional output png path or leg index as the third argument; see `main.py`.)

### Utility commands: `main.py <command> <payload>`

Payload is JSON unless noted. All print one JSON object.

| Group | Commands |
|---|---|
| Text and files | `get_furigana`, `extract_words`, `extract_place_words`, `read_document <path>`, `import_gps_track`, `convert_images` |
| Overview text | `overview_length`, `overview_cues` |
| Fonts, system | `google_fonts_catalog`, `install_google_font`, `list_fonts`, `system_info` |
| Voices | `tts_voices_list`, `tts_voice_add`, `tts_voice_delete`, `tts_voice_preview`, `tts_engines`, `tts_cache_info`, `tts_cache_clear` |
| Installs (own process slot) | `tts_install_kokoro`, `tts_install_qwen3`, `tts_install_irodori`, `comfyui_install`, `ollama_install` |
| Add-ons | `addons_list`, `addon_catalog`, `addon_install`, `addon_install_catalog`, `addon_remove`, `addon_enable`, `addon_check <folder>` (not a JSON payload) |
| Scenes | `scene_list`, `scene_list_check` |

Rust only lets a command run if it is on its list: `UTILITY_MODES` and `INSTALL_MODES` in
`src-tauri/src/commands/python.rs`. A new read-only command has to be added there too.

## 3. Tauri

### Commands (`invoke`)

| Command | Does |
|---|---|
| `run_python_blueprint({action, payload})` | `action` is the job_config path and `payload` the mode (misleading names). One tracked process; a new call kills the last. |
| `cancel_python_blueprint` | Kills it. |
| `run_python_utility({action, payload})` | Read-only `UTILITY_MODES`; does not touch the tracked process. |
| `run_python_install` / `cancel_python_install` | `INSTALL_MODES`, own slot, logs as `install-log`. |
| `start_render({configPath, force?})` / `cancel_render` | `full_pipeline`. |
| `export_video({projectDir})` / `cancel_export` | `render_timeline` on `<projectDir>/timeline.json`. |

### Events (`listen`)

| Event | Payload | Sent by | Meaning |
|---|---|---|---|
| `render-log` | string | `start_render` | one stdout line |
| `render-error` | string | `start_render` | one stderr line (the progress tracker lives here) |
| `render-finish` | `"Success" \| "Failed" \| "Cancelled"` | `start_render`, `cancel_render` | sent after the last log line of a run |
| `export-progress` | number, 0–100 | `export_video` | from `EXPORT_PROGRESS` lines |
| `render-complete` | none | `export_video` | export succeeded |
| `install-log` | string | `run_python_install` | one stderr line of an install |
| `setup-log` | string | first-run runtime setup | one line |
| `setup-step` | `{index, total, title}` | first-run runtime setup | 1-based |

The window turns `render-log` / `render-error` into rows in `src/utils/pipelineLog.ts`; a changed stage title or a new
stage means updating `pipeline.STAGES`, which Python sends first as one stderr line `NAVIVI_STAGES [{"id", "label"}, ...]`, and `useStageLabels` in `PipelineLogPanel.tsx`.
