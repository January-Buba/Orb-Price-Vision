import sys
import types
for name in ("keyboard","tkinter"):
    sys.modules.setdefault(name,types.ModuleType(name))
import preferences
import price_floor
from test_totals_pills import make_overlay

RATES={"chaos":20,"exalted":300}


def slots(*totals):
    return [dict(rect=(10,10,50,50),unit_value=t,total=t) for t in totals]


def test_only_labels_from_the_chosen_price():
    # 6 div, 1 div, 12 chaos, 1 chaos, 0.5 chaos and an item without a price
    items=slots(6,1,.6,.05,.025)+[dict(rect=(0,0,9,9),unit_value=None,total=0)]
    texts=[[s[2] for s in price_floor.specs(items,RATES,i)] for i in range(5)]
    assert texts==[["6 div","1 div","12 chaos","1.0 chaos","7.5 ex"],
                   ["120 chaos","20 chaos","12 chaos","1.0 chaos"],
                   ["120 chaos","20 chaos","12 chaos"],
                   ["6 div","1 div"],
                   ["6 div"]]
    assert price_floor.specs(items,{},1)==[]


def test_saved_choice_is_checked():
    assert preferences.clean({"stash_floor":4})["stash_floor"]==4
    for bad in (5,-1,True,"1"):
        assert preferences.clean({"stash_floor":bad})["stash_floor"]==0


def test_buttons_come_only_with_a_stash():
    ov=make_overlay()
    bars=[]
    ov.local=str
    ov.floor_bar=lambda paint:(bars.append(1),paint(3))
    ov._show_scan_results([(1,2,"all")],[],[],"","")
    ov.root.run_due()
    assert not bars and ov.labels.drawn[-1][0]==[(1,2,"all")]
    ov._show_scan_results([(1,2,"all")],[],[],"","",lambda choice:[(1,2,choice)])
    ov.root.run_due()
    assert bars and ov.labels.drawn[-1][0]==[(1,2,"3")]
