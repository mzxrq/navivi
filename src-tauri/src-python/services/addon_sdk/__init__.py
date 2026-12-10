"""What a code add-on may import (docs/ADDON_PLAN.md section 4.4): the interfaces it implements and the context it is
given. Nothing in this package imports the rest of the app, so an add-on written against it keeps working while the
core changes, and `tests/addons/test_sdk.py` fails if that is ever broken.

`API_VERSION` is the number an add-on's `addon.json` names in `api`. A kind gets its interface here once a built-in is
ported to it; script writers have none yet.
"""

from services.addon_sdk.protocols import (
    API_VERSION, Clip, ClipEffect, Context, ImportContext, Importer, Progress, Scene, SceneContext, ScenePlan, Track,
    VoiceEngine)

__all__ = ["API_VERSION", "Clip", "ClipEffect", "Context", "ImportContext", "Importer", "Progress", "Scene",
           "SceneContext", "ScenePlan", "Track", "VoiceEngine"]
