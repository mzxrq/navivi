# Notes: .agents/pymap/services/cli/__init__.md

from .helpers import _output_dir_from_config, _load_tts_waypoints
from .gps_commands import test_gps, test_overview_map, test_overview_video, test_residential_video
from .tts_commands import (
    test_tts,
    test_tts_all,
    test_overview_tts,
    test_attraction_tts,
    test_attraction_tts_all,
)
from .attraction_commands import (
    test_attraction_video,
    test_attraction_videos,
    test_attraction_finalize,
)
from .subtitle_commands import test_subtitle, test_subtitles
from .intro_outro_commands import photo_board_spec, test_intro_video, test_outro_video
from .combine_commands import test_video_concat, test_mux_audio
from .script_commands import test_overview_script

__all__ = [
    "_output_dir_from_config",
    "_load_tts_waypoints",
    "test_gps",
    "test_overview_map",
    "test_overview_video",
    "test_residential_video",
    "test_tts",
    "test_tts_all",
    "test_overview_tts",
    "test_attraction_tts",
    "test_attraction_tts_all",
    "test_attraction_video",
    "test_attraction_videos",
    "test_attraction_finalize",
    "test_subtitle",
    "test_subtitles",
    "test_intro_video",
    "test_outro_video",
    "photo_board_spec",
    "test_video_concat",
    "test_mux_audio",
    "test_overview_script",
]
