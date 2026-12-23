"""A card's file is compiled once, and an edited or newly added file is still picked up."""
import os

import pytest

from services.hudtheme import styles


@pytest.fixture
def own(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_STYLES_DIR", str(tmp_path / "mine"))
    folder = tmp_path / "theme" / "note"
    folder.mkdir(parents=True)
    (folder / "plain.html").write_text("<div class='card'>one {{ n }}</div>", encoding="utf-8")
    return tmp_path


def draw(own, n=1):
    return styles.render("note", "plain", {"theme": {"cards": str(own / "theme")}, "n": n})


def test_a_file_is_compiled_once(own, monkeypatch):
    compiled = []
    real = styles.SandboxedEnvironment.compile
    monkeypatch.setattr(styles.SandboxedEnvironment, "compile", lambda self, *a, **k: compiled.append(1) or real(self, *a, **k))
    assert [draw(own, n) for n in range(5)] == [f"<div class='card'>one {n}</div>" for n in range(5)]
    assert len(compiled) == 1


def test_an_edited_file_is_read_again(own):
    draw(own)
    path = own / "theme" / "note" / "plain.html"
    path.write_text("<div class='card'>two {{ n }}</div>", encoding="utf-8")
    os.utime(path, (1, 1))
    assert "two" in draw(own)


def test_a_file_added_to_an_earlier_folder_wins(own):
    draw(own)
    (own / "mine" / "note").mkdir(parents=True)
    (own / "mine" / "note" / "plain.html").write_text("<div class='card'>mine</div>", encoding="utf-8")
    assert "mine" in draw(own)
