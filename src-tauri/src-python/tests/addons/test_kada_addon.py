"""The Kada theme add-on (addons/kada): its theme loads and its page layout template is read without complaint."""

import json
import shutil
from pathlib import Path

from services.hudtheme import layout, model

KADA = Path(__file__).resolve().parents[4] / "addons" / "kada"


def test_the_kada_template_loads_cleanly(monkeypatch, tmp_path):
    shutil.copytree(KADA, tmp_path / "kada")
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path))
    warned = []
    monkeypatch.setattr(layout.logger, "warning", lambda *a: warned.append(a))
    monkeypatch.setattr(model.logger, "warning", lambda *a: warned.append(a))
    theme = model.load_theme("kada")
    assert theme["font"].endswith("NotoSansJP.ttf")
    assert theme["number_font"].endswith("BarlowCondensed-Bold.ttf")
    template = json.loads((KADA / "layout.navilayout.json").read_text(encoding="utf-8"))
    entries = layout.merge(theme["layout"], template["hud"]["layout"])
    assert warned == []
    assert [n for n in ("next",) if entries[n].show] == []
    assert entries["totals"].show
    assert entries["leg_banner"].show and not entries["place"].show
    assert entries["remaining"].show and entries["compass"].show
    assert all(layout.custom_for(entries, where) for where in ("legs", "stops"))
    assert template["layout"] == {}
