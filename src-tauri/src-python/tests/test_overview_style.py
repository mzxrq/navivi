"""The overview style registry: the built-ins, how a config picks one, and the cue words each declares."""
import json
import subprocess
import sys
from pathlib import Path

from services.localization.cues import CUE_RE
from services.vdoprocessing import overview_style as os_


def test_the_builtins_are_registered_and_match_their_storyboards():
    assert set(os_.REGISTRY) == {"course", "walk", "map"}
    for sid, style in os_.REGISTRY.items():
        assert isinstance(style, os_.OverviewStyle) and style.id == sid
        assert style.storyboard().traced_route == style.traced_route


def test_a_config_picks_its_style_and_unknown_is_walk():
    assert [os_.style_for({"overview_style": s}).id for s in ("course", "walk", "map", "nope", None)] == \
        ["course", "walk", "map", "walk", "walk"]


def test_every_declared_cue_is_a_word_scripts_understand():
    for style in os_.REGISTRY.values():
        for word, description in style.cues():
            assert description and (word == "{n}" or CUE_RE.fullmatch(word)), word


def test_the_overview_cues_mode_answers_in_the_json_contract():
    root = Path(__file__).resolve().parent.parent
    out = subprocess.run([sys.executable, "main.py", "overview_cues", json.dumps({"style": "course"})],
                         cwd=root, capture_output=True, text=True, encoding="utf-8").stdout
    reply = json.loads(out.strip().splitlines()[-1])
    assert reply["success"] and "{extras}" in [c["word"] for c in reply["cues"]]
    assert os_.cues_reply("x")["success"] is False
