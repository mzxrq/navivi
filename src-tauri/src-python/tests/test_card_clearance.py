import pytest

from services.localization.card_clearance import cards_during, clear_margin
from services.vdoprocessing.vdoexporter import VideoExporter, write_caption_ass

CASES = [  # position, margin_v, block_h, cards, expected
    ("bottom", 75, 60, [], 75),
    ("bottom", 75, 60, [(1500, 950, 400, 116)], 1080 - 950 + 16),      # card bottom right, in the band
    ("bottom", 75, 60, [(1650, 950, 250, 116)], 75),                    # right of the band
    ("bottom", 75, 60, [(1500, 950, 400, 116), (1500, 820, 400, 110)], 1080 - 820 + 16),  # stacked
    ("bottom", 75, 60, [(300, 40, 1300, 1000)], 75),                    # cannot clear: stays
    ("top", 75, 60, [(100, 40, 600, 120)], 40 + 120 + 16),
    ("middle", 0, 60, [(0, 500, 1920, 100)], 0),
]


@pytest.mark.parametrize("position,margin_v,block_h,cards,expected", CASES)
def test_clear_margin(position, margin_v, block_h, cards, expected):
    assert clear_margin(position, margin_v, block_h, cards) == expected


def test_cards_during_skips_hidden_and_off_screen():
    card = {"kind": "card", "frame": [960, 540], "x": 10, "y": 20, "width": 100, "height": 50, "start": 5, "end": 10}
    overlays = [
        card,
        {**card, "hidden": True},
        {**card, "start": 10, "end": 12},  # starts as the cue ends
        {**card, "kind": "image"},
    ]
    assert cards_during(overlays, 0, 10) == [(20, 40, 200, 100)]
    assert cards_during(overlays, 10, 11) == [(20, 40, 200, 100)] and len(cards_during(overlays, 10, 11)) == 1
    assert cards_during(overlays, 0, 5) == []


def test_srt_is_plain():
    cues = [{"start": 0, "end": 1.5, "text": "Hello", "style": {"color": "#ff0000", "background": True, "position": "top"}}]
    assert VideoExporter.cues_to_srt(cues) == "1\n00:00:00,000 --> 00:00:01,500\nHello\n"


def test_ass_cue_moves_above_card_only_while_it_shows(tmp_path):
    cues = [{"start": 0, "end": 2, "text": "A"}, {"start": 20, "end": 22, "text": "B"}]
    card = {"kind": "card", "frame": [1920, 1080], "x": 1500, "y": 950, "width": 400, "height": 116, "start": 0, "end": 5}
    ass = write_caption_ass(cues, None, (1920, 1080), tmp_path / "c.ass", check_font=False, overlays=[card]).read_text(encoding="utf-8")
    margins = [l.split(",")[-2] for l in ass.splitlines() if l.startswith("Style: S")]
    assert margins == ["146", "75"]
