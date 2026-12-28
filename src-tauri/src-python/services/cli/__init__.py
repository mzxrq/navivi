# Notes: .agents/pymap/services/cli/__init__.md
"""The command line's modes. Each is loaded when it is first used: a part of a video needs few of them, and every part starts Python."""

from importlib import import_module

_FROM = {
    "helpers": (
        "_output_dir_from_config",
        "_load_tts_waypoints",
    ),
    "gps_commands": (
        "test_gps",
        "test_overview_map",
        "test_overview_video",
        "test_residential_video",
    ),
    "tts_commands": (
        "test_tts",
        "test_tts_all",
        "test_overview_tts",
        "test_attraction_tts",
        "test_attraction_tts_all",
    ),
    "attraction_commands": (
        "test_attraction_video",
        "test_attraction_videos",
        "test_attraction_finalize",
    ),
    "subtitle_commands": (
        "test_subtitle",
        "test_subtitles",
    ),
    "intro_outro_commands": (
        "photo_board_spec",
        "test_intro_video",
        "test_outro_video",
    ),
    "combine_commands": (
        "test_video_concat",
        "test_mux_audio",
    ),
    "script_commands": (
        "test_overview_script",
    ),
}
_WHERE = {name: module for module, names in _FROM.items() for name in names}


def __getattr__(name):
    if name not in _WHERE:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = globals()[name] = getattr(import_module(f".{_WHERE[name]}", __name__), name)
    return value


__all__ = list(_WHERE)  # noqa: PLE0605
