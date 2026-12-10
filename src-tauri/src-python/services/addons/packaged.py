"""The team's own add-on packages (the repo's addons/ folder) that core features reach for: voices and AI clips."""

from __future__ import annotations

from typing import Optional

from services import addons
from services.addons.loader import load
from services.addons.manifest import ManifestError
from services.logger.logger import setup_logger

logger = setup_logger("Addons")


def installed(addon_id: str) -> Optional[type]:
    """The class of a package that is installed and switched on, else None."""
    manifest = addons.found().addons.get(addon_id)
    if manifest is None:
        return None
    try:
        return load(manifest)
    except ManifestError as error:
        logger.warning("%s", error)
        return None
