"""The themed look's fingerprint is part of every cached leg, finale and checkpoint key (render_checkpoint, finale_step).
Moving the built-in themes, card designs or storyboards into add-on folders must not change it, or every user's finished
clips are made again (docs/superpowers/plans/2026-12-09-addon-phase7-builtins.md, rule 2). Recorded 2026-12-09 on the
tree before the move; if it fails after a deliberate change to a design file, update it and say why.
Re-recorded 2026-12-11: sea and mine moved out of the built-in folder into addons/ (they are add-ons now), so the built-in
list the fingerprint hashes changed for every theme, light and dark included.
Re-recorded 2026-12-11: the custom banner template draws shaped banners (a built-in design file changed).
Updated for #71: card text, icons and the compass letter follow the theme, and Light's gold is dark.
Re-recorded 2026-12-11: the totals card's figures follow the panel's text color (white on a white panel was unreadable).
Re-recorded 2026-12-11: the custom banner template takes each item's own style (a built-in design file changed).
Re-recorded 2026-12-13: Mine lost its page layout template, so it draws the built-in cards again.
Re-recorded 2026-12-14: a custom banner's stop number is white on its pin (it took the banner's dark text color).
Re-recorded 2026-12-18: base.css and the Next stop card template follow the card look (settings.hud.cards)."""

import shutil
from pathlib import Path

import pytest

from services import addons
from services.hudtheme import layout

RECORDED = {
    "dark": "40fb7945a6268dd2",
    "light": "720d928922083d4c",
    "mine": "317688ccd0d62dae",
    "sea": "6de7abd304fb241a"
}


@pytest.mark.parametrize("theme", sorted(RECORDED))
def test_the_built_in_look_keeps_its_fingerprint(theme, tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_STYLES_DIR", str(tmp_path / "no-styles"))
    monkeypatch.setattr(addons, "BUILTIN_DIR", Path(addons.__file__).parent / "builtin")  # conftest hides them; a user has them
    if theme in ("sea", "mine"):  # add-ons now (addons/), so a user has them installed
        shutil.copytree(Path(__file__).resolve().parents[3] / "addons" / theme, tmp_path / "Addons" / theme)
        monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path / "Addons"))
    (tmp_path / "hud.json").write_text('{"theme": "%s"}' % theme, encoding="utf-8")
    assert layout.fingerprint(tmp_path) == RECORDED[theme]
