import numpy as np
from PIL import Image

from services import tuning
from services.vdoprocessing import jump_cut


def _photo(path, size=(2400, 1350)):
    """Black frame with a white centre square."""
    w, h = size
    im = np.zeros((h, w, 3), np.uint8)
    im[h // 2 - 100:h // 2 + 100, w // 2 - 100:w // 2 + 100] = 255
    Image.fromarray(im).save(path)
    return str(path)


class _FakePipe:
    def __init__(self):
        self.calls = []

    def __call__(self, **kw):
        self.calls.append(kw)
        return type("R", (), {"images": [Image.new("RGB", (kw["width"], kw["height"]), (255, 0, 0))]})()


def _fake_sdxl(monkeypatch):
    from services.vdoprocessing import local_pan_generator as lpg

    pipe = _FakePipe()
    monkeypatch.setattr(tuning, "ATTRACTION_AI_SURROUNDINGS", True)
    monkeypatch.setattr(lpg, "_cuda_available", lambda: True)
    monkeypatch.setattr(lpg, "_describe_scene", lambda img: "a station")
    monkeypatch.setattr(lpg, "_get_pipe", lambda: pipe)
    monkeypatch.setattr(lpg, "_free_gpu_memory", lambda: None)  # would import torch, which CI does not have
    monkeypatch.setattr(jump_cut, "_run_outpaint", jump_cut._outpaint_file)
    return pipe


def test_ai_wide_keeps_the_real_photo_in_the_middle(tmp_path, monkeypatch):
    pipe = _fake_sdxl(monkeypatch)
    photo = Image.new("RGB", (1600, 900), (0, 0, 255))
    wide = np.array(jump_cut.outpaint_wide(photo, 1280, 704))
    assert tuple(wide[352, 640]) == (0, 0, 255)  # real photo
    assert tuple(wide[5, 5]) == (255, 0, 0)  # AI ring
    kw = pipe.calls[0]
    assert (kw["width"], kw["height"]) == tuning.ATTRACTION_JUMP_CUT_AI_SIZE
    assert kw["prompt"].startswith("a station")
    mask = np.array(kw["mask_image"])
    assert mask[0, 0] == 255 and mask[kw["height"] // 2, kw["width"] // 2] == 0


def test_the_ai_wide_frame_is_kept_and_reused(tmp_path, monkeypatch):
    pipe = _fake_sdxl(monkeypatch)
    photo = _photo(tmp_path / "p.png")
    first = jump_cut.ai_wide(photo, 640, 352)
    assert first is not None and jump_cut.ai_wide_path(photo, tuning.LTXV_WIDTH, tuning.LTXV_HEIGHT).is_file()
    assert jump_cut.ai_wide(photo, 640, 352) is not None
    assert len(pipe.calls) == 1


def test_a_failed_outpaint_gives_no_wide_frame(tmp_path, monkeypatch):
    from services.vdoprocessing import local_pan_generator as lpg

    _fake_sdxl(monkeypatch)
    monkeypatch.setattr(lpg, "_get_pipe", lambda: (_ for _ in ()).throw(RuntimeError("oom")))
    assert jump_cut.ai_wide(_photo(tmp_path / "p.png"), 640, 352) is None


def test_a_big_photo_is_used_as_is(tmp_path):
    big = _photo(tmp_path / "p.png")
    assert jump_cut.upscaled_photo(big, tmp_path / "job_config.json") == big


def test_a_small_photo_uses_its_upscaled_copy(tmp_path, monkeypatch):
    from services.vdoprocessing.videopipeline import upscale_step

    small = _photo(tmp_path / "s.png", (400, 225))
    copy = upscale_step.cached_path(tmp_path, small)
    calls = []

    def fake_upscale(config_path, force=False):
        calls.append(config_path)
        copy.parent.mkdir(parents=True, exist_ok=True)
        _photo(copy)

    monkeypatch.setattr(upscale_step, "upscale_waypoint_images", fake_upscale)
    assert jump_cut.upscaled_photo(small, tmp_path / "job_config.json") == str(copy)
    assert len(calls) == 1
    assert jump_cut.upscaled_photo(small, tmp_path / "job_config.json") == str(copy)
    assert len(calls) == 1
