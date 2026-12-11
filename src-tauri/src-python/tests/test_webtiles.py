"""Web tile mosaic (services/mapfetcher/webtiles.py). Reference numbers were recorded from mercantile 1.2.1."""
import io

import pytest
import requests
from PIL import Image

from services.mapfetcher import maptile, webtiles

PROVIDER = {"url": "https://t.example/{id}/{z}/{x}/{y}{r}?access_token={accessToken}",
            "id": "style", "r": "", "accessToken": "pk.secret"}
ONE_TILE = (139.70, 35.65, 139.701, 35.651)  # inside a single z14 tile


@pytest.mark.parametrize("box,zoom,expected", [
    ((139.70, 35.65, 139.78, 35.70), 14, (14549, 14553, 6450, 6453)),
    ((-0.13, 51.49, -0.10, 51.52), 16, (32744, 32749, 21788, 21797)),
    ((-180, -89, 180, 89), 2, (0, 3, 0, 3)),
    ((135.0, 34.9, 135.3, 35.0), 12, (3584, 3587, 1622, 1623)),
])
def test_tile_range_matches_mercantile(box, zoom, expected):
    assert webtiles.tile_range(*box, zoom) == expected


class _Reply:
    def __init__(self, status=200, content=None):
        self.status_code = status
        if content is None:
            buf = io.BytesIO()
            Image.new("RGB", (4, 4), (10, 20, 30)).save(buf, "PNG")
            content = buf.getvalue()
        self.content = content


def _serve(monkeypatch, *replies):
    """Answers each request with the next reply, then with good tiles. Returns the requested URLs."""
    seen, queue = [], list(replies)

    def get(url, **kwargs):
        seen.append(url)
        reply = queue.pop(0) if queue else _Reply()
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(webtiles.requests, "get", get)
    return seen


def _fetch(tmp_path, box=ONE_TILE, zoom=14, provider=PROVIDER):
    return webtiles.fetch_mosaic(provider, *box, zoom, tmp_path, wait=0, max_retries=2)


def test_mapbox_is_asked_for_the_same_z_x_y_with_no_zoom_offset(monkeypatch, tmp_path):
    # maptile's zoom calibration depends on it. The address is the one contextily 1.7.1 built.
    seen = _serve(monkeypatch)
    provider = {**maptile.TileDownloader.MAPBOX_PROVIDER, "id": "mapbox/streets-v12", "r": "@2x", "accessToken": "pk.x"}
    _fetch(tmp_path, provider=provider)
    assert seen == ["https://api.mapbox.com/styles/v1/mapbox/streets-v12/tiles/14/14549/6453@2x?access_token=pk.x"]


def test_mosaic_and_extent_cover_whole_tiles(monkeypatch, tmp_path):
    seen = _serve(monkeypatch)
    img, extent = _fetch(tmp_path, (139.70, 35.65, 139.78, 35.70))
    assert img.shape == (4 * 4, 5 * 4, 4)
    assert extent == pytest.approx((15549126.041883692, 15561355.96640932, 4251121.765108364, 4260905.704728865))
    assert len(seen) == 20
    assert seen[0] == "https://t.example/style/14/14549/6450?access_token=pk.secret"


def test_second_fetch_is_served_from_disk_even_with_another_key(monkeypatch, tmp_path):
    seen = _serve(monkeypatch)
    _fetch(tmp_path)
    _fetch(tmp_path, provider={**PROVIDER, "accessToken": "pk.other"})
    assert len(seen) == 1
    assert not any("pk." in str(p) for p in tmp_path.rglob("*"))


def test_another_style_is_not_served_the_first_ones_tiles(monkeypatch, tmp_path):
    seen = _serve(monkeypatch)
    _fetch(tmp_path)
    _fetch(tmp_path, provider={**PROVIDER, "id": "other"})
    assert len(seen) == 2


@pytest.mark.parametrize("status", [429, 503])
def test_busy_provider_is_retried(monkeypatch, tmp_path, status):
    seen = _serve(monkeypatch, _Reply(status))
    _fetch(tmp_path)
    assert len(seen) == 2


def test_unreadable_image_is_retried(monkeypatch, tmp_path):
    seen = _serve(monkeypatch, _Reply(content=b"not an image"))
    _fetch(tmp_path)
    assert len(seen) == 2


@pytest.mark.parametrize("status,words", [(401, "401 Unauthorized"), (403, "403 Forbidden"), (404, "404 Not Found")])
def test_refusals_fail_at_once_without_the_key(monkeypatch, tmp_path, status, words):
    seen = _serve(monkeypatch, _Reply(status))
    with pytest.raises(RuntimeError, match=words) as err:
        _fetch(tmp_path)
    assert len(seen) == 1 and "pk.secret" not in str(err.value)


def test_network_error_does_not_show_the_key(monkeypatch, tmp_path):
    _serve(monkeypatch, requests.ConnectionError("url: /style?access_token=pk.secret"))
    with pytest.raises(RuntimeError, match="ConnectionError") as err:
        _fetch(tmp_path)
    assert "pk.secret" not in str(err.value) and err.value.__suppress_context__


def test_gives_up_after_the_retries(monkeypatch, tmp_path):
    seen = _serve(monkeypatch, *[_Reply(429)] * 5)
    with pytest.raises(RuntimeError, match="429"):
        _fetch(tmp_path)
    assert len(seen) == 3
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]
