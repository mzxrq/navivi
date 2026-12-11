# Video Logo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Put the user's transparent PNG in a chosen corner of every frame of the exported video.

**Architecture:** The setting is saved with the project (`settings.logo`) and copied into the export options of `timeline.json`. The exporter lays the PNG over the joined video in the same encode that burns captions, or in a pass of its own when nothing else burns.

**Tech Stack:** React + TypeScript, Python, FFmpeg.

**Spec:** `docs/superpowers/specs/2026-12-11-video-logo-design.md`

## Global Constraints

- `settings.logo = { file, corner, size }`; `corner` is `"top-left" | "top-right" | "bottom-left" | "bottom-right"`, default `top-right`.
- `size` is the logo width in percent of the video width: 3 to 25, default 8. Shape kept.
- Margin is fixed: 24 px on a 1080-high frame, scaled (`tuning.LOGO_MARGIN_PX = 24`).
- No logo: the export command is the same as today.
- A missing or unreadable file: export without the logo, with a warning.
- Worktree from `origin/main`. The spec is git-ignored: copy it in, or `git add -f` it.
- Edit with Edit/Write only, no patch scripts. Commits carry no Co-Authored-By line.
- English UI strings, then `npm run extract && npm run compile` and fill in the ja translations.

## Review Focus

- Clips with different color tags: the logo stays to the last frame.
- Captions off and no texts: the logo still appears.
- A tall PNG: it keeps its shape and stays on the frame.
- A path with Japanese characters or spaces: it works.
- Logo removed after an earlier export: the next export has none.

---

### Task 1: Exporter draws the logo

**Files:**
- Modify: `src-tauri/src-python/services/vdoprocessing/vdoexporter.py` (`burn_subtitles` ~L1390, `_finish_timeline_output` ~L1325, `concat_from_timeline` ~L1214)
- Modify: `src-tauri/src-python/services/vdoprocessing/videopipeline/pipeline.py` (`render_from_timeline` ~L472)
- Modify: `src-tauri/src-python/services/tuning.py`
- Test: `src-tauri/src-python/tests/test_export_logo.py`

**Interfaces:**
- Produces: `logo_overlay(logo: dict, frame_w: int, frame_h: int) -> Tuple[int, str]` = (logo width in px, overlay position); `burn_subtitles(input_video_path, subtitle_file_path: Optional[str], output_video_path, style=None, on_progress=None, pictures=None, logo: Optional[dict] = None)`; `timeline_data["logo"] = {"file", "corner", "size"} | None`.

- [ ] **Step 1: Write the failing tests** (reuse the `clips` fixture style of `tests/test_export_options.py`, black 320x240 clips and a small solid red PNG)

```python
def test_logo_overlay_positions():
    assert logo_overlay({"corner": "top-left", "size": 10}, 1920, 1080) == (192, "24:24")
    assert logo_overlay({"corner": "top-right", "size": 10}, 1920, 1080) == (192, "W-w-24:24")
    assert logo_overlay({"corner": "bottom-left", "size": 10}, 1920, 1080) == (192, "24:H-h-24")
    assert logo_overlay({"corner": "bottom-right", "size": 10}, 1920, 1080) == (192, "W-w-24:H-h-24")

def test_logo_overlay_bad_values_fall_back():
    assert logo_overlay({"corner": "middle", "size": 99}, 1000, 1080) == (250, "W-w-24:24")
    assert logo_overlay({"size": "x"}, 1000, 1080) == (80, "W-w-24:24")
```

ffmpeg tests (`needs_ffmpeg`):
- `test_logo_is_on_first_and_last_frame_without_captions`: export two clips with `burn_subtitles=False`; the pixel inside the top-right corner is red at t=0.1 and t=1.9; duration is within 0.1 s of the export without a logo.
- `test_logo_with_captions`: same with `burn_subtitles=True`.
- `test_logo_survives_color_range_change`: second clip encoded full range (`-color_range pc`); red at t=1.9.
- `test_missing_logo_file_warns_and_exports`: output exists, no red, and `warn_user` was called with `"logo"`.
- `test_render_from_timeline_reads_project_logo`: `job_config.json` has `settings.logo` with a relative file in a folder named `ロゴ test`; `timeline.json` has no `logo` key; the logo shows. With `"logo": null` in `timeline.json`, it does not.

- [ ] **Step 2: Run** `python -m pytest tests/test_export_logo.py -q` from `src-tauri/src-python`. Expected: FAIL, `logo_overlay` not defined.

- [ ] **Step 3: Implement**
  - `logo_overlay`: size clamped to 3..25 (non-number: 8), unknown corner: `top-right`, margin `round(LOGO_MARGIN_PX * frame_h / 1080)`.
  - `burn_subtitles`: with a logo, add `-loop 1 -i <png>`, scale it to the width (`scale=<w>:-1`), overlay it **after** the subtitles filter with `shortest=1`, and add `-reinit_filter 0` (see the comment at ~L1428: without it a still picture vanishes where the joined clips change color tags). Frame size from `_video_size` of the joined video, else 1920x1080.
  - `_finish_timeline_output`: burn when `cues or texts or pictures or logo`; write the `.ass` only when there is something to write. A failed burn with a logo warns `"logo"`.
  - `concat_from_timeline`: a logo counts as `burning` for the progress split.
  - `pipeline.py`: add `_project_logo(project_dir) -> Optional[dict]` beside `_project_caption_style`; use it only when `"logo"` is not a key of `timeline_data`; resolve `file` against the project.

- [ ] **Step 4: Run** `python -m pytest tests/test_export_logo.py tests/test_export_options.py tests/test_timeline_export.py -q`. Expected: PASS.

- [ ] **Step 5: Commit** `feat: draw a project logo on every frame of the export`

### Task 2: Settings and warning in the app

**Files:**
- Modify: `src/types/index.ts` (`ProjectSettings`)
- Modify: `src/features/editor/model.ts` (`ExportOptions` ~L439, `exportOptionsFrom` ~L455, `toManifest` ~L470)
- Modify: `src/components/ui/settings/AppearanceTab.tsx` (new "Logo" section)
- Modify: `src/utils/pipelineLog.ts:42-52`, `src/components/ui/render/RenderWarnings.tsx`
- Modify: `.agents/CODEMAP.md`
- Test: `tests/features/editor/exportLogo.test.ts`

**Interfaces:**
- Consumes: Task 1's `timeline.json` key `logo`.
- Produces: `interface VideoLogo { file: string; corner: "top-left" | "top-right" | "bottom-left" | "bottom-right"; size: number }`; `ProjectSettings.logo?: VideoLogo`.

- [ ] **Step 1: Write the failing test**

```ts
const logo = { file: "assets/image/mark.png", corner: "top-right" as const, size: 8 };
expect(exportOptionsFrom({ logo }).logo).toEqual(logo);
expect(exportOptionsFrom({}).logo).toBeNull();
expect(toManifest("p", emptyTimeline(), undefined, { logo }).logo).toEqual(logo);
expect(toManifest("p", emptyTimeline(), undefined, { logo: null }).logo).toBeNull();
```

Add to the existing pipeline log tests: a `"logo"` warning is kept.

- [ ] **Step 2: Run** `npm test -- exportLogo`. Expected: FAIL.

- [ ] **Step 3: Implement**
  - Model: `logo` in options and manifest. `null` is written on purpose, so a removed logo is not brought back from an old save.
  - UI: choose a PNG (`open`, extension `png`), copy with `copy_asset_file` into `<project>/assets/image`, store the project-relative path with `useUpdateProject`. Corner: `Segmented` with 4 options. Size: `Slider` 3 to 25. A remove button. Disabled with a reason while `metadata.directory_path` is empty.
  - Warning text: "The logo could not be added. The video has no logo."

- [ ] **Step 4: Run** `npm test && npx tsc --noEmit && npm run extract && npm run compile`. Expected: pass.

- [ ] **Step 5: Check by hand** in `npm run tauri dev`: choose a PNG, export from the editor, and quick-export from the render screen; both videos show it. "Export for sharing" keeps the PNG (`assets/image` is always included).

- [ ] **Step 6: Commit** `feat: choose a video logo, its corner and size`
