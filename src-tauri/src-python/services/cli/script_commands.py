# Notes: .agents/pymap/services/cli/script_commands.md

import json
from pathlib import Path
from typing import Any, Dict

from services.localization.cues import clean_text

DRAFT_NAME = "overview_script_draft.txt"


def _length_report(project: Dict[str, Any], cache: Dict[str, Any], script: str) -> Dict[str, Any]:
    from services.localization.overview_script import plan_budget
    from services.localization.route_brief import build_brief

    budget = plan_budget(project, build_brief(project, cache))
    spoken = len(clean_text(script))
    estimated = spoken / budget["cps"]
    return {
        "spoken_chars": spoken,
        "chars_per_second": round(budget["cps"], 3),
        # What the script is sized to; no limit, the voice decides the length.
        "target_seconds": round(budget["target"], 1),
        "estimated_seconds": round(estimated, 1),
        # the numbered stops the walker stops at; the others are passed
        "stopped_at": budget["stops"],
    }


def _load_project(job_config_path: str):
    from services.projectfiles import ROUTE_CACHE, meta_file

    config_path = Path(job_config_path)
    project = json.loads(config_path.read_text(encoding="utf-8"))
    try:
        cache = json.loads(meta_file(config_path.parent, ROUTE_CACHE).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        cache = {}
    return config_path, project, cache


def test_overview_script(job_config_path: str, use_llm: bool = True) -> Dict[str, Any]:
    from services.localization.overview_script import build_tour_script
    from services.localization.script_engine import script_generator
    from services.vdoprocessing.videopipeline.narration_step import _overview_source_ids

    config_path, project, cache = _load_project(job_config_path)
    generate, model = script_generator(project.get("settings", {})) if use_llm else (None, None)
    script, report = build_tour_script(project, cache, generate)
    draft = config_path.parent / DRAFT_NAME
    draft.write_text(script, encoding="utf-8")
    return {
        "success": True,
        "script": script,
        "draft_path": str(draft),
        "model": model if use_llm else None,
        "source_ids": _overview_source_ids(project),
        **_length_report(project, cache, script),
        "pieces": [{k: r[k] for k in ("kind", "used", "budget_chars", "text")} for r in report],
    }


def leg_scripts(job_config_path: str) -> Dict[str, Any]:
    from services.localization.leg_script import build_leg_scripts

    _config_path, project, cache = _load_project(job_config_path)
    return {"success": True, "scripts": build_leg_scripts(project, cache)}


def overview_length(job_config_path: str, text: str) -> Dict[str, Any]:
    _config_path, project, cache = _load_project(job_config_path)
    return {"success": True, **_length_report(project, cache, text)}
