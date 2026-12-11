# Add-on Safety Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A core refactor cannot silently break the packaged add-ons, and a user is told when an AI move is replaced because its add-on is missing.

**Architecture:** A test pins every app name the packaged add-ons import, so renaming one fails CI. A pure function lists the missing AI packages for a set of stops, and the two render entry points report it.

**Tech Stack:** Python, pytest. No new dependencies.

**Spec:** `docs/PYTHON_BACKLOG.md` items A1 (test part) and C3 (warning part)

## Global Constraints

- Do not rename or move any name the add-ons import. Add-ons already installed on users' machines use these paths.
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

### Task 1: Pin what packaged add-ons import

**Files:**
- Create: `src-tauri/src-python/tests/addons/test_addon_imports.py`

**Interfaces:**
- Consumes: nothing
- Produces: `PINNED: dict[str, set[str]]` (module -> names)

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
    "services.vdoprocessing.shot_marks": {"_write_first_shot_end", "close_crop_source_px", "crop_source_px",
                                          "first_shot_end", "shots_sidecar", "source_size"},
    "services.vdoprocessing.sign_lock": {"find_signs"},
    "services.vdoprocessing.videopipeline.upscale_step": {"_download"},
}


def _imported() -> dict:
    used = defaultdict(set)
    for source in ADDONS.glob("*/*.py"):
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.Import):
                assert not any(a.name.startswith("services") for a in node.names), f"{source}: use 'from ... import'"
            elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "services" \
                    and not node.module.startswith("services.addon_sdk"):
                used[node.module] |= {a.name for a in node.names}
    return dict(used)


def test_the_packaged_addons_import_only_the_pinned_names():
    assert _imported() == PINNED


def test_every_pinned_name_is_still_there():
    for module_name, names in PINNED.items():
        module = importlib.import_module(module_name)
        for name in names:
            assert hasattr(module, name) or importlib.util.find_spec(f"{module_name}.{name}"), f"{module_name}.{name}"
```

- [ ] **Step 2: Run it**

Run: `python -m pytest tests/addons/test_addon_imports.py -v`
Expected: 2 passed (this pins current behavior, so it passes at once).

- [ ] **Step 3: Prove it catches a break**

Rename `find_signs` in `services/vdoprocessing/sign_lock.py`, run again, expect `test_every_pinned_name_is_still_there` to FAIL, then undo the rename.

- [ ] **Step 4: Commit**

```bash
git add tests/addons/test_addon_imports.py
git commit -m "test: pin the app names packaged add-ons import"
```

---

### Task 2: Say when an AI move's add-on is missing

**Files:**
- Modify: `src-tauri/src-python/services/vdoprocessing/videopipeline/attraction_step.py` (beside `needs_wan`, and its full-run caller)
- Modify: `src-tauri/src-python/services/cli/attraction_commands.py` (both `needs_wan` callers)
- Test: `src-tauri/src-python/tests/addons/test_builtin_effects.py`

**Interfaces:**
- Consumes: `clips.package_missing(preset) -> bool`, `_resolve_attraction_prompt`, `_resolve_attraction_ai`
- Produces: `missing_ai_packages(waypoints: list, cpu_only: bool = False) -> list[str]`, sorted ids out of `"ltx"`, `"wan"`

- [ ] **Step 1: Write the failing test**

Add `missing_ai_packages` to the existing import from `attraction_step`, then:

```python
def test_a_missing_ai_package_is_named_only_when_an_ai_clip_was_wanted(monkeypatch):
    stop = [{"popup_image": "p.jpg", "popup_prompt": "pan-left"}]
    ticked = [{"popup_image": "p.jpg", "popup_prompt": "pan-left", "imageAi": [True]}]
    still = [{"popup_image": "p.jpg", "imagePans": ["none"], "images": ["p.jpg"]}]
    assert missing_ai_packages(stop) == []
    monkeypatch.setattr(packaged, "installed", lambda _id: None)
    assert missing_ai_packages(stop) == ["wan"]
    assert missing_ai_packages(stop, cpu_only=True) == []
    assert missing_ai_packages(ticked, cpu_only=True) == ["wan"]
    assert missing_ai_packages(still) == []
```

- [ ] **Step 2: Run it to see it fail**

Run: `python -m pytest tests/addons/test_builtin_effects.py -v`
Expected: collection error, cannot import `missing_ai_packages`.

- [ ] **Step 3: Implement `missing_ai_packages`**

Walk stops and photos exactly as `needs_wan` does (same skips for `no_attraction`, footage drop and `ATTRACTION_GENERATOR == "parallax"`). Count a photo when `package_missing(pan)` and `ai[i]` is true, or `ai is None` and not `cpu_only`. The id is `"ltx"` for `tuning.ATTRACTION_LTX_PRESETS`, else `"wan"`.

- [ ] **Step 4: Report it at the three call sites**

`cpu_only` is `str(settings.get("photo_clip_engine") or "ai").lower() == "cpu"`, the same rule as `AttractionVideoGenerator._cpu_only`. For each id, say once per run:

`The "<id>" add-on is not installed or not enabled: its AI moves are made as 3D photo moves. Install it in Settings > Add-ons.`

In `attraction_commands.py` use `_tracker.note`. In `attraction_step.py` add `logger = setup_logger("Attraction")` and use `logger.warning`.

- [ ] **Step 5: Run the tests**

Run: `python -m pytest tests/addons -q`
Expected: all pass.

- [ ] **Step 6: Check it in the app**

Disable the `wan` add-on, render one stop with an AI move, and confirm the message appears in the render log on screen. If it does not, report that; do not claim the task is done.

- [ ] **Step 7: Commit**

```bash
git add services tests
git commit -m "feat: say when an AI move's add-on is missing"
```
