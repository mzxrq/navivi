"""The built-in Legs scene: every leg's walking, driving or ferry clip. The pipeline loads it through the add-on registry
(`scenes.builtin_scene("legs")`); the code stays in videopipeline/scenes.py until it is moved here (docs/ADDON_PLAN.md)."""

from services.vdoprocessing.videopipeline.scenes import LegsScene

__all__ = ["LegsScene"]
