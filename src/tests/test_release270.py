from types import SimpleNamespace
import pytest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import price_watch,preferences,trade_search
from item_parser import parse_item


def test_reward_switch_and_rows():
    import live_scan as live
    cfg=preferences.clean(dict(auto_ritual=True,auto_expedition=False))
    assert not live.repeat_enabled(cfg,("ritual",))
    cfg["reward_refresh"]=True
    assert live.repeat_enabled(cfg,("ritual",))
    assert not live.repeat_enabled(cfg,None) and not live.repeat_enabled(cfg,("runes",))
    offers=[dict(total=2,rect=(0,30,10,10)),dict(total=1,rect=(0,0,10,10))]
    assert [i for i,_ in live.vendor_rows(offers)]==["2","1"]


def test_temple_projection():
    import temple,strategy
    s=temple.empty()
    s["board"][49]="architect"
    s["hand"]=[{"k":"path"},{"k":"path"}]
    plan=strategy.route(s)
    change=plan["steps"][0]["progress"][0]
    assert change["what"]=="architect" and change["before"]>change["after"]
    assert plan["steps"][1]["progress"][0]["connected"]
    assert "Архитектор" in temple.reason(lambda r,e:r,plan["steps"][0],"rush")
    draft=temple.next_preview(s,plan)
    assert draft["board"][67]=="path" and s["board"][67] is None
    assert len(draft["hand"])==1 and len(s["hand"])==2
    assert strategy.route(draft)["steps"][0]["i"]==58
    s["unsure"]=1
    assert temple.next_preview(s,plan) is None


def test_tiers_and_rolls():
    item=parse_item("""Item Class: Rings
Rarity: Rare
Doom Song
Gold Ring
--------
Item Level: 80
--------
{ Prefix Modifier "Foo" (Tier: 1) }
+100(95-100) to maximum Life
{ Суффикс (Уровень: 3) }
+30(25-35)% to Fire Resistance""")
    life,fire=[m for m in trade_search.filters_for(item) if m.key.startswith("explicit.")]
    assert (life.affix,life.tier,life.maximum)==("P","T1",True)
    assert (fire.affix,fire.tier,fire.maximum)==("S","T3",False)


def test_alerts(tmp_path,monkeypatch):
    monkeypatch.setattr(price_watch.storage,"HOME",tmp_path)
    def watch(v,profile="a"):
        return price_watch.changed(profile,"l",["a"],SimpleNamespace(league="l",lookup=lambda n:v),10)
    assert not watch(1) and not watch(1.05) and not watch(None)
    assert watch(1.11)[0][1]==pytest.approx(11)
    assert not watch(1.11) and not watch(2,"b")
    assert not watch(1.11)
    assert preferences.clean(dict(watch_change=-1))["watch_change"]==0


def test_other_sellers():
    def row(n,p="10 chaos"):return SimpleNamespace(listing_seller=n,price=p)
    group=[row(1,"2 chaos"),row(1),row(2),row(3),row(4),row(5,"12 div")]
    assert not price_watch.cheap(group)
    assert price_watch.cheap(group+[row(6)])=={0:80}
