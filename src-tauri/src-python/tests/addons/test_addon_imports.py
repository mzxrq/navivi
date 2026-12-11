"""Packaged add-ons import core names directly, and a copy installed earlier keeps doing so after the app updates.
So a name listed here may not be renamed or moved without keeping the old one, and a new one is a choice to make."""

import ast
import importlib
from pathlib import Path

ADDONS = Path(__file__).parents[4] / "addons"

PINNED = set("""
services.engine_setup:TORCH_INDEX
services.engine_setup:_run
services.engine_setup:find_uv
services.engine_setup:pick_backend
services.gpu_cooldown:wait_for_gpu_cooldown
services.localization.japanese_words:spoken_kana
services.logger.logger:setup_logger
services.projectfiles:replace_into
services.runtime_paths:server_environ
services.tts.audio_processor:DEFAULT_OUTPUT_DIR
services.tts.clients:ServerVoiceClient
services.tts.clients:VenvVoiceClient
services.tts.clients:qwen3_device
services.tts.clients:qwen3_language
services.tts.errors:TTSNotReady
services.tts.ffmpeg_tools:apply_speed
services.tts.tts_config:TTSConfig
services.tts.ttsengine:FFmpegManager
services.tts.voices:voices_dir
services.tts:phrase_cache
services.tts:voices
services.vdoprocessing.camera_pan:normalize_camera_pan
services.vdoprocessing.clip_qc:forward_push
services.vdoprocessing.clip_qc:read_frames
services.vdoprocessing.clip_qc:read_image
services.vdoprocessing.clip_qc:scene_lost_frame
services.vdoprocessing.color_match:_lab_stats
services.vdoprocessing.color_match:correct_frame
services.vdoprocessing.color_match:match_clip_to_photo
services.vdoprocessing.comfyui_i2v_client:ComfyUII2VClient
services.vdoprocessing.jump_cut:ai_wide
services.vdoprocessing.local_pan_generator:release_models
services.vdoprocessing.move_picker:pick_for_photo
services.vdoprocessing.parallax_generator:OUT_H
services.vdoprocessing.parallax_generator:OUT_W
services.vdoprocessing.parallax_generator:generate_parallax_clip
services.vdoprocessing.parallax_generator:render_views_to_files
services.vdoprocessing.shot_marks:_write_first_shot_end
services.vdoprocessing.shot_marks:close_crop_source_px
services.vdoprocessing.shot_marks:crop_source_px
services.vdoprocessing.shot_marks:first_shot_end
services.vdoprocessing.shot_marks:shots_sidecar
services.vdoprocessing.shot_marks:source_size
services.vdoprocessing.sign_lock:find_signs
services.vdoprocessing.videopipeline.upscale_step:_download
services:install_progress
services:runtime_paths
services:system_runtime
services:tuning
""".split())


def core_imports() -> set:
    found = set()
    for path in ADDONS.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "services":
                found |= {f"{node.module}:{alias.name}" for alias in node.names}
            elif isinstance(node, ast.Import):
                found |= {alias.name for alias in node.names if alias.name.split(".")[0] == "services"}
    return {name for name in found if not name.startswith("services.addon_sdk")}


def test_addons_import_only_the_pinned_core_names():
    assert core_imports() == PINNED


def test_every_pinned_name_still_exists():
    for entry in PINNED:
        module, name = entry.split(":")
        loaded = importlib.import_module(module)
        assert hasattr(loaded, name) or importlib.import_module(f"{module}.{name}"), entry
