import json
from pathlib import Path

from services.localization.cues import CUE_RE

FIXTURE = json.loads((Path(__file__).parents[3] / "tests/fixtures/cue_tags.json").read_text(encoding="utf-8"))


def test_fixture_matches_cue_re():
    assert [t for t in FIXTURE["cues"] if not CUE_RE.fullmatch("{%s}" % t)] == []
    assert [t for t in FIXTURE["not_cues"] if CUE_RE.search("{%s}" % t)] == []
