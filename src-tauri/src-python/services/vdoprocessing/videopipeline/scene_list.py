"""Which scenes make up a video, in what order (docs/ADDON_PLAN.md 4.5).

A project may carry `"scenes": [{"use": "navivi.intro"}, ...]` in job_config.json. Without it the list is built from
the settings so that it is exactly today's video: intro, overview, legs (each with its attraction clips), finale,
outro, then the sub course. The settings still switch a scene off (`enable_outro: false` makes no outro, whatever the
list says); the list says what is part of the video at all.

The order of the list is the order of the video: the timeline places each scene's clips in it (`timeline_step`). Two
rules stay until narration may start in an earlier scene (`ScenePlan.narration_starts_in_previous`): the intro, if
listed with the overview, comes right before it (the overview's voice starts on it), and the sub course, if listed, is last
(it is merged in before the outro).
shortcut: only the built-in scenes can be listed. Scene add-ons join in Phase 4."""

from __future__ import annotations

from services import tuning

INTRO, OVERVIEW, LEGS = "navivi.intro", "navivi.overview", "navivi.legs"
FINALE, OUTRO, SUB_COURSE = "navivi.finale", "navivi.outro", "navivi.sub-course"
ORDER = (INTRO, OVERVIEW, LEGS, FINALE, OUTRO, SUB_COURSE)


class SceneListError(ValueError):
    """The project's scene list cannot be run; the message says which entry and why."""


def default_scenes(settings: dict, has_sub_course: bool) -> list:
    outro = bool(settings.get("enable_outro", tuning.DEFAULT_ENABLE_OUTRO))
    on = {
        INTRO: settings.get("enable_intro") is not False,
        OVERVIEW: True,
        LEGS: True,
        FINALE: outro and bool(settings.get("enable_finale", tuning.DEFAULT_ENABLE_FINALE)),
        OUTRO: outro,
        SUB_COURSE: has_sub_course,
    }
    return [{"use": use} for use in ORDER if on[use]]


def scenes_of(job_config: dict, has_sub_course: bool = False) -> list:
    """The project's own list when it has one (checked), else the default."""
    listed = job_config.get("scenes")
    if listed is None:
        return default_scenes(job_config.get("settings") or {}, has_sub_course)
    if not isinstance(listed, list):
        raise SceneListError("scenes: a list of {\"use\": ...} entries")
    uses = []
    for position, entry in enumerate(listed, start=1):
        use = entry.get("use") if isinstance(entry, dict) else None
        if use not in ORDER:
            raise SceneListError(f"scenes[{position}]: {use!r} is not a scene this version can run (one of {', '.join(ORDER)})")
        if use in uses:
            raise SceneListError(f"scenes[{position}]: {use} is listed twice")
        uses.append(use)
    if not uses:
        raise SceneListError("scenes: keep at least one part")
    if uses == [FINALE]:  # it is only made along with an outro: the video would be empty
        raise SceneListError(f"scenes: {FINALE} cannot be the only part (it needs {OUTRO})")
    if INTRO in uses and OVERVIEW in uses and uses.index(INTRO) + 1 != uses.index(OVERVIEW):
        raise SceneListError(f"scenes: {INTRO} has to come right before {OVERVIEW} (its voice starts on the intro)")
    # Finale after Outro is allowed on purpose (test_the_other_scenes_may_be_put_in_any_order): the user's order is the video's.
    if SUB_COURSE in uses and uses[-1] != SUB_COURSE:
        raise SceneListError(f"scenes: {SUB_COURSE} has to be last")
    return [dict(entry) for entry in listed]


def used(scenes: list) -> set:
    return {entry["use"] for entry in scenes}
