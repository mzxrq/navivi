"""Which scenes make up a video, in what order (docs/ADDON_PLAN.md 4.5).

A project may carry `"scenes": [{"use": "navivi.intro"}, ...]` in job_config.json. Without it the list is built from
the settings so that it is exactly today's video: intro, overview, legs (each with its attraction clips), finale,
outro, then the sub course. The settings still switch a scene off (`enable_outro: false` makes no outro, whatever the
list says); the list says what is part of the video at all.

shortcut: only the built-in scenes can be listed and they must stay in the order above, because the timeline still
places the clips by their file names (`timeline_step.build_timeline`), not in the order the scenes ran. Removing the
intro, the finale, the outro or the sub course works. Lift the order rule when the runner hands `Clip`s to
`build_timeline_from_clips`."""

from __future__ import annotations

from services import tuning

INTRO, OVERVIEW, LEGS = "navivi.intro", "navivi.overview", "navivi.legs"
FINALE, OUTRO, SUB_COURSE = "navivi.finale", "navivi.outro", "navivi.sub-course"
ORDER = (INTRO, OVERVIEW, LEGS, FINALE, OUTRO, SUB_COURSE)
REQUIRED = (OVERVIEW, LEGS)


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
    for need in REQUIRED:
        if need not in uses:
            raise SceneListError(f"scenes: {need} cannot be left out yet")
    if uses != [u for u in ORDER if u in uses]:
        raise SceneListError(f"scenes: for now the order is {', '.join(ORDER)}")
    return [dict(entry) for entry in listed]


def used(scenes: list) -> set:
    return {entry["use"] for entry in scenes}
