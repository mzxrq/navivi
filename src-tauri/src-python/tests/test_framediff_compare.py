from tests.framediff_compare import compare


def test_compare_names_the_first_differing_frame_and_anything_missing():
    old = {"a": {"hashes": ["1", "2", "3"]}, "b": {"hashes": ["1"]}, "c": {"hashes": ["1"]}, "d": {"hashes": ["1"]}}
    new = {"a": {"hashes": ["1", "x", "3"]}, "b": {"hashes": ["1"]}, "c": {"error": "boom"}, "e": {"hashes": []}}

    assert compare(old, new) == [
        "a: first differing frame 1 (3 old, 3 new)",
        "c: did not render (new)",
        "d: only in old",
        "e: only in new",
    ]
    assert compare(old, old) == []
