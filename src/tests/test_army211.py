from types import SimpleNamespace
from unittest.mock import Mock,patch
import threading
from PIL import Image
import army_field as army
import live_scan as live
import mission
import preferences
import strategy
import workshop


def test_enemy_strip_and_close():
    row=[army.Stack({},20+40*i,12) for i in range(4)]
    teams=([],row*2)
    image=Image.new("L",(160,24))
    for card in row:image.paste(200,(card.x-6,12,card.x+6,13))
    grab=lambda bbox,**kw:image.crop(bbox)
    area=(1,0,0,160,24)
    assert mission.visible(area,teams,grab)
    image.paste(0,(0,0,160,24))
    assert not mission.visible(area,teams,grab)


def live_app():
    app=SimpleNamespace(cfg=preferences.clean({"auto_reserve":True}),root=Mock(),ninja=Mock(),labels=SimpleNamespace(bar=None),
                        _busy=False,_stash_scanning=False,_scanning=False,hide=Mock())
    scan=live.LiveScan(app)
    scan.area=(1,0,0,160,24)
    scan.view=Mock(table=None)
    return scan


def test_selection_cancels_both_forecasts():
    for manual in (False,True):
        scan=live_app()
        scan.shown=("mission",None)
        scan.monitor=stop=threading.Event()
        if manual:
            scan.app._army_job=object()
            scan.app.hide.side_effect=scan.pause
        scan.click=(12,15,True,0)
        with patch.object(live.desktop,"alt_held",return_value=False):
            scan.accept_click(scan.area)
        assert stop.is_set() and scan.shown is None
        assert scan.epoch>0 and scan.app.hide.called==manual


def test_reserve_confirm_and_ignore_stale_result():
    scan=live_app()
    with patch.object(live,"game_rect",return_value=scan.area),patch.object(preferences,"save") as save:
        def read(n,epoch=0):
            scan.pending.put((epoch,("reserve",{"a":n} if n else None)))
            scan.tick()
        read(3)
        read(4)
        assert not save.called
        read(4)
        read(4)
        read(None)
        scan.pause()
        read(9)
        assert save.call_count==1 and scan.app.cfg["army_reserve"]=={"a":4}


def test_losses_and_threats():
    side=[army.Stack(t,0,0,100) for t in workshop.data()["troops"][:8]]
    teams=[side,side[::-1]]
    data=strategy.battle(teams,6)
    for p in data["plans"]:
        assert len(p["wiped"])==8 and p["wiped"][6]==0
        assert all(0<=w<=h+1e-8 for w,h in zip(p["wiped"],p["health_lost"]))
        assert len({v["slot"] for v in p["threats"]})==len(p["threats"])<=2
        assert all(v["gain"]>0 or v["saved"]>0 for v in p["threats"])
        assert army.advice(lambda ru,en:ru,teams,p)
    assert army.portrait(side[0].troop["id"],40).size==(40,40)
