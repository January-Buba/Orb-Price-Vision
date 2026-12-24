"""Currency abbreviations chosen by the player."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import locales
import preferences
from valuation import compare

UNITS={"chaos":"C","ex":"Ex","div":"Div"}


def test_defaults_and_cleaning():
    cfg=preferences.clean({})
    assert (cfg["short_chaos"],cfg["short_exalted"],cfg["short_divine"])==("C","Ex","Div")
    cfg=preferences.clean({"short_chaos":"  ","short_exalted":" e x ","short_divine":"D"*50})
    assert (cfg["short_chaos"],cfg["short_exalted"],cfg["short_divine"])==("C","ex","D"*8)


def test_prices_use_them():
    text="1 div = 20 chaos = 300 ex"
    assert locales.abbreviate(text,UNITS)==locales.translate(text,UNITS)=="1 Div = 20 C = 300 Ex"
    assert locales.abbreviate("<0.01 ex · 2.5 div/h",UNITS)=="<0.01 Ex · 2.5 Div/h"
    assert locales.translate("2.5 div/h",UNITS)=="2.5 Div/ч"
    assert locales.translate("What 1 div buys",UNITS)=="Что можно купить за 1 Div"
    # Only units change, not words; special characters are taken literally.
    assert locales.abbreviate("Best to sell for chaos: Chaos Orb",UNITS)=="Best to sell for chaos: Chaos Orb"
    assert locales.abbreviate("2 chaos",{**UNITS,"chaos":r"\\1"})==r"2 \\1"


def test_entered_prices_accept_them():
    rates={"exalted":100,"chaos":20}
    for hint in (locales.abbreviate("10 ex; 2 chaos; 0.1 div",UNITS),locales.translate("10 ex; 2 chaos; 0.1 div",UNITS)):
        assert compare(hint,rates,UNITS)[0]==.1
    assert compare("20 ¢; 1 d.",rates,{"chaos":"¢","ex":"Ex","div":"D."})[0]==1
