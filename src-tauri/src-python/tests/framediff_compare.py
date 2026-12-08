"""Compares two outputs of tests/framediff.py: prints each differing scenario and its first differing frame.

    python tests/framediff_compare.py old.json new.json

Exit 0 when every scenario matches, 1 on any difference, a missing scenario or a scenario that failed to render.
"""

import json
import sys
from pathlib import Path


def compare(old: dict, new: dict) -> list:
    problems = []
    for name in sorted(old.keys() | new.keys()):
        a, b = old.get(name), new.get(name)
        if a is None or b is None:
            problems.append(f"{name}: only in {'new' if a is None else 'old'}")
        elif "error" in a or "error" in b:
            problems.append(f"{name}: did not render ({'old' if 'error' in a else 'new'})")
        elif a["hashes"] != b["hashes"]:
            first = next((i for i, (x, y) in enumerate(zip(a["hashes"], b["hashes"])) if x != y),
                         min(len(a["hashes"]), len(b["hashes"])))
            problems.append(f"{name}: first differing frame {first} ({len(a['hashes'])} old, {len(b['hashes'])} new)")
    return problems


def main(argv: list) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    old, new = (json.loads(Path(p).read_text(encoding="utf-8")) for p in argv[1:])
    problems = compare(old, new)
    print("\n".join(problems) if problems else f"videos unchanged: {len(old)} scenarios match")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
