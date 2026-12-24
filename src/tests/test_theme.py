import re
import pytest
import preferences
import theme


def contrast(a,b):
    a,b=sorted((theme.luminance(a),theme.luminance(b)),reverse=True)
    return (a+.05)/(b+.05)


@pytest.fixture(autouse=True)
def restore():
    yield
    theme.apply()


@pytest.mark.parametrize("name",theme.PALETTES)
def test_text_is_readable_in_every_theme(name):
    theme.apply(name)
    for back in (theme.BG,theme.SIDE,theme.PANEL,theme.FIELD):
        assert contrast(theme.INK,back)>=7
        for color in (theme.ACCENT,theme.SOFT,theme.MINT):
            assert contrast(color,back)>=4.5
    assert contrast(theme.ACCENT,theme.BG)>=4.5 and contrast(theme.INK,theme.SELECT)>=4.5


@pytest.mark.parametrize("color",["#000000","#0000ff","#400000","#ffffff"])
def test_own_accent_stays_readable(color):
    for name in theme.PALETTES:
        theme.apply(name,color)
        assert contrast(theme.ACCENT,theme.FIELD)>=3 and re.fullmatch("#[0-9a-f]{6}",theme.ACCENT)


def test_settings_reject_unknown_theme_and_color():
    cfg=preferences.clean({"theme":"exile","accent":"#12abEF"})
    assert (cfg["theme"],cfg["accent"])==("exile","#12abEF")
    cfg=preferences.clean({"theme":"gone","accent":"red"})
    assert (cfg["theme"],cfg["accent"])==(theme.DEFAULT,"")
