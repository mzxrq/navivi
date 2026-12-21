# Notes: .agents/pymap/services/cli/card_commands.md
"""redraw_cards: the leg cards' pictures drawn again from their card files and the project's look (no map, no ffmpeg)."""

import json
import sys
import traceback
from pathlib import Path
from typing import Any, Dict

CARD_ACTIONS = ("redraw_cards", "photo_board_spec")


def _progress(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def redraw_file(file: Path, hud: Dict) -> bool:
    """Draws the state pictures of one leg's card file again under the same names; False for a file made before `draw` was recorded."""
    from services.hudtheme import model
    from services.vdoprocessing.pydeckrecorder.themed_leg import Place, ThemedLegHud

    data = json.loads(file.read_text(encoding="utf-8"))
    draw = data.get("draw")
    if not draw:
        return False
    theme = hud.get("theme")
    theme = theme if theme != "auto" and theme in model.theme_ids() else draw["theme_id"]  # auto depends on the whole route's modes
    leg = ThemedLegHud(hud, theme, draw["mode"], tuple(draw["leg"]), tuple(draw["after"]), draw["stopby_glyphs"], draw["photo"],
                       sidecar=file.with_name(draw["sidecar"]), texts=draw["texts"], kind=draw["kind"], cards_file=file)
    trace = data["trace"]
    leg.trace = dict(zip(trace["seconds"], trace["share"]))
    leg.heading_trace = dict(zip(trace["seconds"], trace["heading"]))
    leg.window_trace = {t: tuple(w) for t, w in zip(trace["seconds"], trace["window"])}
    leg.clip_starts = set(trace["clip_starts"])
    old = {c["name"]: c for c in data["cards"]}
    shares = sorted({int(k) / 100 for c in old.values() if c["by"] == "share" for k in c["states"]})
    leg.prepare(tuple(draw["frame"]), [Place(*p) for p in draw["places"]], [tuple(v) for v in draw["vias"]], shares,
                draw["headings"], [tuple(w) for w in draw["windows"]], draw["compass"], draw["heights"])
    for card in leg._cards:  # where the leg put each card stays; only its pictures and size change
        if card["name"] in old:
            card.update(x=old[card["name"]]["x"], y=old[card["name"]]["y"], anim=old[card["name"]]["anim"])
    leg._write_sidecar()
    return True


def redraw_cards(payload: Dict[str, Any]) -> Dict[str, Any]:
    from services.cli.helpers import _output_dir_from_config
    from services.config.job_config import JobConfigManager
    from services.vdoprocessing.videopipeline.animator_config import _hud_config

    path = Path(str(payload.get("job_config") or ""))
    config = JobConfigManager(path)  # sets the language the cards' words are in
    hud = _hud_config(config, path.parent, config.get_settings() or {}).get("hud")
    if not hud:
        raise ValueError("This project has no themed look.")
    files = sorted((Path(_output_dir_from_config(str(path))) / "route").glob("*.cards.json"))
    drawn = 0
    for n, file in enumerate(files, 1):
        _progress(f"[{n}/{len(files)}] {file.name}")
        drawn += redraw_file(file, hud)
    return {"success": True, "legs": drawn}


def spec_action(payload: Dict[str, Any]) -> Dict[str, Any]:
    """The photo board's spec as a read-only utility (same result as the `photo-board-spec` stage), for the editor's preview."""
    from services.cli.intro_outro_commands import photo_board_spec

    return photo_board_spec(str(payload.get("job_config") or ""))


def run_card_action(action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return {"redraw_cards": redraw_cards, "photo_board_spec": spec_action}[action](payload)
    except Exception as error:  # the app parses one JSON object, whatever went wrong
        return {"success": False, "error": str(error), "traceback": traceback.format_exc()}
