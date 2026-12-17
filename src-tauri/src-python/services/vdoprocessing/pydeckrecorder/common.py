# Notes: .agents/pymap/services/vdoprocessing/pydeckrecorder/common.md

import sys
from pathlib import Path

from dotenv import load_dotenv

project_root = Path(__file__).resolve().parent
while project_root.name != "src-python" and project_root.parent != project_root:
    project_root = project_root.parent
sys.path.append(str(project_root))

from services.logger.logger import setup_logger
from services.mapbox_token import resolve_mapbox_token  # noqa: F401  (re-exported for the recorder modules)

logger = setup_logger("3D Video Recorder")

load_dotenv(project_root / ".env")
load_dotenv(project_root.parent.parent / ".env")

MAPBOX_API_KEY = resolve_mapbox_token() or "YOUR_MAPBOX_ACCESS_TOKEN_HERE"
