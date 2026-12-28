# Notes: .agents/pymap/services/vdoprocessing/videopipeline/__init__.md
"""The pipeline's steps, each loaded when it is first used (services/cli/__init__.py says why)."""

from importlib import import_module

_FROM = {
    "attraction_step": (
        "render_attraction_videos",
    ),
    "audio_step": (
        "generate_audio",
    ),
    "gps_step": (
        "process_gps",
    ),
    "intro_step": (
        "render_intro_clip",
    ),
    "outro_step": (
        "render_outro_clip",
    ),
    "pipeline": (
        "render_from_timeline",
        "run_full_pipeline",
    ),
    "render_step": (
        "render_route_video",
    ),
}
_WHERE = {name: module for module, names in _FROM.items() for name in names}


def __getattr__(name):
    if name not in _WHERE:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = globals()[name] = getattr(import_module(f".{_WHERE[name]}", __name__), name)
    return value


__all__ = list(_WHERE)  # noqa: PLE0605
