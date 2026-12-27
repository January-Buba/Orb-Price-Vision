from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from market_filter import bounds,select

DATA={"Currency":[("Chaos Orb",.05),("Divine Orb",1)],"Unique":[("Example",.1)]}
RATES={"chaos":20,"exalted":300}


def names(q="",cat="∗",only=False,limits=(None,None)):
    return [row[0] for row in select(DATA,q,cat,{"Chaos Orb","Example"},only,limits)]


def test_bilingual_keywords_in_any_order():
    assert names("хаоса  СФЕРА")==names("orb хаоса")==names("orb chaos")==["Chaos Orb"]
    assert names("сфера missing")==[]


def test_combined_category_and_stars():
    assert names(cat="Currency",only=True)==["Chaos Orb"]
    assert names(only=True,limits=(.1,None))==["Example"]


@pytest.mark.parametrize("unit,value",[("chaos","1"),("exalted","15"),("divine","0,05")])
def test_inclusive_range(unit,value):
    assert names(limits=bounds(value,value,unit,RATES))==["Chaos Orb"]


def test_open_ends():
    assert names(limits=bounds("",".05","divine",{}))==["Chaos Orb"]
    assert names(limits=bounds("1","","divine",{}))==["Divine Orb"]
    assert bounds("","","chaos",{})==(None,None)
    assert names(limits=bounds("","0","divine",{}))==[]


@pytest.mark.parametrize("low,high,error",[("NaN","","number"),("-1","","number"),
        ("","0.1.2","number"),("3","2","order"),("1","","rate")])
def test_invalid_input(low,high,error):
    with pytest.raises(ValueError,match=error):
        bounds(low,high,"chaos",{})
