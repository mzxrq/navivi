import pytest

from services.page_layout import default_layout, layout_from_config, side_by_side, validate_layout


def test_default_has_no_sections_and_is_valid():
    assert validate_layout(default_layout()) == {"sections": []}
    assert layout_from_config({}) == default_layout() == layout_from_config(None)


def test_side_by_side_is_valid_and_independent():
    d = side_by_side()
    assert validate_layout(d) is d
    d["sections"].clear()
    assert side_by_side()["sections"]


@pytest.mark.parametrize("mutate,match", [
    (lambda s: s[0].update(kind="map"), "kind"),
    (lambda s: s[1].update(id="pic"), "duplicate"),
    (lambda s: s[0].update(w=0.0), "at least"),
    (lambda s: s[0].update(x=0.8), "inside the frame"),
    (lambda s: s[0].update(x="0"), "number"),
    (lambda s: s[0].update(fit="stretch"), "fit"),
])
def test_invalid(mutate, match):
    d = side_by_side()
    mutate(d["sections"])
    with pytest.raises(ValueError, match=match):
        validate_layout(d)


def test_not_an_object():
    with pytest.raises(ValueError):
        validate_layout([])


def test_card_styles_lists_the_custom_banner_styles(tmp_path, monkeypatch):
    from services.cli.scene_commands import run_scene_action

    monkeypatch.setenv("NAVIVI_STYLES_DIR", str(tmp_path))
    (tmp_path / "custom").mkdir()
    (tmp_path / "custom" / "mine.html").write_text('<div class="card"></div>', encoding="utf-8")

    reply = run_scene_action("card_styles", {"card": "custom"})

    assert reply["success"] and {"default", "mine"} <= set(reply["styles"])


def test_pages_hold_their_own_sections_and_the_flat_shape_serves_both():
    from services.page_layout import sections_for

    flat = {"layout": side_by_side()}
    assert sections_for(flat, "leg") == sections_for(flat, "stop") == side_by_side()["sections"]
    paged = {"layout": {"pages": {"leg": {"sections": side_by_side()["sections"]}}}}
    assert sections_for(paged, "leg") and sections_for(paged, "stop") == []
    assert sections_for({}, "leg") == []


def test_pages_are_validated():
    with pytest.raises(ValueError):
        validate_layout({"pages": {"overview": {"sections": []}}})
    with pytest.raises(ValueError):
        validate_layout({"pages": {"leg": {"sections": [{"id": "a", "kind": "nope", "x": 0, "y": 0, "w": 1, "h": 1}]}}})


def test_a_leg_in_a_half_renders_at_the_halfs_own_shape():
    from services.page_layout import leg_frame, side_by_side

    assert leg_frame({"layout": side_by_side()}) == (960, 1080)  # a tall half: the route is centered in it
    assert leg_frame({}) is None and leg_frame({"layout": {"sections": [{"id": "l", "kind": "leg_video", "x": 0, "y": 0, "w": 1, "h": 1}]}}) is None


def test_the_hud_comes_from_the_project_settings_before_an_old_hud_json(tmp_path):
    import json

    from services.hudtheme import layout

    assert layout.read(tmp_path) is None and layout.fingerprint(tmp_path) is None
    (tmp_path / "hud.json").write_text(json.dumps({"theme": "sea"}), encoding="utf-8")
    assert layout.read(tmp_path)["theme"] == "sea"  # an older project

    (tmp_path / "job_config.json").write_text(json.dumps({"settings": {"hud": {"theme": "auto", "layout": {"custom1": {"items": []}}}}}), encoding="utf-8")
    found = layout.read(tmp_path)
    assert found["theme"] == "auto" and "custom1" in found["layout"]
    first = layout.fingerprint(tmp_path)
    (tmp_path / "job_config.json").write_text(json.dumps({"settings": {"hud": {"theme": "sea"}}}), encoding="utf-8")
    assert layout.fingerprint(tmp_path) != first  # a changed setting re-renders

    (tmp_path / "job_config.json").write_text(json.dumps({"settings": {"hud": {"theme": "classic"}}}), encoding="utf-8")
    assert layout.read(tmp_path) is None  # "classic" turns it off, whatever an old file says


def test_the_page_layout_reaches_the_renderers_config(tmp_path):
    from pathlib import Path

    from services.page_layout import leg_frame, sections_for, side_by_side
    from services.vdoprocessing.videopipeline.animator_config import build_animator_config

    def build(project_config):
        return build_animator_config(
            config_path=tmp_path / "job_config.json", force=False, is_full_pipeline_render=True, marker_base_dir=Path(tmp_path),
            marker_color_bgr=(0, 0, 0), output_video_dir=str(tmp_path), overview_audio_duration=None, overview_cue_times=None,
            overview_duration=10, overview_stale=False, project_config=project_config, project_config_path=str(tmp_path / "job_config.json"),
            route_marker=None, seg_durations=None, settings={}, use_pydeck_pedestrian=True)

    config = build({"layout": side_by_side()})
    assert sections_for(config, "leg") and leg_frame(config) == (960, 1080)  # a leg reads it to fill its half and to write its banners aside
    assert "layout" not in build({})  # no layout: the legs' fingerprints stay as they were
