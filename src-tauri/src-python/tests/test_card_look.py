from services.hudtheme.look import Look, page_class, read_look, themed


def test_missing_or_broken_is_bold():
    assert read_look(None) == Look()
    assert read_look({"look": "neon", "card": "red", "corners": 3, "next": "yes"}) == Look()


def test_fields_fall_back_one_by_one():
    got = read_look({"look": "glass", "card": "red", "text": "#112233", "corners": "pill", "next": {"previous": False}})
    assert got == Look(name="glass", text="#112233", corners="pill", previous=False)


def test_solid_colors():
    theme = {"panel": "#111111", "text": "#FFFFFF", "ink": "#FFFFFF", "gold": "#E6E6E6"}
    out = themed(theme, Look(name="solid"))
    assert (out["panel"], out["text"], out["gold"]) == ("#FFFFFF", "#1A1A1A", "#5F6368")
    assert themed(theme, Look(name="solid", card="#203040"))["text"] == "#FFFFFF"
    assert themed(theme, Look(name="solid", card="#203040"))["gold"] == "#D4D8E0"


def test_bold_untouched_and_classes():
    theme = {"panel": "#FFFFFF", "text": "#1A1A1A", "ink": "#1A1A1A", "gold": "#1A1A1A"}
    assert themed(theme, Look()) is theme
    assert page_class(Look()) == ""
    assert page_class(Look(name="minimal", corners="square")) == "look-minimal corners-square"
