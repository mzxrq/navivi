"""The installed fonts are read once and kept, until a font file changes."""

import pytest

from services.localization import fonts


@pytest.fixture
def reads(tmp_path, monkeypatch):
    folder = tmp_path / "fonts"
    folder.mkdir()
    (folder / "a.ttf").write_bytes(b"a")
    done = []
    monkeypatch.setenv("NAVIVI_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(fonts, "_font_dirs", lambda: [folder])
    monkeypatch.setattr(fonts, "_families_in", lambda path: done.append(path.name) or [(path.stem, {path.stem}, 0, False, False, "en")])
    fonts._scan.cache_clear()
    yield folder, done
    fonts._scan.cache_clear()


def test_a_new_process_does_not_read_the_fonts_again(reads):
    folder, done = reads
    first = fonts.find_font_file("a")
    fonts._scan.cache_clear()
    assert fonts.find_font_file("a") == first == (str(folder / "a.ttf"), 0)
    assert done == ["a.ttf"]


def test_a_new_font_is_found(reads):
    folder, done = reads
    fonts.find_font_family("a")
    fonts._scan.cache_clear()
    (folder / "b.ttf").write_bytes(b"b")
    assert fonts.find_font_family("b") == "b"


def test_a_broken_index_is_read_again(reads, tmp_path):
    fonts.find_font_family("a")
    fonts._scan.cache_clear()
    next((tmp_path / "cache").rglob("font_index.json")).write_text("{", encoding="utf-8")
    assert fonts.find_font_family("a") == "a"
