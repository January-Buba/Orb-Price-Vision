from dataclasses import replace
import pytest
import preferences
import rare_advisor
from guest_trade import Quote
from item_parser import parse_item

ITEM=parse_item("""Item Class: Rings
Rarity: Rare
Doom Song
Gold Ring
--------
Item Level: 80
--------
+100 to maximum Life
+35% to Fire Resistance
+25% to Cold Resistance""")
Q=Quote("10 chaos",1,"Doom Song","Gold Ring",80,
        ("+100 to maximum Life","+35% to Fire Resistance","+25% to Cold Resistance"),(),())


def test_rank():
    close=replace(Q,explicit=("+90 to maximum Life",*Q.explicit[1:]))
    rows=rare_advisor.matches(ITEM,[close,replace(Q,base="Iron Ring"),Q,replace(Q,corrupted=True),
                               replace(Q,explicit=Q.explicit[1:]),replace(Q,explicit=())])
    assert [r[2] for r in rows]==[Q,close]
    assert rows[0][:2]==(1,3)
    assert rows[1][0]<1


def test_support():
    quotes=[replace(Q,listing_seller=i,price=f"{10+i} chaos") for i in range(1,8)]
    rows=rare_advisor.matches(ITEM,quotes)
    band,unit=rare_advisor.guidance(rows,{})
    assert unit=="chaos" and band.middle==14 and band.used==7
    assert rare_advisor.guidance(rows[:3]*5,{}) is None
    assert rare_advisor.guidance(rare_advisor.matches(ITEM,quotes+[replace(Q,price="1 div")]),{}) is None


@pytest.mark.parametrize("scale,want",[(70,70),(150,150),(900,150),(-1,70),("100",100)])
def test_windows(scale,want):
    cfg=preferences.clean(dict(ui_scale=scale,pinned=["army","labels","bogus"],
                          panel_alpha={"map":35,"army":75,"xyz":99},temple_pos=[.1,.9],army_pos=[-1,2]))
    assert cfg["ui_scale"]==want
    assert cfg["pinned"]==["army"] and cfg["panel_alpha"]=={"army":75}
    assert cfg["temple_pos"]==[.1,.9] and cfg["army_pos"]==[]
