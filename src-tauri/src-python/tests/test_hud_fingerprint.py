"""The themed look's fingerprint is part of every cached leg, finale and checkpoint key (render_checkpoint, finale_step).
Moving the built-in themes, card designs or storyboards into add-on folders must not change it, or every user's finished
clips are made again (docs/superpowers/plans/2026-12-09-addon-phase7-builtins.md, rule 2). Recorded 2026-12-09 on the
tree before the move; if it fails after a deliberate change to a design file, update it and say why.
Updated for #71: card text, icons and the compass letter follow the theme, and Light's gold is dark."""

from pathlib import Path

import pytest

from services import addons
from services.hudtheme import layout

RECORDED = {
    "dark": "eeaf987b15c7f15d",
    "light": "2de8199af91d90f6",
    "mine": "f2bcdf24fc623868",
    "sea": "89f88d61f9a12199"
}


@pytest.mark.parametrize("theme", sorted(RECORDED))
def test_the_built_in_look_keeps_its_fingerprint(theme, tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_STYLES_DIR", str(tmp_path / "no-styles"))
    monkeypatch.setattr(addons, "BUILTIN_DIR", Path(addons.__file__).parent / "builtin")  # conftest hides them; a user has them
    (tmp_path / "hud.json").write_text('{"theme": "%s"}' % theme, encoding="utf-8")
    assert layout.fingerprint(tmp_path) == RECORDED[theme]
