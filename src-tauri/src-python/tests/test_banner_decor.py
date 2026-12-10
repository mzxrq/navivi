from services.hudtheme import cards, layout, model, render

DECOR = "<style>div{position:absolute;left:0;top:0;width:50%;height:100%;background:#ff0000}</style><div></div><script>document.body.style.background='blue'</script>"


def _banner(**fields):
    return layout.merge({}, {"custom1": {"w": 200, "h": 100, "items": [], **fields}})["custom1"]


def test_a_decorated_banner_is_see_through_where_the_html_draws_nothing_and_its_scripts_do_not_run():
    card = cards.custom_card(model.load_theme("light"), _banner(decor=DECOR), {})
    picture = render.render_cards([card], 1)[0]
    pad = render.PAD
    assert picture.getpixel((pad + 40, pad + 50))[:3] == (255, 0, 0)
    assert picture.getpixel((pad + 160, pad + 50))[3] < 10   # transparent: no panel, no script's blue


def test_decor_must_be_a_string_of_reasonable_size():
    assert _banner(decor=5).decor is None and _banner(decor="x" * 100_001).decor is None
    assert _banner(decor="<b>ok</b>").decor == "<b>ok</b>"
