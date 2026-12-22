import pytest

from services.mapfetcher.pydeck_overview import LazyFrames


def test_frames_are_made_when_asked_for_and_only_the_last_is_kept():
    made = []
    frames = LazyFrames(4, lambda i: made.append(i) or i * 10)
    assert len(frames) == 4 and made == []
    assert [frames[2], frames[2], frames[-1]] == [20, 20, 30] and made == [2, 3]


def test_a_reversed_view_reads_backwards_and_still_ends():
    back = LazyFrames(3, lambda i: i)[::-1]
    assert list(back) == [2, 1, 0] and back[-1] == 0 and not LazyFrames(0, int)
    with pytest.raises(IndexError):
        back[3]
