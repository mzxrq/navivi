import json

from services.cli.scene_commands import run_scene_action


def test_scene_list_default_and_own(tmp_path):
    p = tmp_path / "job_config.json"
    p.write_text(json.dumps({"settings": {"enable_intro": False}}), encoding="utf-8")
    r = run_scene_action("scene_list", {"job_config": str(p)})
    assert r["isDefault"] and "navivi.intro" in r["available"]
    p.write_text(json.dumps({"scenes": [{"use": "navivi.overview"}, {"use": "navivi.legs"}]}), encoding="utf-8")
    r = run_scene_action("scene_list", {"job_config": str(p)})
    assert not r["isDefault"] and len(r["scenes"]) == 2 and len(r["available"]) == 4


def test_scene_list_check():
    ok = [{"use": "navivi.overview"}, {"use": "navivi.legs"}]
    assert run_scene_action("scene_list_check", {"scenes": ok}) == {"success": True}
    bad = run_scene_action("scene_list_check", {"scenes": []})
    assert not bad["success"] and "at least one part" in bad["error"]
    assert not run_scene_action("scene_list_check", {})["success"]


def test_scene_list_uses_the_editors_unsaved_settings(tmp_path):
    p = tmp_path / "job_config.json"
    p.write_text(json.dumps({"settings": {"enable_intro": True}}), encoding="utf-8")
    assert run_scene_action("scene_list", {"job_config": str(p)})["scenes"][0]["use"] == "navivi.intro"
    r = run_scene_action("scene_list", {"job_config": str(p), "settings": {"enable_intro": False}})
    assert "navivi.intro" in r["available"]
