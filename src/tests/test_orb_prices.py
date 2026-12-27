import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from types import SimpleNamespace
import locales
import orb_prices
import preferences
from PIL import Image


def test_currency_icons_are_optional_and_keep_profile_abbreviations():
    cfg = preferences.clean({"short_divine":"D","short_exalted":"E","short_chaos":"C"})
    assert cfg["currency_icons"] is False
    for local in (locales.translate, locales.abbreviate):
        app = SimpleNamespace(cfg=cfg, local=lambda s:local(s, {"div":"D","chaos":"C","ex":"E"}))
        raw = "★ 1 div · 2 chaos · 3,5 ex"
        assert orb_prices.game_text(app,raw) == "★ 1 D · 2 C · 3,5 E"
        cfg["currency_icons"] = True
        assert preferences.clean(cfg)["currency_icons"]
        rendered = orb_prices.game_text(app,raw)
        assert [orb_prices.SYMBOLS[c] for c in rendered if c in orb_prices.SYMBOLS] == ["div","chaos","ex"]
        assert not orb_prices.SPLIT.search(orb_prices.game_text(app,"Chaos Orb / ?"))
        cfg["currency_icons"] = False


def test_all_orbs_packaged():
    for slug in orb_prices.ORBS.values():
        with Image.open(orb_prices.ASSETS / (slug+"-orb.webp")) as im:
            im.load()
            assert min(im.size)>=24
