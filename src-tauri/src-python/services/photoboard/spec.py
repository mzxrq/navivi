"""The BoardSpec (assets/photoboard/board.js) made from today's scrapbook pieces."""
import base64
import io
from pathlib import Path

from PIL import Image

from services import tuning
from services.config.job_config import JobConfigManager
from services.photoboard.model import layers_json, read_board

FOOTER_HEIGHT, FOOTER_LIFT = 48, 24  # px: the footer logo plate's height and its distance from the bottom edge


def _sprite(img: Image.Image, cx: float, cy: float, angle: float = 0.0, w: int | None = None, h: int | None = None) -> dict:
    if (w, h) != (None, None) and (w, h) != img.size:
        img = img.resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    src = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    return {"src": src, "x": round(cx, 2), "y": round(cy, 2), "w": img.width, "h": img.height, "angle": angle}


def _with_walk_defaults(settings: dict, count: int) -> dict:
    """Many stops shorten the walk (6 s in all); a field the user set is left alone."""
    from services.vdoprocessing.outrocard import scrapbook_walk_seconds

    walk = scrapbook_walk_seconds(count)
    if walk >= tuning.OUTRO_SCRAPBOOK_WALK_SECONDS:
        return settings
    board = settings.get("photo_board") if isinstance(settings.get("photo_board"), dict) else {}
    layers = {k: dict(v) if isinstance(v, dict) else {} for k, v in (board.get("layers") or {}).items()} if isinstance(board.get("layers"), dict) else {}
    photos, trails = layers.setdefault("photos", {}), layers.setdefault("trails", {})
    gap = 0.175 + walk
    photos.setdefault("gap", gap)
    trails.setdefault("gap", gap)
    trails.setdefault("duration", walk)
    trails.setdefault("start", read_board(settings)["photos"].start + 0.175)
    return {**settings, "photo_board": {**board, "layers": layers}}


def board_spec(config_path: Path, size: tuple[int, int] = (1920, 1080)) -> dict:
    from services.vdoprocessing.outrocard import _project_colors, scrapbook_pieces
    from services.vdoprocessing.videopipeline.outro_step import outro_brief_heading

    config_path = Path(config_path)
    job_config = JobConfigManager(config_path)
    settings = job_config.get("settings", {}) or {}
    brief, heading = outro_brief_heading(config_path, job_config, settings, "scrapbook")
    title = heading.get("subtitle") or heading.get("title") or ""  # the stamp's text, as generate_outro_clip passes it
    pieces = scrapbook_pieces(title, job_config.get("waypoints", []), brief, size, _project_colors(settings), heading)
    return spec_from_pieces(pieces, size, settings)


def spec_from_pieces(pieces, size: tuple[int, int], settings: dict) -> dict:
    width, height = size
    stamp, sx, sy = pieces.stamp
    footer = []
    if pieces.logo_plate is not None:
        w = max(1, round(pieces.logo_plate.width * FOOTER_HEIGHT / pieces.logo_plate.height))
        footer = [_sprite(pieces.logo_plate, width / 2, height - FOOTER_LIFT - FOOTER_HEIGHT / 2, 0, w, FOOTER_HEIGHT)]
    buf = io.BytesIO()
    pieces.base.convert("RGB").save(buf, format="PNG")
    return {
        "size": [width, height],
        "background": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"),
        "pieces": {
            # PIL turns a picture counter-clockwise; the board turns clockwise.
            "photos": [_sprite(im, cx, cy, -angle) for im, cx, cy, angle in pieces.cards],
            "trails": [[_sprite(im, x + im.width / 2, y + im.height / 2) for im, x, y in walk] for walk in pieces.walks],
            "stamp": [_sprite(stamp, sx, sy, 12)],
            "powered_by": {"footer": footer, "center": []},
        },
        "layers": layers_json(read_board(_with_walk_defaults(settings, len(pieces.cards)))),
    }
