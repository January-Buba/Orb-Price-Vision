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


def test_road_links():
    import temple
    board=temple.empty()["board"]
    board[67]=board[58]="path"
    assert temple.road_directions(board,{},67)==5
    assert temple.road_directions(board,{"67":4,"58":1},67)==4
    board[8]=board[9]="path"
    assert temple.road_directions(board,{},8)==0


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


def test_tactics():
    import strategy,workshop,army_field
    stacks=[army_field.Stack(t,0,0,i+4) for i,t in enumerate(workshop.data()["troops"][:8])]
    result=strategy.battle([stacks,stacks[::-1]])
    win,save,cards=result["plans"]
    assert win["win"]>=save["win"]>=win["win"]-.05001
    assert win["win"]>=cards["win"] and save["lost"]<=win["lost"]
    assert result["samples"]==160 and cards["order"]==list(range(8))
    for plan in result["plans"]:
        assert sorted(plan["order"])==list(range(8)) and plan["first"] in range(8)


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
    assert life.ceiling==100 and fire.ceiling==35
    assert (fire.affix,fire.tier,fire.maximum)==("S","T3",False)


def test_favourite_trends(tmp_path,monkeypatch):
    monkeypatch.setattr(price_watch.storage,"HOME",tmp_path)
    for stamp in [86400,86430,172900]:
        price_watch.capture("p","l",["x"],SimpleNamespace(league="l",fetched_at=stamp,lookup=lambda n:3))
    assert price_watch.history("p","l","x",1,172902)==[(172900,3)]
    assert len(price_watch.history("p","l","x",7,172902))==2
    assert not price_watch.history("p","other","x",30,172902)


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


@pytest.mark.parametrize("kind",["ritual","expedition","runes"])
def test_repeat_stops_on_close(kind):
    from unittest.mock import Mock,patch
    from contextlib import nullcontext
    import live_scan as live
    from PIL import Image
    area=(1,0,0,1280,720)
    app=SimpleNamespace(root=SimpleNamespace(after=lambda *a:1,winfo_ismapped=lambda:False),
        cfg=dict(auto_ritual=True,auto_expedition=True,reward_refresh=True,live_runes=True,live_ritual=True),
        ninja=SimpleNamespace(_cache=True),labels=Mock(bar=None),_busy=False,_scanning=False,_stash_scanning=False)
    scan=live.LiveScan(app)
    scan.view=Mock()
    with patch.object(live,"game_rect",return_value=area),patch.object(live.desktop,"alt_held",return_value=False),patch.object(live.desktop,"hidden_from_capture",return_value=nullcontext()),patch.object(live.ImageGrab,"grab",return_value=Image.new("RGB",(1280,720))) as grab,patch.object(live.time,"monotonic",return_value=1.) as clock:
        scan.tick()
        scan.pending.put((scan.epoch,(kind,None,[dict(name="Orb",count=2,total=1.,rect=(0,0,40,40))],{})))
        scan.tick()
        assert scan.request[-1]==2.5
        scan.reader.analyze=Mock(return_value=None)
        clock.return_value=2.49
        scan.tick()
        grab.assert_not_called()
        clock.return_value=2.5
        scan.tick()
        scan.thread.join(2)
        scan.tick()
        assert scan.shown is None and scan.request is None
        clock.return_value=5.
        scan.tick()
        grab.assert_called_once()
