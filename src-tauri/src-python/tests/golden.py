"""Compare against tests/golden/. NAVIVI_UPDATE_GOLDENS=1 rewrites the files; a missing one fails."""

import os
from pathlib import Path

import cv2
import numpy as np

GOLDEN = Path(__file__).parent / "golden"


def _path(name: str) -> tuple[Path, bool]:
    path, update = GOLDEN / name, os.environ.get("NAVIVI_UPDATE_GOLDENS") == "1"
    if update:
        GOLDEN.mkdir(exist_ok=True)
    else:
        assert path.exists(), f"golden missing: {path}"
    return path, update


def check_text(name: str, text: str) -> None:
    path, update = _path(name)
    if update:
        path.write_text(text, encoding="utf-8", newline="\n")
    assert text == path.read_text(encoding="utf-8")


def check_image(name: str, image: np.ndarray) -> None:
    path, update = _path(name)
    if update:
        cv2.imencode(".png", image)[1].tofile(str(path))
    expected = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)
    assert image.shape == expected.shape, f"{name}: size {image.shape} != {expected.shape}"
    # 2 levels: numpy's float math rounds differently across CPUs; a moved or restyled pixel is far past that.
    ys, xs = np.nonzero(np.any(cv2.absdiff(image, expected) > 2, axis=2))
    assert not len(ys), f"{name}: {len(ys)} pixels differ, in x {xs.min()}-{xs.max()}, y {ys.min()}-{ys.max()}"
