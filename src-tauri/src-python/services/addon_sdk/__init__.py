"""What a code add-on may import (docs/ADDON_PLAN.md section 4.4): the interfaces it implements and the context it is
given. Nothing in this package imports the rest of the app, so an add-on written against it keeps working while the
core changes, and `tests/addons/test_sdk.py` fails if that is ever broken.

`API_VERSION` is the number an add-on's `addon.json` names in `api`. Only the kinds Phase 2 uses are here (voices and
photo effects); scenes, script writers and importers join when their phase ports a built-in to them.
"""

from services.addon_sdk.protocols import (
    API_VERSION, Clip, ClipEffect, Context, Progress, Scene, SceneContext, ScenePlan, VoiceEngine)

__all__ = ["API_VERSION", "Clip", "ClipEffect", "Context", "Progress", "Scene", "SceneContext", "ScenePlan", "VoiceEngine"]
