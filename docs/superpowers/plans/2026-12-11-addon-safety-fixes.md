# Add-on Safety Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A core refactor cannot silently break the packaged add-ons, and a user is told when an AI move is replaced because its add-on is missing.

**Architecture:** A test pins every app name and private member the packaged add-ons rely on, so renaming one fails CI. A pure function lists the missing AI packages for a set of stops, and the render entry points report it through the progress tracker so it reaches the on-screen log.

**Tech Stack:** Python, pytest. No new dependencies.

**Spec:** `docs/PYTHON_BACKLOG.md` items A1 (test part) and C3 (warning part)

## Global Constraints

- Do not rename or move any name the add-ons import or access. Add-ons already installed on users' machines use these paths.
- Do not change a file in `addons/`: nothing is republished by this plan.
- `services/addon_sdk` imports nothing from the rest of the app (`tests/addons/test_sdk.py`).
- Clip cache keys do not change (`services/vdoprocessing/clips/__init__.py` docstring).
- Commands run from `src-tauri/src-python`.

**Not in this plan:** moving names into the SDK (it cannot import the app, and an add-on using a new import path fails on older apps, so it needs a minimum-app-version field first), an in-app dialog, and an "install it" button.

## Review Focus

- A project with `photo_clip_engine: "cpu"` and no per-photo ticks: no warning, since no AI clip was wanted.
- A photo ticked for AI in a CPU project: warning.
- Stills, jump cuts and `addon:<id>` presets: no warning from this check.
- A package installed but not enabled: warned, same as not installed.
- An add-on release older than the current source may import other names; the test cannot see it.

---

### Task 1: Pin what packaged add-ons import and access

**Files:**

- Create: `src-tauri/src-python/tests/addons/test_addon_imports.py`

**Interfaces:**

- Consumes: nothing
- Produces: `PINNED: dict[str, set[str]]` (module -> names) and `PINNED_ATTRS: tuple[tuple[str, str], ...]` (module, dotted member path)

- [ ] **Step 1: Write the test**

```python
import ast
import importlib
import importlib.util
from collections import defaultdict
from pathlib import Path

ADDONS = Path(__file__).resolve().parents[4] / "addons"

# Add-ons installed on users' machines import these. Do not rename or move one without keeping the old name.
PINNED = {
    "services": {"install_progress", "runtime_paths", "system_runtime", "tuning"},
    "services.engine_setup": {"TORCH_INDEX", "_run", "find_uv", "pick_backend"},
    "services.gpu_cooldown": {"wait_for_gpu_cooldown"},
    "services.localization.japanese_words": {"spoken_kana"},
    "services.logger.logger": {"setup_logger"},
    "services.projectfiles": {"replace_into"},
    "services.runtime_paths": {"server_environ"},
    "services.tts": {"phrase_cache", "voices"},
    "services.tts.audio_processor": {"DEFAULT_OUTPUT_DIR"},
    "services.tts.clients": {"ServerVoiceClient", "VenvVoiceClient", "qwen3_device", "qwen3_language"},
    "services.tts.errors": {"TTSNotReady"},
    "services.tts.ffmpeg_tools": {"apply_speed"},
    "services.tts.tts_config": {"TTSConfig"},
    "services.tts.ttsengine": {"FFmpegManager"},
    "services.tts.voices": {"voices_dir"},
    "services.vdoprocessing.camera_pan": {"normalize_camera_pan"},
    "services.vdoprocessing.clip_qc": {"forward_push", "read_frames", "read_image", "scene_lost_frame"},
    "services.vdoprocessing.color_match": {"_lab_stats", "correct_frame", "match_clip_to_photo"},
    "services.vdoprocessing.comfyui_i2v_client": {"ComfyUII2VClient"},
    "services.vdoprocessing.jump_cut": {"ai_wide"},
    "services.vdoprocessing.local_pan_generator": {"release_models"},
    "services.vdoprocessing.move_picker": {"pick_for_photo"},
    "services.vdoprocessing.parallax_generator": {"OUT_H", "OUT_W", "generate_parallax_clip", "render_views_to_files"},
    "services.vdoprocessing.shot_marks": {
        "_write_first_shot_end", "close_crop_source_px", "crop_source_px",
        "first_shot_end", "shots_sidecar", "source_size",
    },
    "services.vdoprocessing.sign_lock": {"find_signs"},
    "services.vdoprocessing.videopipeline.upscale_step": {"_download"},
}

# Private attributes/methods accessed directly on imported modules or base classes by packaged add-ons.
PINNED_ATTRS = (
    ("services.tts.voices", "_sha256"),
    ("services.tts.clients", "ServerVoiceClient._cached_line"),
    ("services.tts.clients", "ServerVoiceClient._voice_sha256"),
    ("services.tts.clients", "ServerVoiceClient._post_speech"),
    ("services.tts.clients", "VenvVoiceClient._post_starting_the_server"),
    ("services.vdoprocessing.comfyui_i2v_client", "ComfyUII2VClient._SERVER_DIR"),
    ("services.vdoprocessing.comfyui_i2v_client", "ComfyUII2VClient._submit"),
    ("services.vdoprocessing.comfyui_i2v_client", "ComfyUII2VClient._wait_for_result"),
)


def _imported() -> dict:
    used = defaultdict(set)
    for source in ADDONS.rglob("*.py"):
        if "tests" in source.relative_to(ADDONS).parts:
            continue
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.Import):
                assert not any(a.name.startswith("services") for a in node.names), f"{source}: use 'from ... import'"
            elif (
                isinstance(node, ast.ImportFrom)
                and (node.module or "").split(".")[0] == "services"
                and not node.module.startswith("services.addon_sdk")
            ):
                used[node.module] |= {a.name for a in node.names}
    return dict(used)


def test_the_packaged_addons_import_only_the_pinned_names():
    assert _imported() == PINNED


def test_every_pinned_name_is_still_there():
    for module_name, names in PINNED.items():
        module = importlib.import_module(module_name)
        for name in names:
            assert hasattr(module, name) or importlib.util.find_spec(f"{module_name}.{name}"), f"{module_name}.{name}"


def test_every_pinned_private_member_is_still_there():
    for module_name, dotted in PINNED_ATTRS:
        obj = importlib.import_module(module_name)
        for part in dotted.split("."):
            assert hasattr(obj, part), f"{module_name}.{dotted} (missing {part})"
            obj = getattr(obj, part)
```

- [ ] **Step 2: Run it**

Run: `python -m pytest tests/addons/test_addon_imports.py -v`
Expected: 3 passed (this pins current behavior, so it passes at once).

- [ ] **Step 3: Prove it catches a break**

Temporarily rename `find_signs` in `services/vdoprocessing/sign_lock.py` and `_submit` in `services/vdoprocessing/comfyui_i2v_client.py`, run again, expect both presence tests to FAIL, then undo both renames.

- [ ] **Step 4: Commit**

```bash
git add tests/addons/test_addon_imports.py
git commit -m "test: pin the app names and private members packaged add-ons use"
```

---

### Task 2: Say when an AI move's add-on is missing

**Files:**

- Modify: `src-tauri/src-python/services/vdoprocessing/videopipeline/attraction_step.py` (beside `needs_wan`, and its full-run caller `render_attraction_videos`)
- Modify: `src-tauri/src-python/services/cli/attraction_commands.py` (both `needs_wan` callers: `test_attraction_video` and `test_attraction_videos`)
- Test: `src-tauri/src-python/tests/addons/test_builtin_effects.py`

**Interfaces:**

- Consumes: `clips.package_missing(preset) -> bool`, `_resolve_attraction_prompt`, `_resolve_attraction_ai`, `tracker.note`
- Produces: `missing_ai_packages(waypoints: list, cpu_only: bool = False) -> list[str]`, sorted ids out of `"ltx"`, `"wan"`

- [ ] **Step 1: Write the failing test**

Add `missing_ai_packages` to the existing import from `attraction_step`, then:

```python
def test_a_missing_ai_package_is_named_only_when_an_ai_clip_was_wanted(monkeypatch):
    ltx_stop = [{"images": ["p.jpg"], "imagePans": ["pan-left"]}]
    wan_stop = [{"images": ["p.jpg"], "imagePans": ["orbit"]}]  # non-LTX prompt/preset -> Wan path
    ticked = [{"images": ["p.jpg"], "imagePans": ["pan-left"], "imageAi": [True]}]
    still = [{"images": ["p.jpg"], "imagePans": ["none"]}]

    monkeypatch.setattr(packaged, "installed", lambda _id: object)
    assert missing_ai_packages(ltx_stop) == []
    assert missing_ai_packages(wan_stop) == []

    monkeypatch.setattr(packaged, "installed", lambda _id: None)
    assert missing_ai_packages(ltx_stop) == ["ltx"]
    assert missing_ai_packages(wan_stop) == ["wan"]
    assert missing_ai_packages(ltx_stop, cpu_only=True) == []
    assert missing_ai_packages(ticked, cpu_only=True) == ["ltx"]
    assert missing_ai_packages(still) == []
```

_(Note: verify `"orbit"` is not in `tuning.ATTRACTION_LTX_PRESETS` and is accepted by `clips.package_missing` as a Wan preset; adjust the string if needed.)_

- [ ] **Step 2: Run it to see it fail**

Run: `python -m pytest tests/addons/test_builtin_effects.py -v`
Expected: collection error, cannot import `missing_ai_packages`.

- [ ] **Step 3: Implement `missing_ai_packages`**

Walk stops and photos exactly as `needs_wan` does (same skips for `no_attraction`, footage drop, and `ATTRACTION_GENERATOR == "parallax"`). Count a photo when `package_missing(pan)` is true and (`ai[i]` is true, or `ai is None` and not `cpu_only`). The id is `"ltx"` when `pan in tuning.ATTRACTION_LTX_PRESETS`, else `"wan"`.

- [ ] **Step 4: Report it at the three call sites**

`cpu_only` is `str(settings.get("photo_clip_engine") or "ai").lower() == "cpu"`, the same rule as `AttractionVideoGenerator._cpu_only`. For each id, emit once per run:

`The "<id>" add-on is not installed or not enabled: its AI moves are made as 3D photo moves. Install it in Settings > Add-ons.`

- In `attraction_step.py` (`render_attraction_videos`): call `tracker.note(...)` (and `logger.warning(...)` for `app.log`). Do **not** rely on `logger.warning` alone, because the stderr console handler in `services/logger/logger.py` only surfaces `ERROR+` to the on-screen render log.
- In `attraction_commands.py`: call `_tracker.note(...)` in both `test_attraction_video` (pass `[waypoint]`, not all `waypoints`) and `test_attraction_videos` (pass `waypoints`).
- Optional: if you also want the warning banner on the Review/Finished screen, emit it via the existing `warn_user` channel consumed by `RenderWarnings.tsx`.

- [ ] **Step 5: Run the tests**

Run: `python -m pytest tests/addons -q`
Expected: all pass.

- [ ] **Step 6: Check it in the app**

Disable the `ltx` add-on in Settings > Add-ons, render one stop with a standard UI camera move (e.g. Pan Left), and confirm the message appears in the on-screen render log. If it does not, report that; do not claim the task is done.

- [ ] **Step 7: Commit**

```bash
git add services/vdoprocessing/videopipeline/attraction_step.py \
        services/cli/attraction_commands.py \
        tests/addons/test_builtin_effects.py
git commit -m "feat: say when an AI move's add-on is missing"
```
