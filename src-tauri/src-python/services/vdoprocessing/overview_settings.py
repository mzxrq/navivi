"""What the map renderer reads from a run's config, by name, with each setting's default.

A view, not a copy: the pipeline adds cue times, totals and paths to the same dict after the renderer is built, so
every property reads the dict as it is at that moment. Values keep the form the renderer has always used them in.
"""

from typing import Any, Dict, List, Optional

from services import tuning
from services.vdoprocessing.storyboard import for_config as storyboard_for


class OverviewSettings:
    def __init__(self, config: Dict[str, Any]) -> None:
        self._config = config

    # ---- the look
    @property
    def style(self) -> str:
        return self._config.get("overview_style") or tuning.DEFAULT_OVERVIEW_STYLE

    @property
    def title(self) -> Optional[str]:
        return self._config.get("overview_title")

    @property
    def theme(self) -> Optional[str]:
        return self._config.get("overview_theme")

    @property
    def hud(self):
        return self._config.get("hud")

    @property
    def course_trace_color(self) -> tuple:
        return tuple(self._config.get("course_trace_color") or tuning.COURSE_TRACE_COLOR)

    @property
    def intro_card_scale(self) -> float:
        return self._config.get("overview_intro_card_scale", 1.3)

    @property
    def intro_label_font_scale(self) -> float:
        return self._config.get("overview_intro_label_font_scale", 0.7)

    @property
    def cards_stay_switch(self) -> bool:
        """The project's "cards stay up" switch; a style's storyboard can rule it out as well."""
        return bool(self._config.get("overview_cards_stay", True))

    # ---- narration and timing
    @property
    def cue_seconds(self) -> Dict[str, float]:
        return dict(self._config.get("overview_cue_seconds") or {})

    @property
    def cue_wait_tags(self) -> set:
        return {str(t) for t in (self._config.get("overview_cue_wait_tags") or [])}

    @property
    def audio_seconds(self) -> float:
        return float(self._config.get("overview_audio_seconds") or 0.0)

    @property
    def recap_hold_seconds(self) -> float:
        return float(self._config.get("overview_recap_hold_seconds", tuning.OVERVIEW_RECAP_HOLD_SECONDS))

    def timing(self, name: str) -> float:
        """A storyboard timing, which the config may override as `overview_<name>`."""
        return float(self._config.get(f"overview_{name}", storyboard_for(self._config).timings[name]))

    @property
    def duration(self) -> float:
        return self._config.get("duration", 30.0)

    @property
    def pause(self) -> float:
        return float(self._config.get("pause", 2.0))

    # ---- the ending
    @property
    def ending_highlight(self) -> bool:
        return self._config.get("enable_ending_highlight", True)

    @property
    def summary_hold(self) -> float:
        return float(self._config.get("summary_hold", 4.0))

    @property
    def summary_fade(self) -> float:
        return self._config.get("summary_fade", 0.5)

    # ---- what the pipeline hands over
    @property
    def course_summary(self):
        return self._config.get("course_summary")

    @property
    def sub_course(self) -> Optional[Dict]:
        return self._config.get("sub_course_overview")

    @property
    def sub_course_points(self) -> List:
        return (self.sub_course or {}).get("points") or []

    @property
    def leg_route_path(self):
        return self._config.get("res_route_path")

    @property
    def checkpoint_enabled(self) -> bool:
        return self._config.get("checkpoint_enabled", False)

    # ---- the 2D leg clips
    @property
    def leg_duration(self) -> float:
        return self._config.get("res_duration", 12.0)

    @property
    def leg_wide_intro(self) -> bool:
        return self._config.get("show_leg_wide_intro", False)

    @property
    def leg_intro_freeze(self) -> float:
        return float(self._config.get("waypoint_intro_freeze", 2.0))

    @property
    def leg_summary_hold(self) -> float:
        return self._config.get("clip_summary_hold", 2.0)

    @property
    def leg_segment_summary(self) -> bool:
        return self._config.get("show_segment_summary", True)

    @property
    def leg_map_border(self) -> bool:
        return self._config.get("waypoint_map_border", True)

    @property
    def leg_compass(self) -> bool:
        return self._config.get("show_compass", True)
