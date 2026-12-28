"""The same numbers as tests/features/editor/keyframes.test.ts: the export moves things as the preview does."""

import pytest

from services.vdoprocessing.keyframes import eased, pop, value_at


@pytest.mark.parametrize("ease, p, want", [
    (None, 0.25, 0.15625),
    ("steady", 0.25, 0.25),
    ("jump", 0.99, 0.0),
    ([1 / 3, 0, 2 / 3, 1], 0.25, 0.15625),
    ([0.42, 0, 0.58, 1], 0.25, 0.12916),
    ([0.9, 0, 1, 0.1], 0.5, 0.02402),
])
def test_curve(ease, p, want):
    assert eased(ease, p) == pytest.approx(want, abs=5e-5)
    assert eased(ease, 0) == pytest.approx(0, abs=1e-6)


def test_pop():
    assert pop(0) == pytest.approx(0)
    assert pop(0.6) > 1
    assert pop(1) == 1


def test_value_at():
    keys = [{"t": 1, "v": [0, 100]}, {"t": 3, "v": [10, 200], "ease": "steady"}, {"t": 5, "v": [20, 0]}]
    assert [value_at(keys, t) for t in (0, 1, 2, 4, 9)] == [[0, 100], [0, 100], [5, 150], [15, 100], [20, 0]]
    assert value_at([], 1) is None and value_at(None, 1) is None
    assert value_at([{"t": 1, "v": [1]}, {"t": 1, "v": [2]}], 1) == [2]
