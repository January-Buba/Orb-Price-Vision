import sys
import types
from unittest.mock import patch
for name in ("keyboard","tkinter"):
    sys.modules.setdefault(name,types.ModuleType(name))
import coins
import deals
import preferences
import price_floor
from price_sources import week_change
from test_totals_pills import make_overlay

RATES={"chaos":20,"exalted":300}


def slots(*totals):
    return [dict(name=f"Item {i}",rect=(10,10,50,50),unit_value=t/2,total=t) for i,t in enumerate(totals)]


def texts(items,changes={},**cfg):
    found,frames=price_floor.specs(items,RATES,changes,preferences.clean({"stash_glow":[0,"div"],**cfg}))
    return [s[2] for s in found],len(frames)


def test_only_labels_from_the_chosen_price():
    # 6 div, 1 div, 12 chaos, 1 chaos, 0.5 chaos and an item without a price
    items=slots(6,1,.6,.05,.025)+[dict(rect=(0,0,9,9),unit_value=None,total=0)]
    assert [texts(items,stash_floor=i)[0] for i in range(5)]==[
        ["6 div","1 div","12 chaos","1.0 chaos","7.5 ex"],
        ["120 chaos","20 chaos","12 chaos","1.0 chaos"],
        ["120 chaos","20 chaos","12 chaos"],
        ["6 div","1 div"],
        ["6 div"]]
    own=[[30,"ex"],[.5,"div"],[1,"div"],[5,"div"]]
    assert texts(items,stash_floor=1,stash_floors=own)[0]==["1800 ex","300 ex","180 ex"]
    assert texts(items,stash_floor=2,stash_floors=own)[0]==["6 div","1 div","0.6 div"]
    assert price_floor.over(items,[1,"chaos"],{})==[]   # no rate, nothing to compare with


def test_one_item_instead_of_the_stack():
    assert texts(slots(6,1),stash_floor=3,stash_per_unit=True)[0]==["3 div"]


def test_frames_and_trend():
    items=slots(6,1)
    assert texts(items,stash_glow=[5,"div"])[1]==1
    assert texts(items,stash_glow=[0,"div"])[1]==0
    changes={"item 0":31.0,"item 1":-30.0}
    assert texts(items,changes,trend_from=30)[0]==["6 div ▲","1 div ▼"]
    assert texts(items,changes,trend_from=0)[0]==["6 div","1 div"]
    assert [week_change(line) for line in ({"sparkline":{"totalChange":-5}},{"sparkLine":{"totalChange":7.5}},{"sparkline":None},{})]==[-5,7.5,0,0]


def test_saved_limits_are_checked():
    clean=preferences.clean
    assert clean({"stash_floor":4})["stash_floor"]==4
    for bad in (5,-1,True,"1"):
        assert clean({"stash_floor":bad})["stash_floor"]==0
    good=[[2,"ex"],[1.5,"chaos"],[1,"div"],[9,"div"]]
    assert clean({"stash_floors":good})["stash_floors"]==good
    for bad in (good[:3],[[0,"ex"],*good[1:]],[[1,"gold"],*good[1:]],[[float("nan"),"ex"],*good[1:]],["x"]*4):
        assert clean({"stash_floors":bad})["stash_floors"]==price_floor.FLOORS
    assert clean({"ritual_floor":[0,"div"]})["ritual_floor"]==[0,"div"]
    assert clean({"ritual_floor":[-1,"div"]})["ritual_floor"]==[0,"chaos"]


def test_currency_as_a_picture():
    units={"chaos":"C","ex":"Ex","div":"Div"}
    class Path:
        def __init__(self,there): self.there=there
        def exists(self): return self.there
    with patch.object(coins,"path",return_value=Path(True)):
        assert coins.mark("★ 2.6 chaos ▲","text",units)=="★ 2.6 chaos ▲"
        assert coins.mark("★ 2.6 chaos ▲","icon",units)=="★ 2.6 \ue001 ▲"
        assert coins.mark("Stash: 5 div","both",units)=="Stash: 5 \ue003 Div"
        assert coins.mark("★ Chaos Orb x2 — 7 ex","icon",units)=="★ Chaos Orb x2 — 7 \ue002"
    with patch.object(coins,"path",return_value=Path(False)):   # not downloaded yet
        assert coins.mark("5 div","icon",units)=="5 div"
    assert preferences.clean({"price_style":"both"})["price_style"]=="both"
    assert preferences.clean({"price_style":"x"})["price_style"]=="text"


def test_first_steps_only_for_a_new_player():
    assert not preferences.clean({})["welcomed"]
    assert preferences.clean({"lang":"en"})["welcomed"]
    assert not preferences.clean({"lang":"en","welcomed":False})["welcomed"]


def test_buttons_come_only_with_a_stash():
    ov=make_overlay()
    bars=[]
    ov.local=str
    ov.floor_bar=lambda paint:(bars.append(1),paint())
    ov._show_scan_results([(1,2,"all")],[],[],"","")
    ov.root.run_due()
    assert not bars and ov.labels.drawn[-1][0]==[(1,2,"all")]
    ov._show_scan_results([(1,2,"all")],[],[],"","",lambda:([(1,2,"dear")],[(0,0,9,9)]))
    ov.root.run_due()
    assert bars and ov.labels.drawn[-1][0]==[(1,2,"dear")]


def test_best_currency_ignores_thin_pairs():
    assert deals.slug("Uncut Skill Gem (Level 19)")=="uncut-skill-gem-level-19"
    assert deals.slug("Zarokh's Reliquary Key: Against the Darkness")=="zarokhs-reliquary-key:-against-the-darkness"
    rows=deals.ways([("div",.4,900),("chaos",6,500),("ex",60,5)],RATES)
    assert [(r["currency"],round(r["cost"],3),r["thin"]) for r in rows]==[("chaos",.3,False),("div",.4,False),("ex",.2,True)]
    assert round(rows[1]["over"],2)==.33
    assert deals.ways([],RATES)==[]


def test_pairs_are_asked_once_and_checked():
    page={"pairs":[{"id":"divine","rate":.4,"volumePrimaryValue":9},{"id":"chaos","rate":0},{"id":"annul","rate":1}]}
    deals._seen.clear()
    with patch.object(deals,"_http_json",return_value=(page,{})) as get:
        for _ in range(2):
            assert deals.pairs("L","Currency","Orb of Annulment")==[("div",.4,9)]
    get.assert_called_once()
    assert "id=orb-of-annulment" in get.call_args.args[0]
