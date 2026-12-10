import hashlib
import http.client
import io
import json
import zipfile

import pytest

from services import addons
from services.addons import catalog
from services.addons.loader import enabled_ids
from services.addons.registry import scan
from services.cli import addon_commands
from tests.addons.test_manifest import THEME, VOICE, make

pytestmark = pytest.mark.usefixtures("no_built_ins")


def entry(ident="sunset", kind="theme", version="1.0.0", data=b"", **more):
    return {"id": ident, "name": {"en": "Sunset", "ja": "夕日"}, "description": {"en": "Warm"}, "kind": kind,
            "version": version, "api": 1, "url": f"{catalog.RELEASES}{ident}-{version}/{ident}.nvaddon",
            "sha256": hashlib.sha256(data).hexdigest(), **more}


def serve(monkeypatch, entries, files=None):
    pages = {catalog.INDEX_URL: json.dumps({"addons": entries}).encode(), **(files or {})}
    monkeypatch.setattr(catalog, "_open", lambda url: io.BytesIO(pages[url]))


def ask(lang="en"):
    return addon_commands.run_addon_action("addon_catalog", {"lang": lang})


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path / "Addons"))
    return tmp_path / "Addons"


@pytest.mark.parametrize("have, offered, state", [
    (None, "1.0.0", "install"), ("1.0.0", "1.0.0", "installed"), ("1.9.0", "1.10.0", "update"),
    ("2.0.0", "1.0.0", "installed"), ("1.0-beta", "1.0", "update")])
def test_state_follows_the_installed_version(folder, monkeypatch, have, offered, state):
    if have:
        make(folder, "sunset", {**THEME, "version": have})
    serve(monkeypatch, [entry(version=offered)])
    assert [a["state"] for a in ask()["addons"]] == [state]


def test_an_over_long_version_is_not_read_as_a_number():
    assert catalog._newer("9" * 5000, "1.0.0")


def test_names_come_in_the_asked_language_else_english(monkeypatch):
    serve(monkeypatch, [entry()])
    got = ask("ja")["addons"][0]
    assert (got["name"], got["description"], got["runsCode"]) == ("夕日", "Warm", False)


@pytest.mark.parametrize("bad", [
    "text", {}, entry("Bad Id"), entry("far", api=99), entry("a", kind="scene"), entry("a", kind="importer"),
    entry("seaside", kind="storyboard"), entry("b", url="https://example.com/b.nvaddon"),
    entry("c", url=catalog.RELEASES + "../../../evil/x"), entry("d", sha256="zz"), entry("e", name="not a table"),
    entry("f", api=[1]), entry("g", kind=["theme"])])
def test_a_bad_entry_is_left_out_and_the_rest_stay(monkeypatch, bad):
    serve(monkeypatch, [bad, entry()])
    assert [a["id"] for a in ask()["addons"]] == ["sunset"]


@pytest.mark.parametrize("page", [b"<html>404</html>", b"[]", b" " * (catalog.INDEX_BYTES + 1)],
                         ids=["html", "no-table", "too-large"])  # a 1 MB id does not fit Windows' environment
def test_an_unusable_index_is_one_error(monkeypatch, page):
    monkeypatch.setattr(catalog, "_open", lambda url: io.BytesIO(page))
    reply = ask()
    assert reply["success"] is False and "add-on list" in reply["error"]


def test_offline_is_one_error(monkeypatch):
    def offline(url):
        raise OSError("no network")
    monkeypatch.setattr(catalog, "_open", offline)
    reply = ask()
    assert reply["success"] is False and "add-on list" in reply["error"]


def test_a_built_in_hides_what_could_not_replace_it(tmp_path, monkeypatch):
    builtin = tmp_path / "builtin"
    make(builtin, "robot", VOICE)
    make(builtin, "walk", {**THEME, "id": "walk", "kind": "storyboard"})
    monkeypatch.setattr(addons, "BUILTIN_DIR", builtin)
    serve(monkeypatch, [entry("robot", kind="voice"), entry("walk", kind="storyboard")])
    got = catalog.listing(scan(builtin), "en")
    assert [(a["id"], a["state"], a["runsCode"]) for a in got] == [("walk", "install", False)]


def nvaddon(manifest):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as bundle:
        bundle.writestr("addon.json", json.dumps(manifest))
    return out.getvalue()


def offer(monkeypatch, manifest, sent=None, **change):
    data = nvaddon(manifest)
    item = {**entry(manifest["id"], manifest["kind"], manifest["version"], data), **change}
    serve(monkeypatch, [item], {item["url"]: data if sent is None else sent})


def get(ident="sunset", confirm=False):
    return addon_commands.run_addon_action("addon_install_catalog", {"id": ident, "confirmCode": confirm})


def test_a_listed_addon_installs(folder, monkeypatch):
    offer(monkeypatch, THEME)
    assert get()["success"] and (folder / "sunset" / "addon.json").is_file()


@pytest.mark.parametrize("sent", [b"", b"not the file"])
def test_a_wrong_or_cut_off_download_keeps_what_is_installed(folder, monkeypatch, sent):
    make(folder, "sunset", {**THEME, "version": "0.9.0"})
    offer(monkeypatch, THEME, sent=sent)
    assert "does not match" in get()["error"]
    assert "0.9.0" in (folder / "sunset" / "addon.json").read_text(encoding="utf-8")


def test_a_download_over_the_limit_is_refused(folder, monkeypatch):
    monkeypatch.setattr(catalog, "MAX_BYTES", 10)
    offer(monkeypatch, THEME)
    assert "too large" in get()["error"] and not (folder / "sunset").exists()


def test_an_id_that_is_not_listed_is_refused(monkeypatch):
    serve(monkeypatch, [])
    assert "not in the add-on list" in get()["error"]


def test_a_file_with_another_id_is_refused(folder, monkeypatch):
    data = nvaddon({**THEME, "id": "other"})
    item = entry(data=data)
    serve(monkeypatch, [item], {item["url"]: data})
    assert "holds another add-on (other)" in get()["error"] and not (folder / "other").exists()


def test_a_download_that_breaks_off_is_a_failed_download(folder, monkeypatch):
    class Cut(io.BytesIO):
        def read(self, *args):
            raise http.client.IncompleteRead(b"")

    item = entry()
    index = json.dumps({"addons": [item]}).encode()
    monkeypatch.setattr(catalog, "_open", lambda url: io.BytesIO(index) if url == catalog.INDEX_URL else Cut())
    assert "download failed" in get()["error"] and not (folder / "sunset").exists()


def test_code_calling_itself_a_theme_still_asks(folder, monkeypatch):
    offer(monkeypatch, {**VOICE, "id": "robot"}, kind="theme")
    assert "needs the user's confirmation" in get("robot")["error"]
    assert get("robot", confirm=True)["success"]


def test_an_update_of_a_switched_on_code_addon_is_switched_off(folder, monkeypatch):
    make(folder, "robot", VOICE)
    addon_commands.run_addon_action("addon_enable", {"id": "robot", "enabled": True})
    offer(monkeypatch, {**VOICE, "version": "2.0.0"})
    assert get("robot", confirm=True)["success"] and "robot" not in enabled_ids()
