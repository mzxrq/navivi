"""Add-ons found on this computer. See docs/ADDON_PLAN.md."""

import os
from pathlib import Path

from services.addons.registry import Found, scan

BUILTIN_DIR = Path(__file__).parent / "builtin"


def user_dir() -> Path:
    override = os.environ.get("NAVIVI_ADDONS_DIR")
    return Path(override) if override else Path.home() / "Documents" / "Navivi" / "Addons"


def found() -> Found:
    """Scanned on every call: nothing is cached, so there is no state for tests to reset."""
    return scan(BUILTIN_DIR, [user_dir()])
