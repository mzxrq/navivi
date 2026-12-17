# Notes: .agents/pymap/services/vdoprocessing/stopby_visits.md

_VISIT_ALL = False


def set_visit_all_stopbys(on: bool) -> None:
    global _VISIT_ALL
    _VISIT_ALL = bool(on)


def visits_stopby(waypoint: dict) -> bool:
    if (not isinstance(waypoint, dict) or not waypoint.get("isStopBy") or waypoint.get("skipAssetGeneration")
            or waypoint.get("inaccessible")):
        return False
    return bool(waypoint.get("connectToRoute")) or (_VISIT_ALL and bool(waypoint.get("popup_image")))
